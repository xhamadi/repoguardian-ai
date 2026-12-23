"""Safe execution of external analyzer binaries.

Guarantees: argument arrays only (``shell=False``), an absolute executable
path, a scrubbed environment (no inherited secrets/tokens), no stdin, a hard
timeout, and a hard cap on captured output that kills the process when
exceeded. The caller chooses the working directory; analyzers pass an empty
temporary directory so nothing in an imported repository can be picked up via
cwd-relative configuration discovery.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path


def find_tool(name: str) -> str | None:
    """Locate an analyzer: first next to the running Python, then on PATH.

    The scripts start the server with the virtual environment's python.exe without activating the
    environment, so tools installed there are usually not on PATH.
    """
    filename = f"{name}.exe" if os.name == "nt" else name
    for folder in (sysconfig.get_path("scripts"), os.path.dirname(sys.executable)):
        if folder and os.path.isfile(os.path.join(folder, filename)):
            return os.path.join(folder, filename)
    return shutil.which(name)


PROBE_TIMEOUT_S = 60  # Bandit was seen to need more than 20 s to start while a local model was loading


class ToolUnavailable(Exception):
    """The requested executable is missing or could not be started."""


@dataclass(frozen=True)
class RunResult:
    returncode: int | None  # None when the process was killed for timing out
    stdout: bytes
    stderr: bytes
    timed_out: bool
    truncated: bool
    duration_ms: int


# Only variables a Python tool needs to start. Tokens, API keys and anything
# else in the parent environment are deliberately not forwarded.
_ENV_PASSTHROUGH = (
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR",
    "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL",
)  # fmt: skip


def minimal_env() -> dict[str, str]:
    env = {k: os.environ[k] for k in _ENV_PASSTHROUGH if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def run_tool(
    argv: Sequence[str],
    *,
    cwd: Path,
    timeout_s: float,
    max_output_bytes: int,
) -> RunResult:
    exe = Path(argv[0])
    if not exe.is_absolute() or not exe.is_file():
        raise ToolUnavailable(f"executable not found or not an absolute path: {argv[0]}")

    started = time.monotonic()
    try:
        proc = subprocess.Popen(  # noqa: S603 - argv is an explicit list, shell=False
            list(argv),
            cwd=str(cwd),
            env=minimal_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
        )
    except OSError as exc:
        raise ToolUnavailable(f"could not start {exe.name}: {exc.strerror or exc}") from None

    truncated = threading.Event()
    out_buf = bytearray()
    err_buf = bytearray()

    def pump(stream, buf: bytearray) -> None:
        # Keeps draining after the cap so the child never blocks on a full pipe.
        while True:
            chunk = stream.read1(65536)
            if not chunk:
                return
            room = max_output_bytes - len(buf)
            if len(chunk) > room:
                buf += chunk[: max(room, 0)]
                truncated.set()
                proc.kill()
            else:
                buf += chunk

    threads = [
        threading.Thread(target=pump, args=(proc.stdout, out_buf), daemon=True),
        threading.Thread(target=pump, args=(proc.stderr, err_buf), daemon=True),
    ]
    for t in threads:
        t.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        proc.wait()
    for t in threads:
        t.join(timeout=5)
    proc.stdout.close()
    proc.stderr.close()

    return RunResult(
        returncode=None if timed_out else proc.returncode,
        stdout=bytes(out_buf),
        stderr=bytes(err_buf),
        timed_out=timed_out,
        truncated=truncated.is_set(),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
