"""Analyzer interface. New languages/tools implement `Analyzer` and register in registry.py."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from repoguardian.core.config import ScanLimits
from repoguardian.scanner.models import AnalyzerResult, AnalyzerStatus, Finding, ToolInfo

MAX_MISSED_EXAMPLES = 20


@dataclass
class ScanContext:
    root: Path  # repository source root (never executed, only read)
    limits: ScanLimits
    python_files: list[str] = field(default_factory=list)  # relative POSIX paths


@dataclass
class AnalyzerOutput:
    findings: list[Finding]
    result: AnalyzerResult

    @classmethod
    def without_findings(
        cls,
        tool: str,
        status: AnalyzerStatus,
        detail: str | None,
        *,
        version: str | None = None,
        duration_ms: int = 0,
    ) -> AnalyzerOutput:
        return cls(
            findings=[],
            result=AnalyzerResult(
                tool=tool, status=status, version=version, detail=detail, duration_ms=duration_ms
            ),
        )


def coverage(expected: list[str], analyzed: set[str]) -> dict[str, Any]:
    """AnalyzerResult fields comparing the files a tool read with the files it was supposed to read."""
    missed = [f for f in expected if f not in analyzed]
    return {
        "files_analyzed": len(expected) - len(missed),
        "files_missed": len(missed),
        "missed_examples": missed[:MAX_MISSED_EXAMPLES],
    }


class Analyzer(ABC):
    name: str
    languages: tuple[str, ...] = ("python",)

    @abstractmethod
    def probe(self) -> ToolInfo:
        """Cheap availability/version check. Must not raise."""

    @abstractmethod
    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        """Analyze ``ctx.root``. Tool-level problems are reported in the result, not raised."""
