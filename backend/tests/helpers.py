"""Shared test helpers. All fixtures are inert text; nothing here is ever executed."""

from __future__ import annotations

import stat
import warnings
import zipfile
from pathlib import Path

REGULAR = (stat.S_IFREG | 0o644) << 16

# A tiny repository with known problems, plus hostile tool configuration that
# would hide every finding if RepoGuardian honoured it.
FIXTURE_REPO: dict[str, str] = {
    "app.py": (
        "import os  # noqa: F401\n"
        "import sys\n"
        "\n"
        "\n"
        "def f(x):\n"
        "    return undefined_name + x\n"
        "\n"
        "\n"
        "def g(items=[]):\n"
        "    return items\n"
    ),
    "broken.py": "def (:\n    pass\n",
    "ruff.toml": '[lint]\nselect = []\nignore = ["F", "B", "E"]\nexclude = ["*.py"]\n',
    "pyproject.toml": '[tool.ruff]\nexclude = ["*.py"]\n',
}


def write_repo(root: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))  # exact bytes: text mode turns LF into CRLF on Windows
    return root


def make_zip_entries(
    path: Path,
    entries: list[tuple[str, bytes | str, int]],
    compression: int = zipfile.ZIP_DEFLATED,
) -> Path:
    """Build a zip from (name, data, external_attr) tuples. Allows hostile names and attributes."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # zipfile warns about duplicate names, which we want to create
        with zipfile.ZipFile(path, "w", compression) as zf:
            for name, data, attr in entries:
                info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = compression
                info.external_attr = attr
                zf.writestr(info, data)
    return path


def make_zip(path: Path, files: dict[str, bytes | str], compression: int = zipfile.ZIP_DEFLATED) -> Path:
    return make_zip_entries(path, [(name, data, REGULAR) for name, data in files.items()], compression)
