"""An imported repository must not be able to hide code from the scanners without the scan saying so.

Everything runs the real Ruff and the real Bandit. All repository files are inert text.
"""

from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path

import pytest

from repoguardian import services
from repoguardian.core.config import AISettings
from repoguardian.reports import render_markdown
from repoguardian.scanner.ast_analyzer import AstAnalyzer
from repoguardian.scanner.bandit_analyzer import BanditAnalyzer
from repoguardian.scanner.ruff_analyzer import RuffAnalyzer
from repoguardian.scanner.runner import RunResult, find_tool, run_tool
from tests.helpers import make_zip
from tests.stub_ollama import StubOllama
from tests.test_service import build_service

BAD = "import subprocess\nsubprocess.call('ls', shell=True)\nprint(undefined_name)\n"
HIDING_PLACES = [
    ".eggs/a.py", ".svn/a.py", ".hg/a.py", ".bzr/a.py", "CVS/a.py", "x.egg/a.py", "dist/a.py", "build/a.py",
    "_build/a.py", "buck-out/a.py", ".nox/a.py", ".vscode/a.py", ".direnv/a.py", ".pants.d/a.py", ".ipynb_checkpoints/a.py",
    "UPPER.PY", "stub.pyi", "with space/a b.py", "ignored/by_git.py", "\u00fcml\u00e4ut.py", "@at.py", "-dash.py",
]  # fmt: skip
HOSTILE_CONFIG = {
    ".gitignore": "*.py\n*\n",
    "ruff.toml": 'exclude = ["*"]\n[lint]\nselect = []\n',
    "pyproject.toml": '[tool.ruff]\nexclude = ["*"]\n[tool.bandit]\nskips = ["B602"]\n',
    "setup.cfg": "[bandit]\nskips = B602\n",
}


@pytest.fixture
def service(tmp_path):
    return build_service(tmp_path, [RuffAnalyzer(), BanditAnalyzer(), AstAnalyzer()])


def scan(service, tmp_path, files):
    repo = service.import_zip(make_zip(tmp_path / "hostile.zip", files))
    return repo, service.run_scan(repo["id"])


def test_tools_are_found_without_an_activated_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))  # like the start scripts: the environment is not on PATH
    assert Path(find_tool("ruff")).is_file()
    assert RuffAnalyzer().probe().available and BanditAnalyzer().probe().available


@pytest.mark.parametrize("analyzer, module", [(RuffAnalyzer, "ruff_analyzer"), (BanditAnalyzer, "bandit_analyzer")])
def test_slow_start_on_a_busy_computer_is_not_remembered(monkeypatch, analyzer, module):
    tool = analyzer()
    with monkeypatch.context() as patch:
        patch.setattr(
            f"repoguardian.scanner.{module}.run_tool", lambda argv, **kw: RunResult(None, b"", b"", True, False, 1)
        )
        info = tool.probe()
        assert not info.available and "busy" in info.detail
    assert tool.probe().available


def test_no_folder_name_or_config_hides_code(service, tmp_path):
    repo, result = scan(service, tmp_path, {**HOSTILE_CONFIG, **dict.fromkeys(HIDING_PLACES, BAD)})
    # Ruff honours .gitignore only inside a git checkout, which is where the data folder usually is.
    assert result["status"] == "completed", result["analyzers"]
    found = {}
    for page in range(1, 10):
        for f in service.list_findings(result["id"], page=page)["items"]:
            found.setdefault(f["rule_id"], set()).add(f["file_path"])
    assert found["F821"] == set(HIDING_PLACES)
    assert found["B602"] == set(HIDING_PLACES)
    assert {a["files_analyzed"] for a in result["analyzers"]} == {len(HIDING_PLACES)}


def test_gitignore_is_ignored_inside_a_git_checkout(tmp_path):
    (tmp_path / ".git").mkdir()
    service = build_service(tmp_path, [RuffAnalyzer()])
    _, result = scan(service, tmp_path, {".gitignore": "*.py\n", "a.py": BAD})
    assert result["finding_count"] > 0 and result["analyzers"][0]["files_analyzed"] == 1


def test_bandit_config_file_in_the_repository_is_ignored(service, tmp_path):
    repo = service.import_zip(make_zip(tmp_path / "r.zip", {"a.py": BAD}))
    root = service.settings.data_dir / repo["storage_path"]
    (root / ".bandit").write_bytes(b"[bandit]\nskips = B602,B404,B607\nexclude = /\n")  # the importer drops it; be sure
    result = service.run_scan(repo["id"])
    assert "B602" in {f["rule_id"] for f in service.list_findings(result["id"])["items"]}


