from __future__ import annotations

import os

import pytest
from pydantic import ValidationError

from repoguardian.core.config import AISettings
from repoguardian.core.errors import PatchInvalid
from repoguardian.patching import (
    MAX_FILE_BYTES,
    make_unified_diff,
    read_excerpt,
    read_source_text,
    resolve_repo_file,
    sha256_hex,
    splice_lines,
    validate_proposed_change,
)

ORIGINAL = "import os\n\n\ndef run(cmd):\n    return os.system(cmd)\n"
FIXED = "import subprocess\n\n\ndef run(cmd):\n    return subprocess.run(cmd, check=False)\n"


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "repo"
    (r / "pkg").mkdir(parents=True)
    (r / "app.py").write_text(ORIGINAL, encoding="utf-8")
    (r / "pkg" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    (r / "notes.txt").write_text("hello\n", encoding="utf-8")
    return r


def checks(validation):
    return {c.name: c.passed for c in validation.checks}


# -- path safety ----------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    ["", "/etc/passwd", "../outside.py", "pkg/../../outside.py", "a\\b.py", "a\x00b.py", "pkg//mod.py", "x" * 2000],
)
def test_resolve_rejects_unsafe_paths(root, bad):
    with pytest.raises(PatchInvalid) as exc:
        resolve_repo_file(root, bad)
    assert exc.value.code == "unsafe_path"


def test_resolve_rejects_missing_and_directories(root):
    with pytest.raises(PatchInvalid) as exc:
        resolve_repo_file(root, "nope.py")
    assert exc.value.code == "file_missing"
    with pytest.raises(PatchInvalid):
        resolve_repo_file(root, "pkg")


@pytest.mark.skipif(os.name == "nt", reason="symlink creation needs privileges on Windows")
def test_resolve_rejects_symlinks_and_escapes(root, tmp_path):
    secret = tmp_path / "secret.py"
    secret.write_text("password = 'x'\n")
    (root / "link.py").symlink_to(secret)
    (root / "dirlink").symlink_to(tmp_path)
    for bad in ("link.py", "dirlink/secret.py"):
        with pytest.raises(PatchInvalid):
            resolve_repo_file(root, bad)


def test_read_source_text_enforces_size_and_encoding(root):
    (root / "big.py").write_text("x" * (MAX_FILE_BYTES + 1))
    (root / "bin.py").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(PatchInvalid) as exc:
        read_source_text(root, "big.py")
    assert exc.value.code == "file_too_large"
    with pytest.raises(PatchInvalid) as exc:
        read_source_text(root, "bin.py")
    assert exc.value.code == "not_utf8"
    text, raw = read_source_text(root, "app.py")
    assert text == ORIGINAL and raw == ORIGINAL.encode()


# -- validation -----------------------------------------------------------------


def test_valid_change_passes_every_check_and_produces_a_diff(root):
    v = validate_proposed_change(root, "app.py", FIXED, expected_original_sha256=sha256_hex(ORIGINAL.encode()))
    assert v.ok
    assert all(checks(v).values())
    assert {"source_readable", "base_matches", "size_ok", "no_nul_bytes", "changes_something", "python_syntax"} <= set(checks(v))
    assert v.base_sha256 == sha256_hex(ORIGINAL.encode())
    assert "--- a/app.py" in v.diff and "+++ b/app.py" in v.diff
    assert "-    return os.system(cmd)" in v.diff
    assert "+    return subprocess.run(cmd, check=False)" in v.diff


def test_validation_never_modifies_the_repository(root):
    before = (root / "app.py").read_bytes()
    validate_proposed_change(root, "app.py", FIXED)
    assert (root / "app.py").read_bytes() == before


