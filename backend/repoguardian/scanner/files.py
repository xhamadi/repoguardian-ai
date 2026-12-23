from __future__ import annotations

import os
from pathlib import Path

from repoguardian.importers.zip_import import IGNORED_DIRS

PYTHON_SUFFIXES = (".py", ".pyi")


def is_python_file(path: str) -> bool:
    return path.casefold().endswith(PYTHON_SUFFIXES)


def iter_python_files(root: Path, max_files: int = 10_000) -> list[str]:
    """Relative POSIX paths of Python files under ``root``. Symlinks are never followed."""
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d.casefold() not in IGNORED_DIRS and not os.path.islink(os.path.join(dirpath, d))
        )
        for name in sorted(filenames):
            if not is_python_file(name):
                continue
            full = os.path.join(dirpath, name)
            if os.path.islink(full):
                continue
            found.append(Path(full).relative_to(root).as_posix())
            if len(found) >= max_files:
                return found
    return found