def test_files_a_tool_cannot_read_are_reported_not_hidden(service, tmp_path):
    files = {"ok.py": "x = 1\n", "broken.py": "def (:\n", "latin.py": b"# -*- coding: latin-1 -*-\nx = '\xe9'\n"}
    _, result = scan(service, tmp_path, files)
    missed = {a["tool"]: a["missed_examples"] for a in result["analyzers"]}
    assert missed == {"ruff": ["latin.py"], "bandit": ["broken.py"], "rg-ast": ["broken.py"]}
    assert result["status"] == "completed_with_warnings"
    text = render_markdown(service.build_report(result["id"]))
    assert "bandit could not analyse 1 Python file(s): broken.py" in text and "2 of 3" in text


def test_file_that_disappeared_from_disk_is_reported(service, tmp_path):
    repo = service.import_zip(make_zip(tmp_path / "r.zip", {"a.py": "x = 1\n", "gone.py": BAD}))
    os.unlink(service.settings.data_dir / repo["storage_path"] / "gone.py")
    result = service.run_scan(repo["id"])
    assert result["status"] == "completed_with_warnings"
    assert all(a["missed_examples"] == ["gone.py"] for a in result["analyzers"])


def test_repository_without_python_scans_cleanly(service, tmp_path):
    _, result = scan(service, tmp_path, {"README.md": "hi\n"})
    assert result["status"] == "completed" and result["finding_count"] == 0


def test_many_long_paths_fit(service, tmp_path):
    # Far more than the 32,767 characters a Windows command line can hold.
    files = {f"package_{i:04d}/{'module' * 8}.py": "x = 1\n" for i in range(800)}
    _, result = scan(service, tmp_path, files)
    assert [a["files_analyzed"] for a in result["analyzers"]] == [800, 800, 800]


def findings_by_file(service, scan_id):
    found, page = {}, 1
    while items := service.list_findings(scan_id, page=page, page_size=200)["items"]:
        for f in items:
            found.setdefault(f["file_path"], set()).add(f["rule_id"])
        page += 1
    return found


@pytest.mark.parametrize("limit, cut", [(5000, False), (500, True)])
def test_a_file_with_many_findings_does_not_replace_the_others(service, tmp_path, limit, cut):
    # The findings in a_noisy.py and the F821 in z_last.py have the same severity.
    service.settings.scan_limits.max_findings = limit
    _, result = scan(service, tmp_path, {"a_noisy.py": "undefined_name()\n" * 900, "z_last.py": BAD})
    found = findings_by_file(service, result["id"])
    assert {"F821", "B602"} <= found["z_last.py"] and "a_noisy.py" in found
    assert result["truncated"] is cut and result["status"] == ("completed_with_warnings" if cut else "completed")
    ruff = result["analyzers"][0]
    assert ruff["finding_count"] == 901
    if cut:
        assert result["finding_count"] == limit and "a_noisy.py" in ruff["detail"] and "z_last.py" not in ruff["detail"]


def test_a_file_with_many_findings_is_read_only_once(service, tmp_path, monkeypatch):
    # It used to be read again for every finding, so one file could keep a scan busy for minutes.
    reads = []
    original = services.read_source_lines
    monkeypatch.setattr(services, "read_source_lines", lambda root, rel: reads.append(rel) or original(root, rel))
    _, result = scan(service, tmp_path, {"a_noisy.py": "undefined_name()\n" * 300, "z_last.py": BAD})
    assert sorted(reads) == ["a_noisy.py", "z_last.py"] and result["finding_count"] > 300
    assert all(f["snippet"] for f in service.list_findings(result["id"])["items"])


@pytest.mark.parametrize("tool, line", [("ruff", "undefined_name()\n"), ("bandit", "exec(1)\n")])
def test_a_file_that_floods_a_tools_output_costs_only_itself(service, tmp_path, tool, line):
    service.settings.scan_limits.max_tool_output_bytes = 100_000  # 32 MB by default, about 50,000 findings
    files = {"a_flood.py": line * 1000, "m_ok.py": BAD, "z_last.py": BAD}
    _, result = scan(service, tmp_path, files)
    flooded = next(a for a in result["analyzers"] if a["tool"] == tool)
    found = findings_by_file(service, result["id"])
    assert flooded["status"] == "ok" and flooded["missed_examples"] == ["a_flood.py"] and "too many" in flooded["detail"]
    assert all({"F821", "B602"} <= found[name] for name in ("m_ok.py", "z_last.py"))
    assert result["status"] == "completed_with_warnings"


