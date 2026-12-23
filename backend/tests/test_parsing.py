"""Python's parser can crash the interpreter, so it runs in a child process. A crash must cost one file at most."""

from __future__ import annotations

import ast
import dataclasses
import json
from pathlib import Path

import pytest

from repoguardian import launcher
from repoguardian.parsing import WORKER_FLAG, check_syntax, parse_files
from repoguardian.scanner import runner
from repoguardian.scanner.ast_analyzer import AstAnalyzer
from tests.helpers import write_repo
from tests.test_review import setup

LIMITS = {"timeout_s": 60, "max_file_bytes": 1_000_000}


def crash_at(monkeypatch, name, times):
    """Let the real worker run, then make it look as if it died while handling ``name``, up to ``times`` times."""
    real, crashes = runner.run_tool, []

    def run(argv, **kwargs):
        res = real(argv, **kwargs)
        names = [Path(p).name for p in json.loads(Path(argv[-1]).read_bytes())["paths"]]
        if name not in names or len(crashes) >= times:
            return res
        crashes.append(name)
        lines = res.stdout.split(b"\n")[: names.index(name)]
        return dataclasses.replace(res, returncode=0xC0000005, stdout=b"".join(ln + b"\n" for ln in lines) + b'{"ok": tr')

    monkeypatch.setattr(runner, "run_tool", run)
    return crashes


@pytest.fixture
def paths(tmp_path):
    names = ["a.py", "b.py", "evil.py", "c.py", "broken.py", "d.py"]
    write_repo(tmp_path, {n: "def (:\n" if n == "broken.py" else "x = 1\n" for n in names})
    return [tmp_path / n for n in names]


def test_file_that_always_crashes_the_parser_costs_only_itself(monkeypatch, paths):
    crashes = crash_at(monkeypatch, "evil.py", times=99)
    results = parse_files(paths, **LIMITS)
    assert [r["ok"] for r in results] == [True, True, False, True, False, True]
    assert results[2].get("crashed") and not results[4].get("crashed")
    assert len(crashes) == 3


def test_one_time_crash_is_retried(monkeypatch, paths):
    assert crash_at(monkeypatch, "evil.py", times=1) == []
    assert [r["ok"] for r in parse_files(paths, **LIMITS)] == [True, True, True, True, False, True]


def test_time_limit_still_gives_a_result_for_every_file(paths):
    results = parse_files(paths, timeout_s=0, max_file_bytes=1000)
    assert len(results) == len(paths) and all(r["crashed"] for r in results)


def test_syntax_check_results():
    valid, broken, nul, surrogate, nested = check_syntax(
        ["x = '\u00e9'\n", "x = 1\ndef (:\n", "x\x00", "x = '\ud800'", "x = " + "(" * 5000], max_file_bytes=100_000
    )
    assert valid["ok"] and broken == {"ok": False, "line": 2}
    assert not nul["ok"] and not surrogate["ok"] and not nested["ok"]
    assert check_syntax([], max_file_bytes=1) == []


def test_the_application_process_never_parses_repository_code(monkeypatch, tmp_path):
    svc, _, _, items = setup(tmp_path)
    svc.analyzers.append(AstAnalyzer())
    monkeypatch.setattr(ast, "parse", lambda *a, **k: pytest.fail("parsed inside the application process"))
    result = svc.run_scan(svc.store.list_repositories()[0]["id"])
    assert result["analyzers"][1]["files_analyzed"] == 2
    assert svc.review.create_manual_proposal(items[0]["id"], "x = 2\n")["id"]


def test_crash_during_a_proposal_check_is_explained(monkeypatch, tmp_path):
    svc, _, _, items = setup(tmp_path)
    crash_at(monkeypatch, "0.txt", times=99)
    with pytest.raises(Exception, match="invalid|check") as err:
        svc.review.create_manual_proposal(items[0]["id"], "x = 2\n")
    assert "crashed" in str(vars(err.value))


def test_packaged_executable_can_act_as_the_worker(capsys, paths, tmp_path):
    request = tmp_path / "r.json"
    request.write_text(json.dumps({"paths": [str(paths[0])], "max_bytes": 99, "limits": None, "as_text": False}))
    assert launcher.main([WORKER_FLAG, str(request)]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "functions": []}
