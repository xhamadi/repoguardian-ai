"""Applies the limit of findings per scan so that one file cannot push out the findings of the others."""

from __future__ import annotations

from collections import defaultdict

from repoguardian.scanner.models import AnalyzerResult, Finding
from repoguardian.scanner.normalize import SEVERITY_RANK

MAX_NAMED_FILES = 5


def share_limit(findings: list[Finding], limit: int) -> tuple[list[Finding], list[Finding]]:
    """Return (kept, dropped) with at most ``limit`` kept findings.

    The files take turns: first the most severe finding of every file, then the second of every file, and so on.
    A file with few findings therefore keeps them all, whatever the others contain.
    """
    if len(findings) <= limit:
        return findings, []
    by_file: dict[str, list[Finding]] = defaultdict(list)
    for finding in sorted(findings, key=lambda f: (-SEVERITY_RANK[f.severity], f.line, f.rule_id)):
        by_file[finding.file_path].append(finding)
    turns = [(turn, -SEVERITY_RANK[f.severity], path, f) for path, own in by_file.items() for turn, f in enumerate(own)]
    turns.sort(key=lambda t: t[:3])
    ordered = [t[3] for t in turns]
    return ordered[:limit], ordered[limit:]


def note_dropped(result: AnalyzerResult, dropped: list[Finding], limit: int) -> None:
    """Say in the tool's own result how many of its findings are missing, and from which files."""
    if not dropped:
        return
    counts: dict[str, int] = defaultdict(int)
    for finding in dropped:
        counts[finding.file_path] += 1
    files = sorted(counts, key=lambda path: (-counts[path], path))
    more = f" and {len(files) - MAX_NAMED_FILES} more file(s)" if len(files) > MAX_NAMED_FILES else ""
    note = (
        f"limit of {limit} findings per scan reached; {len(dropped)} not kept, "
        f"from {', '.join(files[:MAX_NAMED_FILES])}{more}"
    )
    result.detail = f"{result.detail}; {note}" if result.detail else note
