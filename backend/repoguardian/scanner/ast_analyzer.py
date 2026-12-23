"""Limited structural checks using Python's ``ast`` module (parse only, never executed).

These are *maintainability heuristics* with fixed thresholds, not defects, and
are labelled as such in every finding's ``severity_basis``.
"""

from __future__ import annotations

import ast
import time

from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext
from repoguardian.scanner.models import AnalyzerResult, Finding, Severity, ToolInfo

_BASIS = "RepoGuardian heuristic threshold (maintainability signal, not a defect)"
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
_SCOPES = (*_FUNCS, ast.ClassDef, ast.Lambda)
_BLOCKS = tuple(
    getattr(ast, n)
    for n in ("If", "For", "AsyncFor", "While", "Try", "TryStar", "With", "AsyncWith", "Match")
    if hasattr(ast, n)
)


def _child_bodies(stmt: ast.stmt) -> list[list[ast.stmt]]:
    bodies: list[list[ast.stmt]] = []
    for attr in ("body", "orelse", "finalbody"):
        value = getattr(stmt, attr, None)
        if isinstance(value, list):
            bodies.append(value)
    bodies.extend(h.body for h in getattr(stmt, "handlers", []))
    bodies.extend(c.body for c in getattr(stmt, "cases", []))
    return bodies


def _max_depth(stmts: list[ast.stmt], depth: int = 0) -> int:
    """Deepest control-flow nesting; an ``elif`` chain does not count as extra nesting."""
    best = depth
    for stmt in stmts:
        if isinstance(stmt, _SCOPES) or not isinstance(stmt, _BLOCKS):
            continue
        inner = depth + 1
        best = max(best, inner)
        for attr in ("body", "finalbody"):
            if isinstance(getattr(stmt, attr, None), list):
                best = max(best, _max_depth(getattr(stmt, attr), inner))
        orelse = getattr(stmt, "orelse", None)
        if isinstance(orelse, list):
            is_elif = isinstance(stmt, ast.If) and len(orelse) == 1 and isinstance(orelse[0], ast.If)
            best = max(best, _max_depth(orelse, depth if is_elif else inner))
        for handler in getattr(stmt, "handlers", []):
            best = max(best, _max_depth(handler.body, inner))
        for case in getattr(stmt, "cases", []):
            best = max(best, _max_depth(case.body, inner))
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

    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        started = time.monotonic()
        findings: list[Finding] = []
        skipped = 0
        for rel in ctx.python_files:
            path = ctx.root / rel
            try:
                if path.is_symlink() or path.stat().st_size > ctx.limits.max_ast_file_bytes:
                    skipped += 1
                    continue
                tree = ast.parse(path.read_bytes(), filename=rel)
            except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
                skipped += 1  # unreadable or invalid files are Ruff's job to report
                continue
            for node in ast.walk(tree):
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
        detail = f"{skipped} file(s) skipped (unparseable, unreadable or too large)" if skipped else None
        return AnalyzerOutput(
            findings=findings,
            result=AnalyzerResult(
                tool=self.name, status="ok", version="1", detail=detail,
                finding_count=len(findings), duration_ms=int((time.monotonic() - started) * 1000),
            ),
        )