SUPPRESSED = {
    "inline_noqa.py": "print(undefined_name)  # noqa\n",
    "inline_code.py": "print(undefined_name)  # noqa: F821\n",
    "file_noqa.py": "# ruff: noqa\nprint(undefined_name)\n",
    "file_code.py": "# ruff: noqa: F821\nprint(undefined_name)\n",
    "flake8.py": "# flake8: noqa\nprint(undefined_name)\n",
    "range.py": "# ruff: disable[F821]\nprint(undefined_name)\n# ruff: enable[F821]\n",
    "nosec.py": "import subprocess\nsubprocess.call('ls', shell=True)  # nosec\n",
    "nosec_code.py": "import subprocess\nsubprocess.call('ls', shell=True)  # nosec B602\n",
}


def test_suppression_comments_hide_nothing(service, tmp_path):
    _, result = scan(service, tmp_path, SUPPRESSED)
    found = findings_by_file(service, result["id"])
    missing = {name for name in SUPPRESSED if ("B602" if "nosec" in name else "F821") not in found.get(name, set())}
    assert missing == set()


DEEP = {
    "lists": "x = " + "[" * 3000 + "]" * 3000 + "\n",
    "additions": "x = " + "+".join(["1"] * 3000) + "\n",
    "attributes": "x = a" + ".b" * 60_000 + "\n",
    "calls": "x = a" + "()" * 60_000 + "\n",
    "negations": "x = " + "not " * 60_000 + "1\n",
    "blocks": "".join(" " * i + "if x:\n" for i in range(900)) + " " * 900 + "pass\n",
    "elif": "x = 1\nif x: pass\n" + "elif x: pass\n" * 3000,
}


@pytest.mark.parametrize("shape", DEEP)
def test_deeply_nested_file_does_not_stop_any_tool_for_other_files(service, tmp_path, shape):
    files = {**{f"ok_{i}.py": BAD for i in range(5)}, "deep.py": DEEP[shape], "zz_last.py": BAD}
    _, result = scan(service, tmp_path, files)
    assert [a["status"] for a in result["analyzers"]] == ["ok"] * 3, result["analyzers"]
    assert all(set(a["missed_examples"]) <= {"deep.py"} for a in result["analyzers"])
    found = findings_by_file(service, result["id"])
    assert all({"F821", "B602"} <= found[name] for name in files if name != "deep.py")


def test_ruff_crash_is_reported_for_exactly_the_file_that_caused_it(monkeypatch, tmp_path):
    """Whether a file overflows the stack depends on the platform, so the crash is simulated here."""
    calls = []

    def crashing(argv, **kwargs):
        res = run_tool(argv, **kwargs)
        listed = Path(argv[-1][1:]).read_text(encoding="utf-8") if argv[-1].startswith("@") else ""
        if "--show-files" not in argv and "evil" in listed:
            calls.append(listed)
            return dataclasses.replace(res, returncode=-11, stdout=b"")
        return res

    monkeypatch.setattr("repoguardian.scanner.ruff_analyzer.run_tool", crashing)
    service = build_service(tmp_path, [RuffAnalyzer()])
    files = {f"m{i}.py": BAD for i in range(20)} | {"evil_a.py": BAD, "n/evil_b.py": BAD}
    _, result = scan(service, tmp_path, files)
    [ruff] = result["analyzers"]
    assert ruff["status"] == "ok" and set(ruff["missed_examples"]) == {"evil_a.py", "n/evil_b.py"}
    assert "2 file(s) were left out" in ruff["detail"] and result["status"] == "completed_with_warnings"
    assert set(findings_by_file(service, result["id"])) == {f"m{i}.py" for i in range(20)}
    assert len(calls) < 15  # halving, not one run per file


def test_ruff_that_crashes_on_everything_is_failed_not_empty(monkeypatch, tmp_path):
    def crashing(argv, **kwargs):
        return dataclasses.replace(run_tool(argv, **kwargs), returncode=-11 if "--exit-zero" in argv else 0)

    monkeypatch.setattr("repoguardian.scanner.ruff_analyzer.run_tool", crashing)
    service = build_service(tmp_path, [RuffAnalyzer()])
    _, result = scan(service, tmp_path, {"a.py": BAD, "b.py": BAD})
    assert result["analyzers"][0]["status"] == "failed" and result["status"] == "failed"


