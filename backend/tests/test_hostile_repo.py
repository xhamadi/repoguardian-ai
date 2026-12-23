"""An imported repository must not be able to hide code from the scanners without the scan saying so.

Everything runs the real Ruff and the real Bandit. All repository files are inert text.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from repoguardian.reports import render_markdown
from repoguardian.scanner.ast_analyzer import AstAnalyzer
from repoguardian.scanner.bandit_analyzer import BanditAnalyzer
from repoguardian.scanner.ruff_analyzer import RuffAnalyzer
from repoguardian.scanner.runner import find_tool
from tests.helpers import make_zip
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
