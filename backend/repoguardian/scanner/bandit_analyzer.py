"""Bandit integration.

NOTE: this build was developed in an environment where Bandit was not
installed. `parse_bandit_output` is unit-tested against a hand-written fixture
in Bandit's documented JSON shape, and the command line below follows Bandit's
documented options, but neither has been exercised against a real Bandit run.
See docs/PHASE_STATUS.md.

Bandit is executed with an empty temporary directory as cwd and no config flag,
so repository-provided Bandit configuration is not loaded. ``--ignore-nosec``
(default) stops ``# nosec`` comments from hiding findings.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path

from repoguardian.scanner.base import Analyzer, AnalyzerOutput, ScanContext
from repoguardian.scanner.models import AnalyzerResult, Finding, ToolInfo
from repoguardian.scanner.normalize import clip, relative_posix, severity_for_bandit
from repoguardian.scanner.runner import ToolUnavailable, run_tool

_VERSION_RE = re.compile(r"bandit\s+(\d+\.\d+\S*)", re.IGNORECASE)
_AUTO = object()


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
        exe = shutil.which("bandit")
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
                        [*self._command, "--version"], cwd=Path(cwd), timeout_s=20, max_output_bytes=8192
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
        argv = [*self._command, "-r", str(ctx.root), "-f", "json", "-q", "--exit-zero"]
        if ctx.limits.ignore_inline_suppressions:
            argv.append("--ignore-nosec")

        with tempfile.TemporaryDirectory() as cwd:
            res = run_tool(
                argv,
                cwd=Path(cwd),
                timeout_s=ctx.limits.tool_timeout_s,
                max_output_bytes=ctx.limits.max_tool_output_bytes,
            )
        if res.timed_out:
            return AnalyzerOutput.without_findings(
                self.name, "timeout", f"bandit exceeded {ctx.limits.tool_timeout_s:.0f}s",
                version=info.version, duration_ms=res.duration_ms,
            )
        if res.truncated:
            return AnalyzerOutput.without_findings(
                self.name, "failed", "bandit output exceeded the size limit",
                version=info.version, duration_ms=res.duration_ms,
            )
        try:
            findings, outside, parse_errors = parse_bandit_output(res.stdout, ctx.root)
        except (ValueError, TypeError, AttributeError):
            tail = res.stderr.decode("utf-8", "replace")[-300:].strip()
            return AnalyzerOutput.without_findings(
                self.name, "failed", f"could not parse bandit output (exit {res.returncode}): {tail}",
                version=info.version, duration_ms=res.duration_ms,
            )
        notes = []
        if outside:
            notes.append(f"{outside} result(s) outside the repository were ignored")
        if parse_errors:
            notes.append(f"bandit could not parse {parse_errors} file(s)")
        return AnalyzerOutput(
            findings=findings,
            result=AnalyzerResult(
                tool=self.name, status="ok", version=info.version,
                detail="; ".join(notes) or None,
                finding_count=len(findings), duration_ms=res.duration_ms,
            ),
        )
