"""Ruff integration tests. These run the REAL ruff binary (skipped if it is not installed)."""

from __future__ import annotations

import json
import re
import shutil

import pytest

from repoguardian.core.config import ScanLimits
from repoguardian.scanner.base import ScanContext
from repoguardian.scanner.files import iter_python_files
from repoguardian.scanner.ruff_analyzer import RuffAnalyzer, parse_ruff_output
from tests.helpers import FIXTURE_REPO, write_repo

needs_ruff = pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff is not installed")


@pytest.fixture
def repo(tmp_path):
    return write_repo(tmp_path / "repo", FIXTURE_REPO)


def make_ctx(root, **limit_overrides):
    return ScanContext(root=root, limits=ScanLimits(**limit_overrides), python_files=iter_python_files(root))


@needs_ruff
def test_probe_reports_version():
    info = RuffAnalyzer().probe()
    assert info.available
    assert re.fullmatch(r"\d+\.\d+\.\d+\S*", info.version)


@needs_ruff
def test_finds_known_issues_with_relative_paths_and_locations(repo):
    out = RuffAnalyzer().run(make_ctx(repo))
    assert out.result.status == "ok"
    assert out.result.finding_count == len(out.findings) > 0

    by_rule = {}
    for f in out.findings:
        by_rule.setdefault(f.rule_id, []).append(f)
        assert not f.file_path.startswith("/") and ".." not in f.file_path
        assert f.tool == "ruff"

    assert {"F401", "F821", "B006", "invalid-syntax"} <= set(by_rule)
    undefined = by_rule["F821"][0]
    assert (undefined.file_path, undefined.line, undefined.column) == ("app.py", 6, 12)
    assert undefined.severity == "medium"
    assert by_rule["F401"][0].severity == "low"
    assert by_rule["B006"][0].severity == "low"
    assert by_rule["invalid-syntax"][0].severity == "high"
    assert by_rule["invalid-syntax"][0].file_path == "broken.py"


@needs_ruff
def test_native_metadata_is_preserved_and_severity_basis_is_honest(repo):
    out = RuffAnalyzer().run(make_ctx(repo))
    f = next(f for f in out.findings if f.rule_id == "F401")
    assert f.native["severity"] == "error"  # Ruff's own value, kept verbatim
    assert f.native["name"] == "unused-import"
    assert f.native["fix_available"] is True
    assert "heuristic" in f.severity_basis
    assert f.remediation_ref and f.remediation_ref.startswith("https://")


@needs_ruff
def test_repository_provided_config_cannot_hide_findings(repo):
    # The fixture repo ships ruff.toml AND pyproject.toml that exclude every file
    # and ignore every rule. Findings must still appear because ruff runs isolated.
    assert (repo / "ruff.toml").exists() and (repo / "pyproject.toml").exists()
    out = RuffAnalyzer().run(make_ctx(repo))
    assert {"F821", "B006"} <= {f.rule_id for f in out.findings}


@needs_ruff
def test_inline_noqa_is_ignored_by_default_and_honoured_when_configured(repo):
    default = RuffAnalyzer().run(make_ctx(repo))
    assert any(f.rule_id == "F401" and f.line == 1 for f in default.findings)  # `import os  # noqa: F401`

    honoured = RuffAnalyzer().run(make_ctx(repo, ignore_inline_suppressions=False))
    assert not any(f.rule_id == "F401" and f.line == 1 for f in honoured.findings)
    assert any(f.rule_id == "F401" and f.line == 2 for f in honoured.findings)  # unsuppressed one remains


@needs_ruff
def test_clean_repository_has_no_findings(tmp_path):
    root = write_repo(tmp_path / "clean", {"ok.py": "def add(a, b):\n    return a + b\n"})
    out = RuffAnalyzer().run(make_ctx(root))
    assert out.result.status == "ok"
    assert out.findings == []


def test_missing_executable_is_reported_as_unavailable_not_raised(repo):
    analyzer = RuffAnalyzer(executable="/definitely/not/here/ruff")
    assert not analyzer.probe().available
    out = analyzer.run(make_ctx(repo))
    assert out.result.status == "unavailable"
    assert out.findings == []


def test_parse_counts_results_outside_the_repository(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    payload = json.dumps(
        [
            {"filename": str(root / "a.py"), "code": "F401", "message": "m", "location": {"row": 1, "column": 1}},
            {"filename": "/etc/other.py", "code": "F401", "message": "m", "location": {"row": 1, "column": 1}},
        ]
    ).encode()
    findings, outside = parse_ruff_output(payload, root)
    assert [f.file_path for f in findings] == ["a.py"]
    assert outside == 1


@pytest.mark.parametrize("payload", [b"not json", b'{"a": 1}', b"[1, 2]"])
def test_parse_rejects_malformed_output(tmp_path, payload):
    with pytest.raises((ValueError, TypeError, AttributeError)):
        parse_ruff_output(payload, tmp_path)
