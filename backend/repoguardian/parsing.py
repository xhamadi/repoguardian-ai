"""Parses Python source in a separate process (parse only, never executed).

``ast.parse`` can crash the whole interpreter, not only raise an exception: Python's documentation warns
about it for complex input, and with Python 3.14.6 on Windows it was also seen for a plain 2 MB file. Inside
the server that would stop the application, so the parser runs in a child process. If the child dies, the
file it was working on is retried and then reported as not parsed; all other files still get a result.

This file is also the child's program. It is started as a plain script, so the top level uses only the
standard library.
"""

from __future__ import annotations

import ast
import json
import sys
import tempfile
import time
import warnings
from pathlib import Path
from typing import Any

WORKER_FLAG = "--parse-worker"  # used by the packaged executable, which cannot start a script
ATTEMPTS = 3
_FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef)
_BLOCKS = tuple(
    getattr(ast, n)
    for n in ("If", "For", "AsyncFor", "While", "Try", "TryStar", "With", "AsyncWith", "Match")
    if hasattr(ast, n)
)


# -- child process ----------------------------------------------------------------


def max_depth(stmts: list[ast.stmt]) -> int:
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


def _measure(tree: ast.AST, limits: dict[str, int]) -> list[dict[str, Any]]:
    """Functions that exceed at least one limit."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, _FUNCS):
            sizes = {
                "lines": (node.end_lineno or node.lineno) - node.lineno + 1,
                "args": _arg_count(node),
                "depth": max_depth(node.body),
            }
            if any(sizes[key] > limit for key, limit in limits.items()):
                found.append({"name": node.name[:200], "line": node.lineno, "column": node.col_offset + 1, **sizes})
    return found


def _parse_one(path: Path, request: dict[str, Any]) -> dict[str, Any]:
    try:
        if path.is_symlink() or path.stat().st_size > request["max_bytes"]:
            return {"ok": False}
        source = path.read_bytes()
        tree = ast.parse(source.decode("utf-8") if request["as_text"] else source)
        return {"ok": True, "functions": _measure(tree, request["limits"]) if request["limits"] else []}
    except SyntaxError as exc:
        return {"ok": False, "line": exc.lineno}
    except (OSError, ValueError, RecursionError, MemoryError):
        return {"ok": False}


def worker_main(request_file: str) -> int:
    """Print one JSON line per file, at once, so that the parent knows how far a crashed worker got."""
    warnings.simplefilter("ignore")
    request = json.loads(Path(request_file).read_bytes())
    for path in request["paths"]:
        print(json.dumps(_parse_one(Path(path), request)), flush=True)
    return 0


# -- parent process ---------------------------------------------------------------


def parse_files(
    paths: list[Path],
    *,
    timeout_s: float,
    max_file_bytes: int,
    max_output_bytes: int = 20_000_000,
    limits: dict[str, int] | None = None,
    as_text: bool = False,
) -> list[dict[str, Any]]:
    """One result per path: ``{"ok": bool, "line": int | None, "functions": [...]}``. Never raises for bad input."""
    from repoguardian.scanner.runner import ToolUnavailable, run_tool

    if getattr(sys, "frozen", False):
        command = [sys.executable, WORKER_FLAG]
    else:
        command = [sys.executable, "-I", "-S", str(Path(__file__).resolve())]
    results: list[dict[str, Any]] = []
    deadline = time.monotonic() + timeout_s
    failures = 0  # for the file that is next in line
    with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryDirectory() as request_dir:
        request = Path(request_dir) / "request.json"
        while len(results) < len(paths) and (remaining := deadline - time.monotonic()) > 0:
            todo = [str(p) for p in paths[len(results) :]]
            request.write_text(
                json.dumps({"paths": todo, "max_bytes": max_file_bytes, "limits": limits, "as_text": as_text}),
                encoding="utf-8",
            )
            try:
                res = run_tool([*command, str(request)], cwd=Path(cwd), timeout_s=remaining, max_output_bytes=max_output_bytes)
            except ToolUnavailable:
                break
            # A line without its line end was cut off when the worker died.
            done = [json.loads(line) for line in res.stdout.split(b"\n")[:-1]]
            results += done[: len(todo)]
            failures = 1 if done else failures + 1
            if len(results) < len(paths) and failures >= ATTEMPTS:
                results.append({"ok": False, "crashed": True})
                failures = 0
    return results + [{"ok": False, "crashed": True}] * (len(paths) - len(results))


def check_syntax(sources: list[str], *, max_file_bytes: int, timeout_s: float = 60) -> list[dict[str, Any]]:
    """Check whether each text is valid Python."""
    if not sources:
        return []
    with tempfile.TemporaryDirectory() as folder:
        paths = [Path(folder) / f"{i}.txt" for i in range(len(sources))]
        for path, source in zip(paths, sources, strict=True):
            path.write_bytes(source.encode("utf-8", "surrogatepass"))
        return parse_files(paths, timeout_s=timeout_s, max_file_bytes=max_file_bytes, as_text=True)


if __name__ == "__main__":
    raise SystemExit(worker_main(sys.argv[1]))
