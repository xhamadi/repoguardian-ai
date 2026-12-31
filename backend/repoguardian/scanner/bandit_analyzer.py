"""Bandit integration.

Bandit runs with an empty temporary directory as cwd and with configuration files
written by RepoGuardian, so nothing in the repository can configure it:
  * ``--ini`` names our own file; otherwise Bandit searches the target for ``.bandit``.
  * ``-x`` replaces Bandit's default exclude list, which skips ``.eggs``, ``CVS`` and others.
  * ``include`` covers ``.pyi`` and upper-case suffixes, which Bandit skips by default.
``--ignore-nosec`` (default) stops ``# nosec`` comments from hiding findings.

A file with a huge number of findings can exceed the output limit. The files are then
checked in halves until only the files that cause it are left out.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext, coverage
from repoguardian.scanner.isolate import Isolated, isolate_problem_files
from repoguardian.scanner.models import AnalyzerResult, Finding, ToolInfo
from repoguardian.scanner.normalize import clip, relative_posix, severity_for_bandit
from repoguardian.scanner.runner import PROBE_TIMEOUT_S, RunResult, ToolUnavailable, find_tool, run_tool

_VERSION_RE = re.compile(r"bandit\s+(\d+\.\d+\S*)", re.IGNORECASE)
_AUTO = object()
_INI = b"[bandit]\n"
_CONFIG = b'include: ["*.[pP][yY]", "*.[pP][yY][iI]"]\n'
# Must not be empty (Bandit would fall back to its defaults). '<' cannot occur in an imported path.
_EXCLUDE_NOTHING = "<exclude-nothing>"
_MAX_COMMAND_CHARS = 25_000  # Windows allows 32,767; Bandit cannot read its targets from a file


def parse_bandit_output(stdout: bytes, root: Path) -> tuple[list[Finding], int, int]:
    """Returns (findings, count_outside_root, files_bandit_could_not_parse)."""
    data = json.loads(stdout.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("unexpected bandit output shape")
    findings: list[Finding] = []
    outside = 0
    for item in data["results"]:
        rel = relative_posix(item.get("filename"), root)
        if rel is None:
            outside += 1
            continue
        severity, basis = severity_for_bandit(item.get("issue_severity"))
        confidence = item.get("issue_confidence")
        col_offset = item.get("col_offset")
        findings.append(
            Finding(
                tool="bandit",
                rule_id=str(item.get("test_id", "unknown")),
                file_path=rel,
                line=int(item.get("line_number") or 0),
                # Bandit reports a 0-based offset; the normalised column is 1-based.
                column=(col_offset + 1) if isinstance(col_offset, int) else None,
                severity=severity,
                severity_basis=basis,
                confidence=str(confidence).lower() if confidence else None,
                message=clip(str(item.get("issue_text", ""))),
                remediation_ref=item.get("more_info"),
                native={
                    "test_name": item.get("test_name"),
                    "issue_cwe": item.get("issue_cwe"),
                    "line_range": item.get("line_range"),
                    "col_offset": col_offset,
                    "issue_severity": item.get("issue_severity"),
                    "issue_confidence": confidence,
                },
            )
        )
    parse_errors = len(data.get("errors") or [])
    return findings, outside, parse_errors


def files_covered(stdout: bytes, root: Path) -> set[str]:
    """Files Bandit read and parsed, taken from its per-file metrics and its error list."""
    data = json.loads(stdout.decode("utf-8"))
    read = {relative_posix(name, root) for name in data.get("metrics") or {} if name != "_totals"}
    failed = {relative_posix(e.get("filename"), root) for e in data.get("errors") or []}
    return {name for name in read - failed if name}


class BanditAnalyzer(Analyzer):
    name = "bandit"

    def __init__(self, command: Sequence[str] | None | object = _AUTO):
        """``command=None`` forces "unavailable"; default auto-detects an installed Bandit."""
        self._command = self._resolve(command)
        self._info: ToolInfo | None = None

    @staticmethod
    def _resolve(command: Sequence[str] | None | object) -> list[str] | None:
        if command is None:
            return None
        if command is not _AUTO:
            return list(command)  # type: ignore[arg-type]
        exe = find_tool("bandit")
        if exe:
            return [str(Path(exe).resolve())]
        if importlib.util.find_spec("bandit") is not None:
            return [sys.executable, "-m", "bandit"]
        return None

    def probe(self) -> ToolInfo:
        if self._info is not None:
            return self._info
        if not self._command:
            info = ToolInfo(
                name=self.name, available=False, detail="bandit is not installed (pip install bandit)"
            )
        else:
            try:
                with tempfile.TemporaryDirectory() as cwd:
                    res = run_tool(
                        [*self._command, "--version"], cwd=Path(cwd), timeout_s=PROBE_TIMEOUT_S, max_output_bytes=8192
                    )
                if res.timed_out:  # a busy computer, not a missing tool: do not remember this answer
                    return ToolInfo(
                        name=self.name, available=False,
                        detail=f"bandit did not answer within {PROBE_TIMEOUT_S} s; the computer may be busy, try again",
                    )
                match = _VERSION_RE.search(res.stdout.decode("utf-8", "replace"))
                if res.returncode == 0 and match:
                    info = ToolInfo(
                        name=self.name, available=True, version=match.group(1),
                        executable=" ".join(self._command),
                    )
                else:
                    info = ToolInfo(name=self.name, available=False, detail="bandit did not report a version")
            except ToolUnavailable as exc:
                info = ToolInfo(name=self.name, available=False, detail=str(exc))
        self._info = info
        return info

    def run(self, ctx: ScanContext) -> AnalyzerOutput:
        info = self.probe()
        if not info.available or not self._command:
            return AnalyzerOutput.without_findings(self.name, "unavailable", info.detail)
        argv = [*self._command, "-f", "json", "-q", "--exit-zero"]
        if ctx.limits.ignore_inline_suppressions:
            argv.append("--ignore-nosec")

        with tempfile.TemporaryDirectory() as cwd, tempfile.TemporaryDirectory() as config_dir:
            ini, config = Path(config_dir) / "empty.ini", Path(config_dir) / "config.yaml"
            ini.write_bytes(_INI)
            config.write_bytes(_CONFIG)
            argv += ["-x", _EXCLUDE_NOTHING, "--ini", str(ini), "-c", str(config), "-r"]

            def paths(files: list[str]) -> list[str]:
                return [str(ctx.root / rel) for rel in files]

            def check(targets: list[str], timeout_s: float) -> RunResult:
                return run_tool(
                    [*argv, *targets],
                    cwd=Path(cwd),
                    timeout_s=timeout_s,
                    max_output_bytes=ctx.limits.max_tool_output_bytes,
                )

            started = time.monotonic()
            res = check([str(ctx.root)], ctx.limits.tool_timeout_s)
            results, isolated = [res], Isolated()
            if res.truncated and not res.timed_out and ctx.python_files:
                isolated = isolate_problem_files(
                    lambda files, timeout_s: check(paths(files), timeout_s),
                    ctx.python_files,
                    deadline=started + ctx.limits.tool_timeout_s,
                    max_output_bytes=ctx.limits.max_tool_output_bytes,
                    exit_codes=(0,),
                    fits=lambda files: sum(len(path) + 3 for path in paths(files)) <= _MAX_COMMAND_CHARS,
                )
                results = isolated.results or [res]  # nothing could be checked: report the original problem
            duration_ms = int((time.monotonic() - started) * 1000)
        res = results[0]
        if res.timed_out:
            return AnalyzerOutput.without_findings(
                self.name, "timeout", f"bandit exceeded {ctx.limits.tool_timeout_s:.0f}s",
                version=info.version, duration_ms=duration_ms,
            )
        if res.truncated:
            return AnalyzerOutput.without_findings(
                self.name, "failed", "bandit output exceeded the size limit",
                version=info.version, duration_ms=duration_ms,
            )
        try:
            parsed = [parse_bandit_output(r.stdout, ctx.root) for r in results]
            covered = set().union(*(files_covered(r.stdout, ctx.root) for r in results))
        except (ValueError, TypeError, AttributeError):
            tail = res.stderr.decode("utf-8", "replace")[-300:].strip()
            return AnalyzerOutput.without_findings(
                self.name, "failed", f"could not parse bandit output (exit {res.returncode}): {tail}",
                version=info.version, duration_ms=duration_ms,
            )
        findings = [f for part, _, _ in parsed for f in part]
        outside, parse_errors = sum(p[1] for p in parsed), sum(p[2] for p in parsed)
        covered -= isolated.crashing | isolated.flooding
        notes = isolated.notes(self.name)
        if outside:
            notes.append(f"{outside} result(s) outside the repository were ignored")
        if parse_errors:
            notes.append(f"bandit could not parse {parse_errors} file(s)")
        return AnalyzerOutput(
            findings=findings,
            result=AnalyzerResult(
                tool=self.name, status="ok", version=info.version,
                detail="; ".join(notes) or None,
                finding_count=len(findings), duration_ms=duration_ms,
                **coverage(ctx.python_files, covered),
            ),
        )
