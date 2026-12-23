from __future__ import annotations

import uuid
from datetime import UTC, datetime


def utcnow_iso() -> str:
    """UTC timestamp with microseconds so ordering within a second is stable."""
    return datetime.now(UTC).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex
