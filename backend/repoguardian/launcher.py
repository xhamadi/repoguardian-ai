"""Desktop launcher: starts the local server and opens the UI in the default browser.

Used by ``python -m repoguardian.launcher`` and as the entry point of the Windows executable build
(see scripts/build-exe.ps1). Unlike ``cli serve`` it picks a free port, reuses an already-running
instance instead of starting a second one, and (when frozen) points the app at the bundled UI,
the bundled Ruff and a per-user data directory.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from collections.abc import MutableMapping
from pathlib import Path

from repoguardian import __version__
from repoguardian.parsing import WORKER_FLAG, worker_main

APP_DIRNAME = "RepoGuardianAI"
HOST = "127.0.0.1"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_dir() -> Path:
    """Folder holding bundled resources (PyInstaller's extraction dir, else next to the executable)."""
    return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))


def configure_environment(
    *, frozen: bool | None = None, bundle: Path | None = None, environ: MutableMapping[str, str] | None = None
) -> None:
    """Prepare environment variables for a frozen build. Does nothing when running from source."""
    env = os.environ if environ is None else environ
    if not (is_frozen() if frozen is None else frozen):
        return
    root = bundle or bundle_dir()
    env.setdefault("REPOGUARDIAN_FRONTEND_DIR", str(root / "frontend"))
    bin_dir = root / "bin"
    if bin_dir.is_dir():  # bundled analyzers (ruff) are found through PATH by the scanner
        env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")
    if "REPOGUARDIAN_DATA_DIR" not in env:
        base = env.get("LOCALAPPDATA") or str(Path.home())
        env["REPOGUARDIAN_DATA_DIR"] = str(Path(base) / APP_DIRNAME / "data")


def probe(port: int, timeout: float = 1.0) -> bool:
    """True if a RepoGuardian API answers on this port."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/v1/health", timeout=timeout) as resp:  # noqa: S310
            body = json.loads(resp.read(65536))
        # /health is cheap (no analyzer version checks), so a short timeout is safe.
        return isinstance(body, dict) and body.get("status") == "ok" and "version" in body
    except (OSError, ValueError):
        return False


def _bindable(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, port))
        except OSError:
            return False
    return True


def choose_port(preferred: int, tries: int = 10) -> tuple[str, int]:
    """('existing', port) if RepoGuardian already runs on one of the ports, else ('new', free_port)."""
    for port in range(preferred, preferred + tries):
        if probe(port):
            return "existing", port
        if _bindable(port):
            return "new", port
    raise RuntimeError(f"No free port found in {preferred}-{preferred + tries - 1}.")


def _open_when_ready(port: int, open_browser: bool) -> None:
    for _ in range(100):  # up to ~20 s
        if probe(port):
            url = f"http://{HOST}:{port}/"
            print(f"RepoGuardian AI is ready: {url}", flush=True)
            if open_browser:
                webbrowser.open(url)
            return
        time.sleep(0.2)
    print("The server did not become ready in time; check the messages above.", flush=True)


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments[:1] == [WORKER_FLAG]:  # the packaged executable starts itself to parse files, see parsing.py
        return worker_main(arguments[1])
    parser = argparse.ArgumentParser(prog="repoguardian-launcher")
    parser.add_argument("--port", type=int, default=8000, help="preferred port (default 8000)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    if sys.stdout is None or sys.stderr is None:  # windowed builds have no console streams
        devnull = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull

    configure_environment()
    kind, port = choose_port(args.port)
    if kind == "existing":
        url = f"http://{HOST}:{port}/"
        print(f"RepoGuardian AI is already running: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    import uvicorn

    from repoguardian.api.main import create_app

    print(f"RepoGuardian AI {__version__}")
    print(f"Data folder: {os.environ.get('REPOGUARDIAN_DATA_DIR', 'data (relative to the current folder)')}")
    print("Close this window (or press Ctrl+C) to stop RepoGuardian.\n", flush=True)
    threading.Thread(target=_open_when_ready, args=(port, not args.no_browser), daemon=True).start()
    try:
        # Loopback only: the local API must never be reachable from other computers.
        uvicorn.run(create_app(), host=HOST, port=port, log_level="warning")
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