@pytest.mark.parametrize(
    ("content", "failed_check"),
    [
        (ORIGINAL, "changes_something"),
        ("def broken(:\n", "python_syntax"),
        ("x = 1\x00\n", "no_nul_bytes"),
        ("x = 1\n" * (MAX_FILE_BYTES // 6 + 10), "size_ok"),
    ],
)
def test_bad_proposals_fail_the_matching_check(root, content, failed_check):
    v = validate_proposed_change(root, "app.py", content)
    assert not v.ok
    assert checks(v)[failed_check] is False
    assert failed_check in v.failure_summary()


def test_stale_base_hash_is_detected(root):
    v = validate_proposed_change(root, "app.py", FIXED, expected_original_sha256="0" * 64)
    assert not v.ok and checks(v)["base_matches"] is False


def test_non_python_files_skip_the_syntax_check(root):
    v = validate_proposed_change(root, "notes.txt", "def broken(:\n")
    assert v.ok and "python_syntax" not in checks(v)


def test_unreadable_target_fails_without_raising(root):
    v = validate_proposed_change(root, "../outside.py", "x = 1\n")
    assert not v.ok and checks(v) == {"source_readable": False}
    assert v.diff == ""


def test_oversized_change_is_rejected(root):
    (root / "pkg" / "mod.py").write_text("a = 1\n" * 10, encoding="utf-8")
    proposed = "".join(f"line_{i} = {i}\n" for i in range(2100))
    v = validate_proposed_change(root, "pkg/mod.py", proposed)
    assert checks(v)["change_is_bounded"] is False


# -- diff / splice / excerpt -------------------------------------------------------


def test_diff_handles_missing_trailing_newline():
    diff = make_unified_diff("a.py", "x = 1", "x = 2\n")
    assert "\\ No newline at end of file" in diff
    assert make_unified_diff("a.py", "same\n", "same\n") == ""


def test_diff_preserves_crlf():
    diff = make_unified_diff("a.py", "a\r\nb\r\n", "a\r\nc\r\n")
    assert "-b\r\n" in diff and "+c\r\n" in diff


@pytest.mark.parametrize(
    ("original", "start", "end", "replacement", "expected"),
    [
        ("a\nb\nc\n", 2, 2, "X", "a\nX\nc\n"),
        ("a\nb\nc\n", 2, 3, "X\nY\n", "a\nX\nY\n"),
        ("a\nb\nc\n", 1, 3, "", "" ),
        ("a\nb\nc", 3, 3, "Z", "a\nb\nZ"),  # last line had no newline: none is added
        ("a\r\nb\r\nc\r\n", 2, 2, "X\nY", "a\r\nX\r\nY\r\nc\r\n"),  # CRLF file stays CRLF
    ],
)
def test_splice_lines(original, start, end, replacement, expected):
    assert splice_lines(original, start, end, replacement) == expected


@pytest.mark.parametrize(("start", "end"), [(0, 1), (2, 1), (1, 9), (-1, 2)])
def test_splice_rejects_bad_ranges(start, end):
    with pytest.raises(ValueError):
        splice_lines("a\nb\n", start, end, "x")


def test_read_excerpt_window_and_budget(root):
    (root / "long.py").write_text("".join(f"line{i:03d}\n" for i in range(1, 101)))
    text, start, end = read_excerpt(root, "long.py", 50, 3, 3, 10_000)
    assert (start, end) == (47, 53) and text.splitlines()[3] == "line050"
    # A small budget shrinks the window but keeps it around the target line.
    text, start, end = read_excerpt(root, "long.py", 50, 40, 40, 40)
    assert start <= 50 <= end and len(text) <= 40


@pytest.mark.parametrize("line", [0, 999])
def test_read_excerpt_out_of_range_or_unreadable(root, line):
    assert read_excerpt(root, "app.py", line, 2, 2, 1000) is None
    assert read_excerpt(root, "../x.py", 1, 2, 2, 1000) is None


def test_ai_settings_reject_hostile_model_names():
    with pytest.raises(ValidationError):
        AISettings(model="llama; rm -rf /")
    assert AISettings(model="qwen2.5-coder:1.5b").model == "qwen2.5-coder:1.5b"
