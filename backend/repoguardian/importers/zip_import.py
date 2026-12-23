"""Safe ZIP import.

Policy: an archive is *rejected as a whole* if any entry is unsafe (traversal,
absolute path, symlink, device/special file, encrypted, duplicate, too deep),
because a hostile entry means the archive cannot be trusted. Entries that are
merely unwanted (ignored directories, unsupported extensions, oversized files)
are *skipped* and counted in the import summary.

Validation happens in two passes. Pass 1 inspects every entry's metadata and
extracts nothing. Pass 2 streams the accepted files into a private ".partial"
directory, enforcing size limits on the bytes actually read (archive headers
can lie), then atomically renames it into place. Any failure removes the
partial directory, so a rejected import leaves nothing behind.

Extraction only ever creates regular files with `open(..., "xb")`; symlinks are
never created and no archive content is executed.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import struct
import unicodedata
import uuid
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from repoguardian.core.config import ImportLimits
from repoguardian.core.errors import ArchiveRejected

ALLOWED_EXTENSIONS = frozenset(
    {
        ".py", ".pyi", ".txt", ".md", ".rst", ".toml", ".cfg", ".ini", ".json",
        ".yaml", ".yml", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".sh",
        ".bat", ".ps1", ".sql", ".xml", ".csv", ".lock", ".gitignore",
    }
)  # fmt: skip
ALLOWED_FILENAMES = frozenset(
    {"license", "makefile", "dockerfile", "readme", "copying", "notice", "requirements"}
)
IGNORED_DIRS = frozenset(
    {
        ".git", "node_modules", "__pycache__", ".venv", "venv", ".tox",
        ".mypy_cache", ".ruff_cache", ".pytest_cache", "site-packages",
    }
)  # fmt: skip
LANGUAGE_BY_EXT = {
    ".py": "Python", ".pyi": "Python",
    ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript",
    ".html": "HTML", ".css": "CSS",
}  # fmt: skip

# Names Windows treats as devices regardless of extension.
_WINDOWS_RESERVED = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"{port}{i}" for port in ("com", "lpt") for i in "123456789\u00b9\u00b2\u00b3"}  # superscripts count too
)
# Characters that are control codes, NTFS stream separators or illegal on Windows.
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
_CHUNK = 64 * 1024


@dataclass(frozen=True)
class ImportedFile:
    path: str  # POSIX-style, relative to the repository root
    size_bytes: int
    language: str | None


@dataclass
class ImportSummary:
    files: list[ImportedFile] = field(default_factory=list)
    total_bytes: int = 0
    skipped: dict[str, int] = field(default_factory=dict)
    primary_language: str | None = None


@dataclass(frozen=True)
class _Entry:
    info: zipfile.ZipInfo
    parts: tuple[str, ...]
    is_dir: bool


def _show(name: str) -> str:
    return repr(name if len(name) <= 80 else name[:77] + "...")


def split_member_name(name: str, limits: ImportLimits) -> tuple[str, ...]:
    """Validate an archive member name and return its normalised path parts.

    Backslashes are treated as separators so a name that is harmless on Linux
    but traverses on Windows (``..\\evil.py``) is rejected everywhere.
    An empty tuple means the entry refers to the archive root (``./``).
    """
    if len(name) > limits.max_name_length:
        raise ArchiveRejected("name_too_long", f"Archive entry name is too long: {_show(name)}")
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or _DRIVE_PREFIX.match(normalized):
        raise ArchiveRejected("absolute_path", f"Archive entry uses an absolute path: {_show(name)}")
    parts: list[str] = []
    for part in normalized.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ArchiveRejected("path_traversal", f"Archive entry escapes the archive root: {_show(name)}")
        if _BAD_CHARS.search(part) or part.endswith((" ", ".")):
            raise ArchiveRejected("unsafe_name", f"Archive entry has an unsafe name: {_show(name)}")
        if part.split(".", 1)[0].rstrip(" ").casefold() in _WINDOWS_RESERVED:
            raise ArchiveRejected("unsafe_name", f"Archive entry uses a reserved name: {_show(name)}")
        parts.append(unicodedata.normalize("NFC", part))
    if len(parts) > limits.max_depth:
        raise ArchiveRejected("too_deep", f"Archive entry is nested too deeply: {_show(name)}")
    return tuple(parts)


def _reject_entry_flood(archive_path: Path, limits: ImportLimits) -> None:
    """Count directory records before ``zipfile`` turns each one into an object.

    The entry count stored in the archive can lie, so the records themselves are walked. Finding the
    directory uses ``zipfile``'s own (private) helper on purpose: a second parser could disagree with
    the one that reads the archive afterwards. Damaged archives are left for ``zipfile`` to reject.
    """
    with open(archive_path, "rb") as fh:
        end = zipfile._EndRecData(fh)
        if not end:
            return
        size, location = end[zipfile._ECD_SIZE], end[zipfile._ECD_LOCATION]
        starts = [location - size]
        if end[zipfile._ECD_SIGNATURE] == zipfile.stringEndArchive64:
            # Older Python versions report the location of the plain end record for ZIP64 archives too.
            starts.append(starts[0] - zipfile.sizeEndCentDir64 - zipfile.sizeEndCentDir64Locator)
        for start in starts:
            if size > 0 and start >= 0:
                fh.seek(start)
                if _more_records_than(fh.read(size), limits.max_entries):
                    raise ArchiveRejected("too_many_entries", f"Archive has more than {limits.max_entries} entries.")


def _more_records_than(directory: bytes, limit: int) -> bool:
    count = position = 0
    while directory[position : position + 4] == zipfile.stringCentralDir:
        count += 1
        if count > limit:
            return True
        lengths = directory[position + 28 : position + 34]  # name, extra field and comment lengths
        if len(lengths) < 6:
            return False
        position += zipfile.sizeCentralDir + sum(struct.unpack("<3H", lengths))
    return False


def _validate(infos: list[zipfile.ZipInfo], limits: ImportLimits) -> list[_Entry]:
    """Pass 1: metadata-only checks on every entry. Extracts nothing."""
    if len(infos) > limits.max_entries:
        raise ArchiveRejected("too_many_entries", f"Archive has more than {limits.max_entries} entries.")
    entries: list[_Entry] = []
    file_keys: set[tuple[str, ...]] = set()
    dir_keys: set[tuple[str, ...]] = set()
    for info in infos:
        if info.flag_bits & 0x1:
            raise ArchiveRejected("encrypted_entry", f"Encrypted entries are not supported: {_show(info.filename)}")
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode):
            raise ArchiveRejected("symlink", f"Symbolic links are not allowed: {_show(info.filename)}")
        if stat.S_ISCHR(mode) or stat.S_ISBLK(mode) or stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode):
            raise ArchiveRejected("special_file", f"Special files are not allowed: {_show(info.filename)}")
        parts = split_member_name(info.filename, limits)
        if not parts:
            continue
        is_dir = info.filename.replace("\\", "/").endswith("/")
        # Case-insensitive + NFC keys: two names that collide on Windows/macOS
        # filesystems are duplicates even if the bytes differ.
        key = tuple(p.casefold() for p in parts)
        if is_dir:
            dir_keys.update(key[: i + 1] for i in range(len(key)))
        else:
            if key in file_keys:
                raise ArchiveRejected("duplicate_path", f"Duplicate path in archive: {_show(info.filename)}")
            file_keys.add(key)
            dir_keys.update(key[: i + 1] for i in range(len(key) - 1))
        entries.append(_Entry(info, parts, is_dir))
    if file_keys & dir_keys:
        raise ArchiveRejected("path_conflict", "Archive contains a path used as both a file and a directory.")
    return entries


def _extension_allowed(filename: str) -> bool:
    lowered = filename.casefold()
    if lowered in ALLOWED_FILENAMES:
        return True
    return Path(lowered).suffix in ALLOWED_EXTENSIONS or lowered in ALLOWED_EXTENSIONS


def _check_ratio(info: zipfile.ZipInfo, limits: ImportLimits) -> None:
    if info.file_size <= limits.ratio_floor_bytes:
        return
    if info.compress_size <= 0 or info.file_size / info.compress_size > limits.max_ratio:
        raise ArchiveRejected(
            "compression_ratio",
            f"Entry has a suspicious compression ratio (possible decompression bomb): {_show(info.filename)}",
        )


def _plan(entries: list[_Entry], limits: ImportLimits) -> tuple[list[_Entry], Counter[str]]:
    skipped: Counter[str] = Counter()
    plan: list[_Entry] = []
    declared_total = 0
    for entry in entries:
        if entry.is_dir:
            continue
        if any(p.casefold() in IGNORED_DIRS for p in entry.parts[:-1]):
            skipped["ignored_directory"] += 1
            continue
        if not _extension_allowed(entry.parts[-1]):
            skipped["disallowed_extension"] += 1
            continue
        # Ratio is checked before the size skip so a bomb is rejected, not merely skipped.
        _check_ratio(entry.info, limits)
        if entry.info.file_size > limits.max_file_bytes:
            skipped["file_too_large"] += 1
            continue
        declared_total += entry.info.file_size
        plan.append(entry)
    if len(plan) > limits.max_files:
        raise ArchiveRejected("too_many_files", f"Archive has more than {limits.max_files} supported files.")
    if declared_total > limits.max_expanded_bytes:
        raise ArchiveRejected("expanded_too_large", "Archive would expand beyond the allowed total size.")
    return plan, skipped


def _copy_limited(src: BinaryIO, dst: BinaryIO, *, file_cap: int, total_used: int, total_cap: int) -> int:
    """Copy while enforcing limits on bytes actually read, not on header claims."""
    written = 0
    while True:
        chunk = src.read(_CHUNK)
        if not chunk:
            return written
        written += len(chunk)
        if written > file_cap:
            raise ArchiveRejected("file_too_large", "An entry is larger than its header declared; archive rejected.")
        if total_used + written > total_cap:
            raise ArchiveRejected("expanded_too_large", "Archive expanded beyond the allowed total size.")
        dst.write(chunk)


def _strip_single_root(entries: list[_Entry]) -> list[_Entry]:
    """GitHub archives wrap everything in one ``<repo>-<ref>/`` directory; drop it.

    Only applied when EVERY entry lives under the same single top-level directory.
    """
    if not entries or len({e.parts[0].casefold() for e in entries}) != 1:
        return entries
    stripped: list[_Entry] = []
    for entry in entries:
        if len(entry.parts) == 1 and not entry.is_dir:
            return entries  # a file at the top level: there is no wrapper directory
        rest = entry.parts[1:]
        if rest:
            stripped.append(_Entry(entry.info, rest, entry.is_dir))
    return stripped


def import_zip(
    archive_path: Path, dest_dir: Path, limits: ImportLimits, *, strip_single_root: bool = False
) -> ImportSummary:
    """Validate and extract ``archive_path`` into the new directory ``dest_dir``.

    Raises ArchiveRejected on any validation failure; in that case ``dest_dir``
    is not created and no partial output remains.
    """
    archive_path = Path(archive_path)
    dest_dir = Path(dest_dir)
    if dest_dir.exists():
        raise FileExistsError(f"destination already exists: {dest_dir}")

    size = archive_path.stat().st_size
    if size > limits.max_archive_bytes:
        raise ArchiveRejected("archive_too_large", "Archive exceeds the maximum upload size.")
    with open(archive_path, "rb") as fh:
        if fh.read(2) != b"PK":
            raise ArchiveRejected("not_a_zip", "The file is not a ZIP archive.")
    try:
        _reject_entry_flood(archive_path, limits)
        zf = zipfile.ZipFile(archive_path)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, NotImplementedError):
        raise ArchiveRejected("not_a_zip", "The file is not a readable ZIP archive.") from None

    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    partial = dest_dir.parent / f".{dest_dir.name}.{uuid.uuid4().hex[:8]}.partial"
    try:
        with zf:
            entries = _validate(zf.infolist(), limits)
            if strip_single_root:
                entries = _strip_single_root(entries)
            plan, skipped = _plan(entries, limits)
            if not plan:
                raise ArchiveRejected("no_supported_files", "The archive contains no supported source files.")
            partial.mkdir()
            summary = _extract(zf, plan, partial, limits)
        summary.skipped = dict(skipped)
        os.replace(partial, dest_dir)
    except ArchiveRejected:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):
        shutil.rmtree(partial, ignore_errors=True)
        raise ArchiveRejected("corrupt_archive", "The archive is corrupt or uses an unsupported compression method.") from None
    except OSError:
        shutil.rmtree(partial, ignore_errors=True)
        raise ArchiveRejected("extract_failed", "A file from the archive could not be written to disk.") from None
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return summary


def _extract(zf: zipfile.ZipFile, plan: list[_Entry], partial: Path, limits: ImportLimits) -> ImportSummary:
    root = partial.resolve()
    summary = ImportSummary()
    language_counts: Counter[str] = Counter()
    for entry in plan:
        target = root.joinpath(*entry.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        resolved_parent = target.parent.resolve()
        # Belt and braces: names were already validated, but never write outside root.
        if resolved_parent != root and root not in resolved_parent.parents:
            raise ArchiveRejected("path_traversal", "Archive entry resolved outside the import directory.")
        with zf.open(entry.info) as src, open(target, "xb") as out:
            written = _copy_limited(
                src,
                out,
                file_cap=limits.max_file_bytes,
                total_used=summary.total_bytes,
                total_cap=limits.max_expanded_bytes,
            )
        summary.total_bytes += written
        language = LANGUAGE_BY_EXT.get(target.suffix.casefold())
        if language:
            language_counts[language] += 1
        summary.files.append(ImportedFile("/".join(entry.parts), written, language))
    if language_counts:
        summary.primary_language = language_counts.most_common(1)[0][0]
    return summary
