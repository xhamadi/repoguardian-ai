"""Finding the files that make a tool crash or flood its output. No real tool is needed here."""

from __future__ import annotations

import time

from repoguardian.scanner.isolate import isolate_problem_files
from repoguardian.scanner.runner import RunResult

FILES = [f"f{i}.py" for i in range(20)]


def isolate(files, *, crash=(), flood=(), seconds=60.0, limit=10_000, fits=lambda part: True):
    calls = []

    def check(part, timeout_s):
        calls.append(part)
        bad = bool(set(part) & set(crash))
        return RunResult(
            returncode=-1 if bad else 0, stdout=" ".join(part).encode(), stderr=b"", timed_out=False,
            truncated=bool(set(part) & set(flood)), duration_ms=1,
        )

    out = isolate_problem_files(
        check, files, deadline=time.monotonic() + seconds, max_output_bytes=limit, exit_codes=(0,), fits=fits
    )
    return out, calls, {name for res in out.results for name in res.stdout.decode().split()}


def test_only_the_problem_files_are_left_out():
    out, _, checked = isolate(FILES, crash=["f3.py"], flood=["f11.py", "f12.py"])
    assert out.crashing == {"f3.py"} and out.flooding == {"f11.py", "f12.py"}
    assert checked == set(FILES) - out.crashing - out.flooding
    assert len(out.notes("tool")) == 2


def test_a_single_file_is_isolated_too():
    assert isolate(["a.py"], flood=["a.py"])[0].flooding == {"a.py"}
    assert isolate(["a.py"], crash=["a.py"])[0].crashing == {"a.py"}


def test_lists_that_do_not_fit_are_split_without_running_the_tool():
    out, calls, checked = isolate(FILES, fits=lambda part: len(part) <= 3)
    assert checked == set(FILES) and max(map(len, calls)) <= 3 and not out.notes("tool")


def test_nothing_is_lost_silently_when_time_or_space_runs_out():
    out, calls, _ = isolate(FILES, seconds=-1)
    assert not calls and out.crashing == set(FILES)
    out, _, checked = isolate(FILES, limit=70)  # room for the output of one half only
    assert out.flooding and checked | out.flooding == set(FILES) and not checked & out.flooding
