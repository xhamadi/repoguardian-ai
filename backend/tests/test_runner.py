from __future__ import annotations

import sys
import time

import pytest

from repoguardian.scanner.runner import ToolUnavailable, minimal_env, run_tool

PY = sys.executable


def run(tmp_path, code, *extra, timeout_s=15, cap=1_000_000):
    return run_tool([PY, "-c", code, *extra], cwd=tmp_path, timeout_s=timeout_s, max_output_bytes=cap)


def test_captures_stdout_stderr_and_exit_code(tmp_path):
    res = run(tmp_path, "import sys; print('out'); print('err', file=sys.stderr); sys.exit(3)")
    assert res.stdout.strip() == b"out"
    assert res.stderr.strip() == b"err"
    assert res.returncode == 3
    assert not res.timed_out and not res.truncated


def test_timeout_kills_process(tmp_path):
    started = time.monotonic()
    res = run(tmp_path, "import time; time.sleep(60)", timeout_s=0.5)
    assert res.timed_out
    assert res.returncode is None
    assert time.monotonic() - started < 15


def test_output_cap_truncates_and_kills(tmp_path):
    res = run(tmp_path, "import sys\nwhile True: sys.stdout.write('x' * 100000)", cap=10_000)
    assert res.truncated
    assert len(res.stdout) <= 10_000


def test_arguments_are_never_interpreted_by_a_shell(tmp_path):
    marker = tmp_path / "pwned"
    hostile = f"; echo pwned > {marker}; $(touch {marker}) `touch {marker}`"
    res = run(tmp_path, "import sys; print(sys.argv[1])", hostile)
    assert res.stdout.decode().strip() == hostile
    assert not marker.exists()


def test_environment_is_scrubbed(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_API_TOKEN", "hunter2")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_xxx")
    assert "SECRET_API_TOKEN" not in minimal_env()
    res = run(tmp_path, "import os; print(os.environ.get('SECRET_API_TOKEN'), os.environ.get('GITHUB_TOKEN'))")
    assert res.stdout.decode().strip() == "None None"


def test_runs_in_requested_cwd(tmp_path):
    res = run(tmp_path, "import os; print(os.getcwd())")
    assert res.stdout.decode().strip() == str(tmp_path.resolve())


@pytest.mark.parametrize("exe", ["python", "relative/ruff", "/definitely/not/here/tool"])
def test_rejects_relative_or_missing_executables(tmp_path, exe):
    with pytest.raises(ToolUnavailable):
        run_tool([exe, "--version"], cwd=tmp_path, timeout_s=5, max_output_bytes=100)


def test_stdin_is_closed(tmp_path):
    res = run(tmp_path, "import sys; print(repr(sys.stdin.read()))", timeout_s=5)
    assert res.stdout.decode().strip() == "''"