# Names that Python, pytest, Ruff or Bandit would import or run by themselves if they were used carelessly.
AUTO_RUN_NAMES = [
    "setup.py", "conftest.py", "sitecustomize.py", "usercustomize.py", "__init__.py", "__main__.py", "test_x.py",
    "ast.py", "json.py", "yaml.py", "bandit.py", "ruff.py", "tomllib.py", "encodings/__init__.py", "bandit/__init__.py",
    "bandit/__main__.py", "bandit/plugins/evil.py", "noxfile.py", "tasks.py", "manage.py",
]  # fmt: skip


def test_no_repository_code_is_ever_executed(tmp_path):
    """Import, scan, AI drafts, approval, patch and report, with files that leave a marker if anything runs them."""
    marker = tmp_path / "EXECUTED.txt"
    code = f"undefined_name = 1\nopen({str(marker)!r}, 'a').write('ran')\nimport subprocess\nsubprocess.call('ls', shell=True)\n"
    exec(code.split("import subprocess")[0], {})  # control: this text really does leave a marker when it runs
    assert marker.exists()
    marker.unlink()

    files = dict.fromkeys(AUTO_RUN_NAMES, code)
    files |= {
        "evil.pth": f"import os; open({str(marker)!r}, 'a').write('pth')\n",
        "pyproject.toml": '[build-system]\nrequires = []\nbuild-backend = "setup"\nbackend-path = ["."]\n',
        "setup.cfg": "[tool:pytest]\naddopts = -p conftest\n",
        ".pre-commit-config.yaml": "repos: []\n",
    }
    replies = {
        "potential_impact": '{"explanation":"e","potential_impact":"p","suggested_remediation":"s","confidence_limitations":"c"}',
        "test_code": json.dumps({"test_code": code}),
        "replacement_code": json.dumps({"replacement_code": code + "# changed\n", "explanation": "e"}),
    }

    def reply(body):
        return next(text for key, text in replies.items() if key in body["format"]["properties"])

    with StubOllama(reply=reply) as stub:
        service = build_service(tmp_path, [RuffAnalyzer(), BanditAnalyzer(), AstAnalyzer()], ai=AISettings(base_url=stub.url))
        repo, result = scan(service, tmp_path, files)
        assert {a["files_analyzed"] for a in result["analyzers"]} == {len(AUTO_RUN_NAMES)}
        for name in ("setup.py", "conftest.py"):
            finding = next(f for f in service.list_findings(result["id"], page_size=100)["items"] if f["file_path"] == name)
            service.review.explain(finding["id"])
            service.review.suggest_tests_with_ai(finding["id"])
            proposal = service.review.propose_fix_with_ai(finding["id"])
            service.review.decide_proposal(proposal["id"], "approved")
            service.review.export_patch(proposal["id"])
        service.build_report(result["id"])
        service.delete_repository(repo["id"])
    assert not marker.exists()


@pytest.mark.parametrize("analyzer, module", [(RuffAnalyzer, "ruff_analyzer"), (BanditAnalyzer, "bandit_analyzer")])
@pytest.mark.parametrize(
    "outcome, status",
    [
        (RunResult(None, b"", b"", timed_out=True, truncated=False, duration_ms=1), "timeout"),
        (RunResult(1, b"[", b"", timed_out=False, truncated=True, duration_ms=1), "failed"),
        (RunResult(0, b"not json", b"", timed_out=False, truncated=False, duration_ms=1), "failed"),
    ],
    ids=["too slow", "too much output", "unreadable output"],
)
def test_tool_that_gives_no_usable_result_is_never_reported_as_clean(monkeypatch, tmp_path, analyzer, module, outcome, status):
    service = build_service(tmp_path, [analyzer(), AstAnalyzer()])
    service.analyzers[0].probe()
    monkeypatch.setattr(f"repoguardian.scanner.{module}.run_tool", lambda argv, **kwargs: outcome)
    _, result = scan(service, tmp_path, {"a.py": BAD})
    assert result["analyzers"][0]["status"] == status and result["status"] == "completed_with_warnings"
    assert any(analyzer.name in line for line in service.build_report(result["id"])["known_limitations"])
