"""Validation and diffing of proposed changes.

Nothing in this module ever writes to an imported repository. A proposal is a
full replacement of ONE existing file, held in the database; "approving" it
only marks it so a patch can be exported.

What validation establishes: the target is a regular file inside the
repository, it is the same file the proposal was made against (SHA-256), the
change is non-empty and bounded, and Python output still parses.

What it does NOT establish: that the change is correct, safe or fixes the
finding. Every check below is structural. Proposals therefore always carry
verification_status='not_verified'.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from repoguardian.core.errors import PatchInvalid

MAX_FILE_BYTES = 1024 * 1024
MAX_CHANGED_LINES = 2000
PYTHON_SUFFIXES = (".py", ".pyi")


@dataclass
class PatchCheck:
    name: str
    passed: bool
    detail: str


@dataclass
class PatchValidation:
    ok: bool
    checks: list[PatchCheck] = field(default_factory=list)
    diff: str = ""
    base_sha256: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)

    def failure_summary(self) -> str:
        return "; ".join(f"{c.name}: {c.detail}" for c in self.checks if not c.passed)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_repo_file(root: Path, rel_path: str) -> Path:
    """Resolve ``rel_path`` to a regular, non-symlink file strictly inside ``root``."""
    if not rel_path or len(rel_path) > 1024 or "\x00" in rel_path or "\\" in rel_path:
        raise PatchInvalid("unsafe_path", "The file path is empty, too long or contains forbidden characters.")
    if rel_path.startswith("/") or any(part in ("..", "") for part in rel_path.split("/")):
        raise PatchInvalid("unsafe_path", "The file path must be relative and must not contain '..'.")
    candidate = root / rel_path
    try:
        if candidate.is_symlink():
            raise PatchInvalid("unsafe_path", "Symbolic links are not allowed.")
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        raise PatchInvalid("file_missing", "The file does not exist in the repository.") from None
    if root.resolve() not in resolved.parents:
        raise PatchInvalid("unsafe_path", "The file path resolves outside the repository.")
    if not resolved.is_file():
        raise PatchInvalid("unsafe_path", "The path is not a regular file.")
    return resolved


def read_source_text(root: Path, rel_path: str) -> tuple[str, bytes]:
    """Read a repository file (bounded). Returns (text, raw_bytes). Raises PatchInvalid."""
    path = resolve_repo_file(root, rel_path)
    with open(path, "rb") as fh:
        raw = fh.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise PatchInvalid("file_too_large", f"The file is larger than {MAX_FILE_BYTES // 1024} KiB.")
    try:
        return raw.decode("utf-8"), raw
    except UnicodeDecodeError:
        raise PatchInvalid("not_utf8", "The file is not valid UTF-8 text.") from None


def read_excerpt(
    root: Path, rel_path: str, line: int, before: int, after: int, max_chars: int
) -> tuple[str, int, int] | None:
    """Return (text, first_line, last_line) around ``line``, or None if unreadable."""
    try:
        text, _ = read_source_text(root, rel_path)
    except PatchInvalid:
        return None
    lines = text.splitlines(keepends=True)
    if not lines or line < 1 or line > len(lines):
        return None
    start = max(1, line - before)
    end = min(len(lines), line + after)
    # Shrink the window symmetrically-ish until it fits the context budget.
    while end > start and sum(len(x) for x in lines[start - 1 : end]) > max_chars:
        if end - line >= line - start:
            end -= 1
        else:
            start += 1
    excerpt = "".join(lines[start - 1 : end])
    return excerpt[:max_chars], start, end


def splice_lines(original: str, start: int, end: int, replacement: str) -> str:
    """Replace 1-based inclusive lines ``start..end`` of ``original`` with ``replacement``."""
    lines = original.splitlines(keepends=True)
    if not (1 <= start <= end <= len(lines)):
        raise ValueError("line range is outside the file")
    crlf = "\r\n" in original
    rep = replacement.replace("\r\n", "\n")
    if rep and not rep.endswith("\n") and lines[end - 1].endswith(("\n", "\r")):
        rep += "\n"  # keep the line break the replaced block had
    if crlf:
        rep = rep.replace("\n", "\r\n")
    return "".join(lines[: start - 1]) + rep + "".join(lines[end:])


def _diff_lines(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith(("\n", "\r")):
        lines[-1] += "\n\\ No newline at end of file\n"
    return lines


def make_unified_diff(rel_path: str, original: str, proposed: str) -> str:
    return "".join(
        difflib.unified_diff(
            _diff_lines(original), _diff_lines(proposed), fromfile=f"a/{rel_path}", tofile=f"b/{rel_path}", n=3
        )
    )


def validate_proposed_change(
    root: Path, rel_path: str, proposed: str, *, expected_original_sha256: str | None = None
) -> PatchValidation:
    """Run every structural check. Never raises for a bad proposal; inspect ``ok`` and ``checks``."""
    result = PatchValidation(ok=False)

    def add(name: str, passed: bool, detail: str) -> bool:
        result.checks.append(PatchCheck(name, passed, detail))
        return passed

    try:
        original, raw = read_source_text(root, rel_path)
    except PatchInvalid as exc:
        add("source_readable", False, exc.message)
        return result
    add("source_readable", True, "Target is a regular UTF-8 file inside the repository.")
    result.base_sha256 = sha256_hex(raw)

    if expected_original_sha256 is not None:
        add(
            "base_matches",
            result.base_sha256 == expected_original_sha256,
            "File is identical to the version the proposal was made against."
            if result.base_sha256 == expected_original_sha256
            else "The file differs from the version the proposal was made against (stale proposal).",
        )

    add(
        "size_ok",
        len(proposed.encode("utf-8")) <= MAX_FILE_BYTES,
        f"Proposed content must be at most {MAX_FILE_BYTES // 1024} KiB.",
    )
    add("no_nul_bytes", "\x00" not in proposed, "Proposed content must not contain NUL bytes.")
    add("changes_something", proposed != original, "The proposal must differ from the original.")

    if rel_path.endswith(PYTHON_SUFFIXES):
        try:
            ast.parse(proposed)
            add("python_syntax", True, "Proposed Python parses. This does not show the change is correct.")
        except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
            where = f" (line {exc.lineno})" if isinstance(exc, SyntaxError) and exc.lineno else ""
            add("python_syntax", False, f"Proposed Python does not parse{where}.")

    result.diff = make_unified_diff(rel_path, original, proposed)
    changed = sum(1 for ln in result.diff.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")))
    add(
        "change_is_bounded",
        changed <= MAX_CHANGED_LINES,
        f"At most {MAX_CHANGED_LINES} changed lines ({changed} found).",
    )

    result.ok = all(c.passed for c in result.checks)
    return result
