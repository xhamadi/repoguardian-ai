"""Limited structural checks using Python's ``ast`` module (parse only, never executed).

These are *maintainability heuristics* with fixed thresholds, not defects, and
are labelled as such in every finding's ``severity_basis``. The parsing itself happens in
a separate process, see ``repoguardian.parsing``.
"""

from __future__ import annotations

import time
from typing import Any

from repoguardian.parsing import parse_files
from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext, coverage
from repoguardian.scanner.models import AnalyzerResult, Finding, Severity, ToolInfo

_BASIS = "RepoGuardian heuristic threshold (maintainability signal, not a defect)"


class AstAnalyzer(Analyzer):
    name = "rg-ast"

    def __init__(self, max_function_lines: int = 100, max_args: int = 7, max_nesting: int = 4):
        self.max_function_lines = max_function_lines
        self.max_args = max_args
        self.max_nesting = max_nesting

    def probe(self) -> ToolInfo:
        return ToolInfo(name=self.name, available=True, version="1", detail="built in")

    def _finding(
        self, rel: str, function: dict[str, Any], rule: str, severity: Severity, message: str, measured: int, threshold: int
    ) -> Finding:
        return Finding(
            tool=self.name,
            rule_id=rule,
            file_path=rel,
            line=function["line"],
            column=function["column"],
            severity=severity,
            severity_basis=_BASIS,
            message=message,
            native={"measured": measured, "threshold": threshold},
        )

    def _judge(self, rel: str, function: dict[str, Any]) -> list[Finding]:
        name, lines, args, depth = (function[key] for key in ("name", "lines", "args", "depth"))
        findings: list[Finding] = []
        if lines > self.max_function_lines:
            findings.append(self._finding(
                rel, function, "RG001", "info",
                f"Function '{name}' is {lines} lines long (threshold {self.max_function_lines}).",
                lines, self.max_function_lines,
            ))
        if args > self.max_args:
            findings.append(self._finding(
                rel, function, "RG002", "info",
                f"Function '{name}' takes {args} parameters (threshold {self.max_args}).",
                args, self.max_args,
            ))
        if depth > self.max_nesting:
            findings.append(self._finding(
                rel, function, "RG003", "low",
                f"Function '{name}' nests control flow {depth} levels deep (threshold {self.max_nesting}).",
                depth, self.max_nesting,
            ))
        return findings

    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        started = time.monotonic()
        results = parse_files(
            [ctx.root / rel for rel in ctx.python_files],
            timeout_s=ctx.limits.tool_timeout_s,
            max_file_bytes=ctx.limits.max_ast_file_bytes,
            max_output_bytes=ctx.limits.max_tool_output_bytes,
            limits={"lines": self.max_function_lines, "args": self.max_args, "depth": self.max_nesting},
        ) if ctx.python_files else []
        parsed = [(rel, res) for rel, res in zip(ctx.python_files, results, strict=True) if res["ok"]]
        findings = [f for rel, res in parsed for function in res["functions"] for f in self._judge(rel, function)]
        analyzed = {rel for rel, _ in parsed}
        skipped = len(ctx.python_files) - len(analyzed)
        detail = f"{skipped} file(s) skipped (unparseable, unreadable or too large)" if skipped else None
        return AnalyzerOutput(
            findings=findings,
            result=AnalyzerResult(
                tool=self.name, status="ok", version="1", detail=detail,
                finding_count=len(findings), duration_ms=int((time.monotonic() - started) * 1000),
                **coverage(ctx.python_files, analyzed),
            ),
        )
