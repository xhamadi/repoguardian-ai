"""Command line entry points: ``python -m repoguardian.cli <migrate|doctor|serve>``."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from typing import Any

from repoguardian import __version__
from repoguardian.core.config import Settings
from repoguardian.scanner.registry import default_analyzers
from repoguardian.storage.store import Store


def build_doctor_report(settings: Settings) -> dict[str, Any]:
    return {
        "version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "data_dir": str(settings.data_dir),
        "tools": [a.probe().model_dump() for a in default_analyzers()],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="repoguardian")
    parser.add_argument("command", choices=["migrate", "doctor", "serve"])
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    settings.ensure_dirs()

    if args.command == "migrate":
        applied = Store(settings.db_path).migrate()
        print(f"Applied migrations: {applied or 'none (already up to date)'}")
        return 0
    if args.command == "doctor":
        print(json.dumps(build_doctor_report(settings), indent=2))
        return 0

    import uvicorn  # imported lazily so migrate/doctor work without the web stack

    # Bound to localhost only; never expose the local API on all interfaces by default.
    uvicorn.run("repoguardian.api.main:create_app", factory=True, host="127.0.0.1", port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
