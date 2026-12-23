from __future__ import annotations

import io
import os
import stat
import zipfile

import pytest

from repoguardian.core.config import ImportLimits
from repoguardian.core.errors import ArchiveRejected
from repoguardian.importers.zip_import import _copy_limited, import_zip, split_member_name
from tests.helpers import REGULAR, make_zip, make_zip_entries

LIMITS = ImportLimits()


@pytest.fixture
def dest(tmp_path):
    return tmp_path / "repos" / "r1" / "src"


def assert_rejected(zip_path, dest, code, limits=LIMITS):
    with pytest.raises(ArchiveRejected) as exc:
        import_zip(zip_path, dest, limits)
    assert exc.value.code == code
    # A rejected import must leave nothing behind: no destination, no .partial.
    # Early rejections never create the parent directory at all; later ones create then clean it.
    assert not dest.exists()
    assert not dest.parent.exists() or list(dest.parent.iterdir()) == []


def test_extracts_valid_archive_and_skips_unwanted(tmp_path, dest):
    archive = make_zip(
        tmp_path / "ok.zip",
        {
            "pkg/a.py": "x = 1\n",
            "pkg/b.py": "y = 2\n",
            "README.md": "# hi\n",
            "logo.png": b"\x89PNG....",
            "node_modules/dep/index.js": "module.exports = 1\n",
            ".git/config": "[core]\n",
        },
    )
    summary = import_zip(archive, dest, LIMITS)

    assert sorted(f.path for f in summary.files) == ["README.md", "pkg/a.py", "pkg/b.py"]
    assert summary.primary_language == "Python"
    assert summary.skipped == {"disallowed_extension": 1, "ignored_directory": 2}
    assert (dest / "pkg" / "a.py").read_text() == "x = 1\n"
    assert summary.total_bytes == sum(f.size_bytes for f in summary.files)
    assert not (dest / "node_modules").exists() and not (dest / ".git").exists()
    assert [p.name for p in dest.parent.iterdir()] == ["src"]  # no leftover .partial


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("../evil.py", "path_traversal"),
        ("a/../../evil.py", "path_traversal"),
        ("..\\evil.py", "path_traversal"),  # harmless on Linux, traversal on Windows
        ("a\\..\\..\\evil.py", "path_traversal"),
        ("/etc/evil.py", "absolute_path"),
        ("C:/evil.py", "absolute_path"),
        ("C:\\evil.py", "absolute_path"),
        ("a/b:stream.py", "unsafe_name"),
        ("nul.py", "unsafe_name"),
        ("dir/COM1.txt", "unsafe_name"),
        ("trailing.py.", "unsafe_name"),
        ("trailing_space.py ", "unsafe_name"),
        ("a" * 2000 + ".py", "name_too_long"),
    ],
)
def test_rejects_unsafe_entry_names(tmp_path, dest, name, code):
    archive = make_zip(tmp_path / "bad.zip", {"good.py": "x = 1\n", name: "boom = 1\n"})
    assert_rejected(archive, dest, code)
    assert not list(tmp_path.rglob("evil.py"))  # nothing escaped anywhere


def test_nul_byte_in_name_rejected():
    with pytest.raises(ArchiveRejected) as exc:
        split_member_name("a\x00b.py", LIMITS)
    assert exc.value.code == "unsafe_name"


def test_rejects_symlink_entry(tmp_path, dest):
    archive = make_zip_entries(
        tmp_path / "link.zip",
        [("good.py", "x = 1\n", REGULAR), ("link.py", "/etc/passwd", (stat.S_IFLNK | 0o777) << 16)],
    )
    assert_rejected(archive, dest, "symlink")


@pytest.mark.parametrize("kind", [stat.S_IFIFO, stat.S_IFCHR, stat.S_IFBLK, stat.S_IFSOCK])
def test_rejects_special_files(tmp_path, dest, kind):
    archive = make_zip_entries(tmp_path / "special.zip", [("dev.py", "", (kind | 0o644) << 16)])
    assert_rejected(archive, dest, "special_file")


