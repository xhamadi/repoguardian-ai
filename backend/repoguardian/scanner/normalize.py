"""Severity mapping, path normalisation and source-snippet extraction."""

from __future__ import annotations

from pathlib import Path

from repoguardian.core.util import source_lines
from repoguardian.scanner.models import Severity

SEVERITY_RANK: dict[str, int] = {"info": 0, "low": 1, "medium": 2, "high": 3}

# Ruff categories that usually indicate code that will fail at runtime.
_RUFF_MEDIUM_PREFIXES = ("F50", "F52", "F63", "F7", "F82")  # format errors, bad asserts, misplaced return/yield, undefined names
_BANDIT_SEVERITY: dict[str, Severity] = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}

_MAX_SNIPPET_LINE = 300
_MAX_SNIPPET_CHARS = 1500
_MAX_READ_BYTES = 1024 * 1024


def severity_for_ruff(code: str | None) -> tuple[Severity, str]:
    """RepoGuardian heuristic by rule category.

    Ruff's own ``severity`` field was observed to be "error" for every rule in the
    tested version, so it carries no ranking information; it is preserved in
    ``native`` but not used here. Syntax errors are reported by Ruff with the
    pseudo-code ``invalid-syntax`` (not a rule code), and are rated high.
    """
    basis = "Ruff's native severity does not distinguish rules; assigned by RepoGuardian rule-category heuristic"
    if code is None or code == "invalid-syntax" or code.startswith("E9"):
        return "high", basis
    if code.startswith(_RUFF_MEDIUM_PREFIXES):
        return "medium", basis
    return "low", basis


def severity_for_bandit(native: str | None) -> tuple[Severity, str]:
    key = (native or "").upper()
    if key in _BANDIT_SEVERITY:
        return _BANDIT_SEVERITY[key], "Bandit native issue_severity"
    return "low", "Bandit severity missing or unrecognised; defaulted to low"


def relative_posix(filename: str | None, root: Path) -> str | None:
    """Return ``filename`` relative to ``root`` as a POSIX path, or None if it is outside."""
    if not filename:
        return None
    try:
        return Path(filename).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def clip(text: str, limit: int = 2000) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def read_source_lines(root: Path, rel_path: str) -> list[str]:
    """The lines of one source file, without ever leaving ``root`` or following symlinks. Empty if not readable."""
    try:
        root_resolved = root.resolve()
        path = (root / rel_path)
        if path.is_symlink():
            return []
        resolved = path.resolve()
        if root_resolved not in resolved.parents or not resolved.is_file():
            return []
        with open(resolved, "rb") as fh:
            data = fh.read(_MAX_READ_BYTES)
    except OSError:
        return []
    return [ln.rstrip("\r\n") for ln in source_lines(data.decode("utf-8", errors="replace"))]


def snippet_around(lines: list[str], line: int, context: int = 2) -> tuple[str | None, int | None]:
    """A few lines around ``line`` and the number of the first one."""
    if line < 1 or line > len(lines):
        return None, None
    start = max(1, line - context)
    end = min(len(lines), line + context)
    snippet = "\n".join(ln[:_MAX_SNIPPET_LINE] for ln in lines[start - 1 : end])
    return snippet[:_MAX_SNIPPET_CHARS], start


def read_snippet(root: Path, rel_path: str, line: int, context: int = 2) -> tuple[str | None, int | None]:
    """``snippet_around`` for a single finding."""
    return snippet_around(read_source_lines(root, rel_path), line, context)
