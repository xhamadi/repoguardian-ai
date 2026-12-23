from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime


def utcnow_iso() -> str:
    """UTC timestamp with microseconds so ordering within a second is stable."""
    return datetime.now(UTC).isoformat()


def source_lines(text: str) -> list[str]:
    """Split source text into lines (keeping line ends) the way Python counts them: LF, CRLF or CR.

    ``str.splitlines`` also splits on form feeds, U+2028 and others, which shifts line numbers.
    """
    return io.StringIO(text, newline="").readlines()


def new_id() -> str:
    return uuid.uuid4().hex
