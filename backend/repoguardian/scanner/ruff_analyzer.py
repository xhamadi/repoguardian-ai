"""Ruff integration.

Ruff is run with ``--isolated`` so no ``ruff.toml`` / ``pyproject.toml`` inside
the imported repository can change which rules run or which files are skipped.
``--ignore-noqa`` (default) stops ``# noqa`` comments in the repository from
silently hiding findings.

Ruff is given an explicit list of files instead of the repository folder. When it
walks a folder it skips names such as ``dist`` or ``.eggs`` and anything matched
by ``.gitignore``, which would let a repository hide code. Afterwards Ruff is
asked which files it covers, and any difference is reported.

A deeply nested file can overflow Ruff's stack and kill the whole process, and a file
with a huge number of findings can exceed the output limit. The file list is then halved
until only the files that cause it are left out.
"""

from __future__ import annotations

import json
import re
import tempfile
import time
from pathlib import Path

from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext, coverage
from repoguardian.scanner.isolate import Isolated, isolate_problem_files
from repoguardian.scanner.models import AnalyzerResult, Finding, ToolInfo
from repoguardian.scanner.normalize import clip, relative_posix, severity_for_ruff
from repoguardian.scanner.runner import PROBE_TIMEOUT_S, RunResult, ToolUnavailable, find_tool, run_tool

_RUFF_EXIT_CODES = (0, 1, 2)  # documented; anything else means the process was killed or crashed
_VERSION_RE = re.compile(r"(\d+\.\d+\.\d+\S*)")


