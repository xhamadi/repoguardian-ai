"""Limited structural checks using Python's ``ast`` module (parse only, never executed).

These are *maintainability heuristics* with fixed thresholds, not defects, and
are labelled as such in every finding's ``severity_basis``.
"""

from __future__ import annotations

import ast
import time

from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext, coverage
from repoguardian.scanner.models import AnalyzerResult, Finding, Severity, ToolInfo

_BASIS = "RepoGuardian heuristic threshold (maintainability signal, not a defect)"
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
_BLOCKS = tuple(
    getattr(ast, n)
    for n in ("If", "For", "AsyncFor", "While", "Try", "TryStar", "With", "AsyncWith", "Match")
    if hasattr(ast, n)
)


def _max_depth(stmts: list[ast.stmt]) -> int:
    """Deepest control-flow nesting; an ``elif`` chain does not count as extra nesting.

    Uses an explicit stack: every ``elif`` is one level deeper in the syntax tree, so recursion
    would fail on a long chain.
    """
    best = 0
    stack = [(stmts, 0)]
    while stack:
        block, depth = stack.pop()
        for stmt in block:
            if not isinstance(stmt, _BLOCKS):
                continue
            inner = depth + 1
            best = max(best, inner)
            for attr in ("body", "finalbody"):
                if isinstance(getattr(stmt, attr, None), list):
                    stack.append((getattr(stmt, attr), inner))
            orelse = getattr(stmt, "orelse", None)
            if isinstance(orelse, list):
                is_elif = isinstance(stmt, ast.If) and len(orelse) == 1 and isinstance(orelse[0], ast.If)
                stack.append((orelse, depth if is_elif else inner))
            for part in (*getattr(stmt, "handlers", []), *getattr(stmt, "cases", [])):
                stack.append((part.body, inner))
    return best


def _arg_count(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    a = fn.args
    names = [*a.posonlyargs, *a.args, *a.kwonlyargs]
    if a.vararg:
        names.append(a.vararg)
    if a.kwarg:
        names.append(a.kwarg)
    return len([n for n in names if n.arg not in ("self", "cls")])


class AstAnalyzer(Analyzer):
    name = "rg-ast"

    def __init__(self, max_function_lines: int = 100, max_args: int = 7, max_nesting: int = 4):
        self.max_function_lines = max_function_lines
        self.max_args = max_args
        self.max_nesting = max_nesting

    def probe(self) -> ToolInfo:
        return ToolInfo(name=self.name, available=True, version="1", detail="built in")

    def _finding(
        self, rel: str, node: ast.AST, rule: str, severity: Severity, message: str, measured: int, threshold: int
    ) -> Finding:
        return Finding(
            tool=self.name,
            rule_id=rule,
            file_path=rel,
            line=getattr(node, "lineno", 0),
            column=getattr(node, "col_offset", 0) + 1,
            severity=severity,
            severity_basis=_BASIS,
            message=message,
            native={"measured": measured, "threshold": threshold},
        )

    def _check_file(self, rel: str, source: bytes) -> list[Finding]:
        findings: list[Finding] = []
        for node in ast.walk(ast.parse(source, filename=rel)):
            if not isinstance(node, _FUNCS):
                continue
            length = (node.end_lineno or node.lineno) - node.lineno + 1
            if length > self.max_function_lines:
                findings.append(self._finding(
                    rel, node, "RG001", "info",
                    f"Function '{node.name}' is {length} lines long (threshold {self.max_function_lines}).",
                    length, self.max_function_lines,
                ))
            args = _arg_count(node)
            if args > self.max_args:
                findings.append(self._finding(
                    rel, node, "RG002", "info",
                    f"Function '{node.name}' takes {args} parameters (threshold {self.max_args}).",
                    args, self.max_args,
                ))
            depth = _max_depth(node.body)
            if depth > self.max_nesting:
                findings.append(self._finding(
                    rel, node, "RG003", "low",
                    f"Function '{node.name}' nests control flow {depth} levels deep (threshold {self.max_nesting}).",
                    depth, self.max_nesting,
                ))
        return findings

    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        started = time.monotonic()
        findings: list[Finding] = []
        analyzed: set[str] = set()
        for rel in ctx.python_files:
            path = ctx.root / rel
            try:
                if path.is_symlink() or path.stat().st_size > ctx.limits.max_ast_file_bytes:
                    continue
                findings.extend(self._check_file(rel, path.read_bytes()))
            except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
                continue  # one unreadable or hostile file must not affect the others; it is counted as missed
            analyzed.add(rel)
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
