"""Data models shared by every analyzer.

``severity`` is RepoGuardian's normalised scale. It is NOT claimed to be
equivalent across tools: ``severity_basis`` records how each value was derived
and ``native`` preserves the tool's own metadata untouched.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["info", "low", "medium", "high"]
AnalyzerStatus = Literal["ok", "unavailable", "failed", "timeout"]


class Finding(BaseModel):
    tool: str
    rule_id: str
    file_path: str  # POSIX-style, relative to the repository root
    line: int = Field(ge=0)
    column: int | None = Field(default=None, ge=0)  # 1-based when present
    severity: Severity
    severity_basis: str
    confidence: str | None = None
    message: str
    snippet: str | None = None
    snippet_start_line: int | None = None
    remediation_ref: str | None = None
    native: dict[str, Any] = Field(default_factory=dict)


class AnalyzerResult(BaseModel):
    tool: str
    status: AnalyzerStatus
    version: str | None = None
    detail: str | None = None
    finding_count: int = 0
    duration_ms: int = 0
    # Coverage, taken from what the tool itself says it read. None: the tool did not run or cannot tell.
    files_analyzed: int | None = None
    files_missed: int = 0
    missed_examples: list[str] = Field(default_factory=list)  # first few, for display


class ToolInfo(BaseModel):
    name: str
    available: bool
    version: str | None = None
    detail: str | None = None
    executable: str | None = None