def test_rejects_encrypted_entry(tmp_path, dest):
    archive = make_zip(tmp_path / "enc.zip", {"secret.py": "x = 1\n"})
    raw = bytearray(archive.read_bytes())
    # Set the "encrypted" bit (0x1) in the central-directory general-purpose flags.
    central = raw.index(b"PK\x01\x02")
    raw[central + 8] |= 0x1
    archive.write_bytes(bytes(raw))
    assert_rejected(archive, dest, "encrypted_entry")


@pytest.mark.parametrize(
    "names",
    [
        ["a.py", "a.py"],
        ["a.py", "A.PY"],  # collides on case-insensitive filesystems
        ["caf\u00e9.py", "cafe\u0301.py"],  # same name after Unicode normalisation
    ],
)
def test_rejects_duplicate_paths(tmp_path, dest, names):
    archive = make_zip_entries(tmp_path / "dup.zip", [(n, "x = 1\n", REGULAR) for n in names])
    assert_rejected(archive, dest, "duplicate_path")


def test_rejects_file_and_directory_with_same_path(tmp_path, dest):
    archive = make_zip(tmp_path / "conflict.zip", {"a": "file", "a/b.py": "x = 1\n"})
    assert_rejected(archive, dest, "path_conflict")


def test_rejects_excessive_depth(tmp_path, dest):
    archive = make_zip(tmp_path / "deep.zip", {"/".join(["d"] * 25) + "/x.py": "x = 1\n"})
    assert_rejected(archive, dest, "too_deep")


def test_rejects_too_many_entries(tmp_path, dest):
    archive = make_zip(tmp_path / "many.zip", {f"f{i}.py": "x = 1\n" for i in range(10)})
    assert_rejected(archive, dest, "too_many_entries", ImportLimits(max_entries=5))


def test_rejects_too_many_files(tmp_path, dest):
    archive = make_zip(tmp_path / "many.zip", {f"f{i}.py": "x = 1\n" for i in range(5)})
    assert_rejected(archive, dest, "too_many_files", ImportLimits(max_files=3))


def test_rejects_oversized_archive(tmp_path, dest):
    archive = make_zip(tmp_path / "big.zip", {"a.py": "x = 1\n" * 100})
    assert_rejected(archive, dest, "archive_too_large", ImportLimits(max_archive_bytes=100))


@pytest.mark.parametrize("content", [b"", b"hello world", b"PK" + b"garbage" * 10])
def test_rejects_non_zip(tmp_path, dest, content):
    path = tmp_path / "notzip.zip"
    path.write_bytes(content)
    assert_rejected(path, dest, "not_a_zip")


def test_rejects_decompression_bomb_by_ratio(tmp_path, dest):
    # 30 MB of zeros deflates to roughly 30 KB: a ratio of about 1000:1.
    archive = make_zip(tmp_path / "bomb.zip", {"bomb.py": b"\0" * (30 * 1024 * 1024)})
    assert archive.stat().st_size < 200 * 1024
    assert_rejected(archive, dest, "compression_ratio")


def test_rejects_total_expanded_size(tmp_path, dest):
    archive = make_zip(tmp_path / "t.zip", {"a.py": os.urandom(600), "b.py": os.urandom(600)})
    assert_rejected(archive, dest, "expanded_too_large", ImportLimits(max_expanded_bytes=1000))


def test_oversized_single_file_is_skipped_not_fatal(tmp_path, dest):
    archive = make_zip(tmp_path / "s.zip", {"big.json": os.urandom(2000), "ok.py": "x = 1\n"})
    summary = import_zip(archive, dest, ImportLimits(max_file_bytes=1000))
    assert [f.path for f in summary.files] == ["ok.py"]
    assert summary.skipped == {"file_too_large": 1}


def test_no_supported_files_rejected(tmp_path, dest):
    archive = make_zip(tmp_path / "img.zip", {"logo.png": b"\x89PNG", "notes.exe": b"MZ"})
    assert_rejected(archive, dest, "no_supported_files")


def test_corrupt_member_cleans_up_partial_extraction(tmp_path, dest):
    # Stored (uncompressed) so we can flip a byte of the second file's data and
    # break its CRC *after* the first file has already been written.
    archive = make_zip(tmp_path / "c.zip", {"a.py": b"A" * 50, "b.py": b"B" * 50}, compression=zipfile.ZIP_STORED)
    raw = bytearray(archive.read_bytes())
    raw[raw.index(b"B" * 50) + 10] ^= 0xFF
    archive.write_bytes(bytes(raw))
    assert_rejected(archive, dest, "corrupt_archive")


def test_existing_destination_is_a_programming_error(tmp_path, dest):
    archive = make_zip(tmp_path / "ok.zip", {"a.py": "x = 1\n"})
    dest.mkdir(parents=True)
    with pytest.raises(FileExistsError):
        import_zip(archive, dest, LIMITS)


def test_leading_dot_slash_and_directory_entries_are_fine(tmp_path, dest):
    archive = make_zip_entries(
        tmp_path / "ok.zip",
        [("./pkg/", b"", (stat.S_IFDIR | 0o755) << 16), ("./pkg/a.py", "x = 1\n", REGULAR)],
    )
    summary = import_zip(archive, dest, LIMITS)
    assert [f.path for f in summary.files] == ["pkg/a.py"]


class TestCopyLimited:
    """Limits must be enforced on bytes actually read, because archive headers can lie."""

    def test_copies_within_limits(self):
        out = io.BytesIO()
        assert _copy_limited(io.BytesIO(b"x" * 500), out, file_cap=1000, total_used=0, total_cap=1000) == 500
        assert out.getvalue() == b"x" * 500

    def test_enforces_per_file_cap(self):
        with pytest.raises(ArchiveRejected) as exc:
            _copy_limited(io.BytesIO(b"\0" * 10_000), io.BytesIO(), file_cap=1000, total_used=0, total_cap=10**9)
        assert exc.value.code == "file_too_large"

    def test_enforces_total_cap_including_prior_files(self):
        with pytest.raises(ArchiveRejected) as exc:
            _copy_limited(io.BytesIO(b"\0" * 600), io.BytesIO(), file_cap=10**9, total_used=500, total_cap=1000)
        assert exc.value.code == "expanded_too_large"


@pytest.mark.parametrize("name", ["con .py", "CONIN$.py", "conout$.txt", "COM\u00b9.py", "pkg/lpt\u00b3.py"])
def test_rejects_less_known_windows_device_names(name):
    with pytest.raises(ArchiveRejected) as exc:
        split_member_name(name, LIMITS)
    assert exc.value.code == "unsafe_name"


@pytest.mark.parametrize("count", [60, 66_000], ids=["zip32", "zip64"])
def test_entry_flood_is_rejected_before_zipfile_loads_it(tmp_path, dest, monkeypatch, count):
    archive = tmp_path / "flood.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        for i in range(count):
            zf.writestr(zipfile.ZipInfo(f"{i}.py"), b"")
    if count == 60:  # the stored entry count is only a claim: make it lie
        data = bytearray(archive.read_bytes())
        data[-14:-10] = b"\x01\x00\x01\x00"
        archive.write_bytes(bytes(data))

    def must_not_run(*args, **kwargs):
        raise AssertionError("zipfile was asked to load the archive")

    monkeypatch.setattr(zipfile, "ZipFile", must_not_run)
    assert_rejected(archive, dest, "too_many_entries", ImportLimits(max_entries=50))


def test_entry_limit_is_exact_and_allows_a_comment(tmp_path, dest):
    archive = make_zip(tmp_path / "a.zip", {f"{i}.py": "x = 1\n" for i in range(5)})
    with zipfile.ZipFile(archive, "a") as zf:
        zf.comment = b"a comment"
    assert len(import_zip(archive, dest, ImportLimits(max_entries=5)).files) == 5


def test_undecodable_entry_name_is_rejected(tmp_path, dest):
    archive = make_zip(tmp_path / "a.zip", {"\u00fcber.py": "x = 1\n"})
    archive.write_bytes(archive.read_bytes().replace("\u00fc".encode(), b"\xff\xff"))
    assert_rejected(archive, dest, "not_a_zip")