def parse_ruff_output(stdout: bytes, root: Path) -> tuple[list[Finding], int]:
    """Parse ``ruff --output-format json``. Returns (findings, count_outside_root)."""
    data = json.loads(stdout.decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("unexpected ruff output shape")
    findings: list[Finding] = []
    outside = 0
    for item in data:
        rel = relative_posix(item.get("filename"), root)
        if rel is None:
            outside += 1
            continue
        code = item.get("code")
        severity, basis = severity_for_ruff(code)
        location = item.get("location") or {}
        fix = item.get("fix") or {}
        findings.append(
            Finding(
                tool="ruff",
                rule_id=code or "syntax-error",
                file_path=rel,
                line=int(location.get("row") or 0),
                column=location.get("column"),
                severity=severity,
                severity_basis=basis,
                message=clip(str(item.get("message", ""))),
                remediation_ref=item.get("url"),
                native={
                    "code": code,
                    "name": item.get("name"),
                    "severity": item.get("severity"),
                    "end_location": item.get("end_location"),
                    "fix_available": bool(fix),
                    "fix_applicability": fix.get("applicability"),
                },
            )
        )
    return findings, outside


class RuffAnalyzer(Analyzer):
    name = "ruff"
    # E9 = syntax/IO errors, F = pyflakes, B = bugbear. Security rules are left
    # to Bandit to avoid duplicate findings.
    DEFAULT_SELECT = ("E9", "F", "B")

    def __init__(self, executable: str | None = None, select: tuple[str, ...] = DEFAULT_SELECT):
        self._requested = executable
        self._select = tuple(select)
        self._info: ToolInfo | None = None

    def probe(self) -> ToolInfo:
        if self._info is not None:
            return self._info
        exe = self._requested or find_tool("ruff")
        if not exe:
            info = ToolInfo(name=self.name, available=False, detail="ruff is not installed (pip install ruff)")
        else:
            exe = str(Path(exe).resolve())
            try:
                with tempfile.TemporaryDirectory() as cwd:
                    res = run_tool([exe, "--version"], cwd=Path(cwd), timeout_s=PROBE_TIMEOUT_S, max_output_bytes=4096)
                if res.timed_out:  # a busy computer, not a missing tool: do not remember this answer
                    return ToolInfo(
                        name=self.name, available=False,
                        detail=f"ruff did not answer within {PROBE_TIMEOUT_S} s; the computer may be busy, try again",
                    )
                match = _VERSION_RE.search(res.stdout.decode("utf-8", "replace"))
                if res.returncode == 0 and match:
                    info = ToolInfo(name=self.name, available=True, version=match.group(1), executable=exe)
                else:
                    info = ToolInfo(name=self.name, available=False, detail="ruff did not report a version")
            except ToolUnavailable as exc:
                info = ToolInfo(name=self.name, available=False, detail=str(exc))
        self._info = info
        return info

    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        info = self.probe()
        if not info.available:
            return AnalyzerOutput.without_findings(self.name, "unavailable", info.detail)
        if not ctx.python_files:  # without any path Ruff would scan its working directory
            return AnalyzerOutput(
                findings=[],
                result=AnalyzerResult(tool=self.name, status="ok", version=info.version, files_analyzed=0),
            )
        argv = [
            info.executable,
            "check",
            "--isolated",
            "--no-respect-gitignore",
            "--no-cache",
            "--output-format",
            "json",
            "--exit-zero",
            "--select",
            ",".join(self._select),
        ]
        if ctx.limits.ignore_inline_suppressions:
            argv.append("--ignore-noqa")

        with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryDirectory() as args_dir:
            # One path per line in an argument file: thousands of paths do not fit on a Windows command line.
            args_file = Path(args_dir) / "files.txt"

            def check(files: list[str], timeout_s: float) -> RunResult:
                args_file.write_bytes("\n".join(str(ctx.root / rel) for rel in files).encode("utf-8"))
                return run_tool(
                    [*argv, f"@{args_file}"],
                    cwd=Path(cwd),
                    timeout_s=timeout_s,
                    max_output_bytes=ctx.limits.max_tool_output_bytes,
                )

            started = time.monotonic()
            res = check(ctx.python_files, ctx.limits.tool_timeout_s)
            results, isolated = [res], Isolated()
            if not res.timed_out and (res.truncated or res.returncode not in _RUFF_EXIT_CODES):
                deadline = started + ctx.limits.tool_timeout_s
                isolated = isolate_problem_files(
                    check, ctx.python_files, deadline=deadline,
                    max_output_bytes=ctx.limits.max_tool_output_bytes, exit_codes=_RUFF_EXIT_CODES,
                )
                results = isolated.results or [res]  # nothing could be checked: report the original problem
            duration_ms = int((time.monotonic() - started) * 1000)
            args_file.write_bytes("\n".join(str(ctx.root / rel) for rel in ctx.python_files).encode("utf-8"))
            listing = run_tool(
                [info.executable, "check", "--isolated", "--no-respect-gitignore", "--show-files", f"@{args_file}"],
                cwd=Path(cwd),
                timeout_s=ctx.limits.tool_timeout_s,
                max_output_bytes=ctx.limits.max_tool_output_bytes,
            )
        res = next((r for r in results if r.timed_out or r.truncated or r.returncode != 0), results[0])
        if res.timed_out:
            return AnalyzerOutput.without_findings(
                self.name, "timeout", f"ruff exceeded {ctx.limits.tool_timeout_s:.0f}s",
                version=info.version, duration_ms=duration_ms,
            )
        if res.truncated:
            return AnalyzerOutput.without_findings(
                self.name, "failed", "ruff output exceeded the size limit",
                version=info.version, duration_ms=duration_ms,
            )
        if res.returncode != 0:
            tail = res.stderr.decode("utf-8", "replace")[-300:].strip()
            return AnalyzerOutput.without_findings(
                self.name, "failed", f"ruff exited with code {res.returncode}: {tail}",
                version=info.version, duration_ms=duration_ms,
            )
        try:
            parsed = [parse_ruff_output(r.stdout, ctx.root) for r in results]
        except (ValueError, TypeError, AttributeError):
            return AnalyzerOutput.without_findings(
                self.name, "failed", "could not parse ruff output",
                version=info.version, duration_ms=duration_ms,
            )
        findings = [f for part, _ in parsed for f in part]
        outside = sum(count for _, count in parsed)
        covered = {relative_posix(line, ctx.root) for line in listing.stdout.decode("utf-8", "replace").split("\n")}
        # E902: Ruff could not read the file at all (for example, it is not UTF-8).
        covered -= {f.file_path for f in findings if f.rule_id == "E902"}
        covered -= isolated.crashing | isolated.flooding
        notes = []
        if outside:
            notes.append(f"{outside} result(s) outside the repository were ignored")
        notes += isolated.notes(self.name)
        return AnalyzerOutput(
            findings=findings,
            result=AnalyzerResult(
                tool=self.name, status="ok", version=info.version, detail="; ".join(notes) or None,
                finding_count=len(findings), duration_ms=duration_ms,
                **coverage(ctx.python_files, covered),
            ),
        )
