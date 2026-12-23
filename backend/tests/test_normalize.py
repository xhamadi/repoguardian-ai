from __future__ import annotations

import os

import pytest

from repoguardian.scanner.files import iter_python_files
from repoguardian.scanner.normalize import (
    clip,
    read_snippet,
    relative_posix,
    severity_for_bandit,
    severity_for_ruff,
)


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("invalid-syntax", "high"),
        (None, "high"),
        ("E902", "high"),
        ("F821", "medium"),  # undefined name
        ("F601", "low"),
        ("F632", "medium"),
        ("F706", "medium"),
        ("F507", "medium"),
        ("F401", "low"),  # unused import
        ("F541", "low"),  # f-string without placeholders is style, not a runtime error
        ("F811", "low"),
        ("B006", "low"),
    ],
)
def test_ruff_severity_heuristic(code, expected):
    severity, basis = severity_for_ruff(code)
    assert severity == expected
    assert "heuristic" in basis


@pytest.mark.parametrize(
    ("native", "expected"),
    [("HIGH", "high"), ("medium", "medium"), ("Low", "low"), (None, "low"), ("WEIRD", "low")],
)
def test_bandit_severity(native, expected):
    assert severity_for_bandit(native)[0] == expected


def test_bandit_unknown_severity_says_it_was_defaulted():
    assert "defaulted" in severity_for_bandit("WEIRD")[1]
    assert severity_for_bandit("HIGH")[1] == "Bandit native issue_severity"


def test_relative_posix(tmp_path):
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    assert relative_posix(str(root / "pkg" / "a.py"), root) == "pkg/a.py"
    assert relative_posix(str(tmp_path / "elsewhere.py"), root) is None
    assert relative_posix(str(root / ".." / "x.py"), root) is None
    assert relative_posix(None, root) is None
    assert relative_posix("", root) is None


@pytest.mark.skipif(os.name == "nt", reason="symlink creation needs privileges on Windows")
def test_relative_posix_rejects_symlink_escape(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    assert relative_posix(str(root / "link" / "secret.py"), root) is None


def test_read_snippet_returns_context_window(tmp_path):
    (tmp_path / "a.py").write_text("\n".join(f"line{i}" for i in range(1, 11)) + "\n")
    snippet, start = read_snippet(tmp_path, "a.py", 5)
    assert start == 3
    assert snippet == "line3\nline4\nline5\nline6\nline7"
    snippet, start = read_snippet(tmp_path, "a.py", 1)
    assert start == 1 and snippet.startswith("line1\nline2\nline3")


@pytest.mark.parametrize("line", [0, -1, 999])
def test_read_snippet_out_of_range(tmp_path, line):
    (tmp_path / "a.py").write_text("one\ntwo\n")
    assert read_snippet(tmp_path, "a.py", line) == (None, None)


def test_read_snippet_will_not_leave_the_root(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "secret.py").write_text("password = 'hunter2'\n")
    assert read_snippet(root, "../secret.py", 1) == (None, None)
    assert read_snippet(root, "missing.py", 1) == (None, None)


@pytest.mark.skipif(os.name == "nt", reason="symlink creation needs privileges on Windows")
def test_read_snippet_will_not_follow_symlinks(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "secret.py").write_text("password = 'hunter2'\n")
    (root / "link.py").symlink_to(tmp_path / "secret.py")
    assert read_snippet(root, "link.py", 1) == (None, None)


def test_read_snippet_truncates_long_lines_and_total(tmp_path):
    (tmp_path / "a.py").write_text(("x" * 5000 + "\n") * 5)
    snippet, _ = read_snippet(tmp_path, "a.py", 3)
    assert max(len(line) for line in snippet.splitlines()) <= 300
    assert len(snippet) <= 1500


def test_clip():
    assert clip("short") == "short"
    clipped = clip("x" * 3000, 100)
    assert len(clipped) == 100 and clipped.endswith("…")


@pytest.mark.skipif(os.name == "nt", reason="symlink creation needs privileges on Windows")
def test_iter_python_files_skips_ignored_dirs_and_symlinks(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n")
    (tmp_path / "pkg" / "types.pyi").write_text("x: int\n")
    (tmp_path / "pkg" / "notes.txt").write_text("hi\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "b.py").write_text("x = 1\n")
    (tmp_path / "linked.py").symlink_to(tmp_path / "pkg" / "a.py")
    assert iter_python_files(tmp_path) == ["pkg/a.py", "pkg/types.pyi"]
