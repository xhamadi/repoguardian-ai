"""Finds the few files that make a tool crash or flood its output, so that the other files can still be checked."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from repoguardian.scanner.runner import RunResult


@dataclass
class Isolated:
    results: list[RunResult] = field(default_factory=list)  # usable; together within the output limit
    crashing: set[str] = field(default_factory=set)  # left out after a crash, or not reached before the deadline
    flooding: set[str] = field(default_factory=set)  # left out for too much output

    def notes(self, tool: str) -> list[str]:
        notes = []
        if self.crashing:
            notes.append(f"{tool} crashed; {len(self.crashing)} file(s) were left out so the others could be checked")
        if self.flooding:
            notes.append(f"too many findings; {len(self.flooding)} file(s) were left out so the others could be checked")
        return notes


def isolate_problem_files(
    check: Callable[[list[str], float], RunResult],
    files: list[str],
    *,
    deadline: float,
    max_output_bytes: int,
    exit_codes: tuple[int, ...],
    fits: Callable[[list[str]], bool] = lambda part: True,
) -> Isolated:
    """Halve ``files``, which together failed, until only the files that cause the problem are left out.

    ``check(part, timeout_s)`` runs the tool. A part for which ``fits`` is false is halved without running it.
    """
    out = Isolated()
    room = max_output_bytes
    half = len(files) // 2
    pending = [files[half:], files[:half]] if half else [files]
    while pending:
        part = pending.pop()
        res = None
        if len(part) == 1 or fits(part):
            remaining = deadline - time.monotonic()
            res = check(part, remaining) if remaining > 0 else None
            if res is None or res.timed_out:
                out.crashing.update(part)
                continue
            if not res.truncated and res.returncode in exit_codes:
                if len(res.stdout) <= room:
                    room -= len(res.stdout)
                    out.results.append(res)
                else:
                    out.flooding.update(part)
                continue
            if len(part) == 1:
                (out.flooding if res.truncated else out.crashing).update(part)
                continue
        half = len(part) // 2
        pending += [part[half:], part[:half]]
    return out
