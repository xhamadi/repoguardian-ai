"""Bandit integration tests.

IMPORTANT: Bandit was NOT installed in the environment these tests were written
in. The parser tests below use a hand-written fixture that follows Bandit's
documented JSON shape; they prove the parser handles that shape, not that real
Bandit output matches it. The real-integration test at the bottom is skipped
unless Bandit is installed, and has never been run by the author.
"""

from __future__ import annotations

import json

import pytest

from repoguardian.core.config import ScanLimits
from repoguardian.scanner.bandit_analyzer import BanditAnalyzer, parse_bandit_output
from repoguardian.scanner.base import ScanContext
from repoguardian.scanner.files import iter_python_files
from tests.helpers import write_repo


def fixture_payload(root):
    return json.dumps(
        {
            "errors": [{"filename": str(root / "bad.py"), "reason": "syntax error while parsing AST"}],
            "generated_at": "2026-01-01T00:00:00Z",
            "metrics": {},
            "results": [
                {
                    "code": "10 subprocess.call(cmd, shell=True)\n",
                    "col_offset": 4,
                    "filename": str(root / "pkg" / "run.py"),
                    "issue_confidence": "HIGH",
                    "issue_cwe": {"id": 78, "link": "https://cwe.mitre.org/data/definitions/78.html"},
                    "issue_severity": "HIGH",
                    "issue_text": "subprocess call with shell=True identified, security issue.",
                    "line_number": 10,
                    "line_range": [10],
                    "more_info": "https://bandit.readthedocs.io/en/latest/plugins/b602_subprocess_popen_with_shell_equals_true.html",
                    "test_id": "B602",
                    "test_name": "subprocess_popen_with_shell_equals_true",
                },
                {
                    "col_offset": 0,
                    "filename": str(root / "pkg" / "run.py"),
                    "issue_confidence": "MEDIUM",
                    "issue_severity": "LOW",
                    "issue_text": "Use of assert detected.",
                    "line_number": 3,
                    "test_id": "B101",
                    "test_name": "assert_used",
                },
                {
                    "filename": "/somewhere/else/outside.py",
                    "issue_confidence": "LOW",
                    "issue_severity": "MEDIUM",
                    "issue_text": "outside the repository",
                    "line_number": 1,
                    "test_id": "B999",
                },
            ],
        }
    ).encode()


def test_parse_maps_fields_and_preserves_native_metadata(tmp_path):
    findings, outside, parse_errors = parse_bandit_output(fixture_payload(tmp_path), tmp_path)

    assert outside == 1 and parse_errors == 1
    assert len(findings) == 2
    high, low = findings
    assert (high.tool, high.rule_id, high.file_path, high.line) == ("bandit", "B602", "pkg/run.py", 10)
    assert high.severity == "high" and high.confidence == "high"
    assert high.column == 5  # Bandit's 0-based offset 4 becomes a 1-based column
    assert high.severity_basis == "Bandit native issue_severity"
    assert high.native["issue_cwe"]["id"] == 78
    assert high.remediation_ref.startswith("https://bandit.readthedocs.io")
    assert low.severity == "low" and low.confidence == "medium" and low.column == 1


@pytest.mark.parametrize("payload", [b"not json", b"[]", b'{"results": "nope"}', b'{"no_results": []}'])
def test_parse_rejects_unexpected_shapes(tmp_path, payload):
    with pytest.raises(ValueError):
        parse_bandit_output(payload, tmp_path)


def make_ctx(root):
    return ScanContext(root=root, limits=ScanLimits(), python_files=iter_python_files(root))


@pytest.mark.parametrize("command", [None, ["/definitely/not/here/bandit"]])
def test_unavailable_bandit_is_reported_not_raised(tmp_path, command):
    root = write_repo(tmp_path / "repo", {"a.py": "x = 1\n"})
    analyzer = BanditAnalyzer(command=command)
    assert not analyzer.probe().available
    out = analyzer.run(make_ctx(root))
    assert out.result.status == "unavailable"
    assert out.findings == []
    assert out.result.detail


@pytest.mark.skipif(not BanditAnalyzer().probe().available, reason="bandit is not installed in this environment")
def test_real_bandit_integration(tmp_path):
    root = write_repo(tmp_path / "repo", {"run.py": "import subprocess\nsubprocess.call('ls', shell=True)\n"})
    out = BanditAnalyzer().run(make_ctx(root))
    assert out.result.status == "ok", out.result.detail
    assert any(f.tool == "bandit" and f.file_path == "run.py" for f in out.findings)
