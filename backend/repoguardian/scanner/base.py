"""Analyzer interface. New languages/tools implement `Analyzer` and register in registry.py."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from repoguardian.core.config import ScanLimits
from repoguardian.scanner.models import AnalyzerResult, AnalyzerStatus, Finding, ToolInfo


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


class Analyzer(ABC):
    name: str
    languages: tuple[str, ...] = ("python",)

    @abstractmethod
    def probe(self) -> ToolInfo:
        """Cheap availability/version check. Must not raise."""

    @abstractmethod
    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        """Analyze ``ctx.root``. Tool-level problems are reported in the result, not raised."""
