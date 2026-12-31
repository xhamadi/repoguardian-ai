"""Technical reports built ONLY from stored scan data.

Two outputs from one assembled dict: JSON (the dict itself) and Markdown.
Everything in a report is either a stored fact or a clearly labelled
rule-based statement; nothing here calls a model. In particular the
"review summary" (the planned Review Summary agent) is deterministic so it
cannot invent evidence.

Finding messages, file paths and snippets originate in untrusted repositories,
so the Markdown renderer escapes them and fences code with a fence longer than
any backtick run it contains.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from repoguardian.ai.schemas import DISCLAIMER

REPORT_FORMAT_VERSION = 1
MAX_MARKDOWN_FINDINGS = 1000
SEVERITIES = ("high", "medium", "low", "info")

STATIC_LIMITATIONS = [
    "Findings are automated tool output. They have not been manually confirmed and may include false positives.",
    "Static analysis does not find every vulnerability, and an empty result does not prove the code is safe.",
    "Only Python source is analysed in this build.",
    "Severity levels are normalised by RepoGuardian and are not equivalent across tools; see each finding's severity basis.",
]


def _missed_note(analyzer: dict) -> str:
    examples = analyzer.get("missed_examples") or []
    more = ", ..." if analyzer["files_missed"] > len(examples) else ""
    return f"{analyzer['tool']} could not analyse {analyzer['files_missed']} Python file(s): {', '.join(examples)}{more}."


def _limitations(scan: dict, proposals: list, explanations: list) -> list[str]:
    notes = list(STATIC_LIMITATIONS)
    for analyzer in scan.get("analyzers", []):
        if analyzer.get("status") != "ok":
            detail = f": {analyzer['detail']}" if analyzer.get("detail") else ""
            notes.append(f"{analyzer['tool']} did not run ({analyzer['status']}){detail}. Its findings are absent.")
        elif analyzer.get("files_missed"):
            notes.append(_missed_note(analyzer))
    if scan.get("truncated"):
        limit = scan["config"].get("max_findings")
        notes.append(f"Findings were capped at {limit}. The analyzer table names the files that have more.")
    if proposals:
        notes.append(
            "Patch proposals have not been executed or tested. 'Approved' means a person accepted the diff, "
            "not that the change is verified."
        )
    if explanations:
        notes.append("AI explanations are model output. They may be wrong and have not been verified.")
    return notes


def _review_summary(findings: list[dict], proposals: list[dict], scan: dict) -> dict[str, Any]:
    """The 'Review Summary' step. Deterministic on purpose: it only restates stored facts."""
    unresolved = [f for f in findings if f["review_status"] in ("open", "confirmed")]
    concerns = []
    for severity in ("high", "medium"):
        count = sum(1 for f in unresolved if f["severity"] == severity)
        if count:
            concerns.append(f"{count} unresolved {severity}-severity finding(s).")
    concerns += [
        f"{a['tool']} did not run ({a['status']}); its findings are missing."
        for a in scan.get("analyzers", [])
        if a.get("status") != "ok"
    ]
    concerns += [_missed_note(a) for a in scan.get("analyzers", []) if a.get("status") == "ok" and a.get("files_missed")]
    approved = [p for p in proposals if p["status"] == "approved"]
    unverified = [
        f"Approved proposal {p['id'][:8]} for {p['file_path']} has not been executed or tested." for p in approved
    ]
    return {
        "outstanding_concerns": concerns,
        "verified_results": [],  # nothing in this build can verify a result, so this is always empty
        "unverified_recommendations": unverified,
        "approved_proposals": len(approved),
        "note": "No automated verification (tests or sandboxed execution) was performed.",
    }


def _recommendations(findings: list[dict], scan: dict) -> list[str]:
    recs = []
    high = sum(1 for f in findings if f["severity"] == "high")
    if any(f["rule_id"] == "invalid-syntax" for f in findings):
        recs.append("Fix syntax errors first: analysers cannot inspect files that do not parse.")
    if high:
        recs.append(f"Review the {high} high-severity finding(s) before anything else.")
    if any(a.get("status") != "ok" for a in scan.get("analyzers", [])):
        recs.append("Install or repair the analysers that did not run, then scan again.")
    recs.append("Re-scan after making changes to confirm findings are resolved.")
    return recs


def assemble_report(
    *,
    repo: dict[str, Any],
    scan: dict[str, Any],
    findings: list[dict[str, Any]],
    proposals: list[dict[str, Any]],
    explanations: list[dict[str, Any]],
    app_version: str,
    generated_at: str,
) -> dict[str, Any]:
    explained = {e["finding_id"] for e in explanations}
    return {
        "report_format_version": REPORT_FORMAT_VERSION,
        "generated_at": generated_at,
        "app_version": app_version,
        "repository": {
            k: repo.get(k)
            for k in (
                "id", "name", "source", "source_ref", "imported_at", "file_count", "total_bytes",
                "primary_language", "skipped",
            )
        },
        "scan": {
            "id": scan["id"],
            "started_at": scan["started_at"],
            "finished_at": scan["finished_at"],
            "status": scan["status"],
            "duration_ms": scan["duration_ms"],
            "files_analyzed": scan["files_analyzed"],
            "finding_count": scan["finding_count"],
            "truncated": scan["truncated"],
            "configuration": scan["config"],
            "analyzers": scan["analyzers"],  # names, versions and statuses
        },
        "summary": {
            "by_severity": {s: sum(1 for f in findings if f["severity"] == s) for s in SEVERITIES},
            "by_tool": dict(Counter(f["tool"] for f in findings)),
            "by_review_status": dict(Counter(f["review_status"] for f in findings)),
            "top_files": Counter(f["file_path"] for f in findings).most_common(10),
            "top_rules": Counter(f"{f['tool']}:{f['rule_id']}" for f in findings).most_common(10),
        },
        "review_summary": _review_summary(findings, proposals, scan),
        "findings": [
            {
                **{
                    k: f[k]
                    for k in (
                        "id", "tool", "rule_id", "severity", "severity_basis", "confidence", "file_path", "line",
                        "column", "message", "snippet", "snippet_start_line", "remediation_ref", "review_status", "native",
                    )
                },
                "has_ai_explanation": f["id"] in explained,
            }
            for f in findings
        ],
        "ai_explanations": [
            {"finding_id": e["finding_id"], "model": e["model"], "created_at": e["created_at"],
             "response": e["response"], "disclaimer": DISCLAIMER}
            for e in explanations
        ],
        "patch_proposals": [
            {
                "id": p["id"], "finding_id": p["finding_id"], "file_path": p["file_path"], "status": p["status"],
                "source": p["source"], "model": p["model"], "verification_status": p["verification_status"],
                "validation": p["validation"], "details": p["details"], "diff": p["diff_text"],
                "created_at": p["created_at"], "decided_at": p["decided_at"],
            }
            for p in proposals
        ],
        "verification": {
            "executed": False,
            "results": [],
            "note": "No tests or sandboxed execution were run in this build, so no change or finding is verified.",
        },
        "known_limitations": _limitations(scan, proposals, explanations),
        "recommendations": {
            "basis": "Generic, rule-based guidance; not AI-generated.",
            "items": _recommendations(findings, scan),
        },
    }


# -- Markdown -----------------------------------------------------------------

_ESCAPE = str.maketrans({c: "\\" + c for c in "\\`*_[]<>|#"})


def _inline(value: Any) -> str:
    """Escape untrusted text for use inside a Markdown line or table cell."""
    return str(value).translate(_ESCAPE).replace("\r", " ").replace("\n", " ")


def _fenced(text: str, lang: str = "") -> str:
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{lang}\n{text}\n{fence}"


def render_markdown(report: dict[str, Any]) -> str:
    r, s = report["repository"], report["scan"]
    out: list[str] = [
        "# RepoGuardian AI report",
        "",
        f"- Generated: {report['generated_at']} by RepoGuardian AI {report['app_version']}",
        "",
        f"## Repository: {_inline(r['name'])}",
        "",
        f"- Source: {r['source']} · Imported: {r['imported_at']}",
        f"- Files: {r['file_count']} ({r['total_bytes']} bytes)"
        f" · Primary language: {_inline(r['primary_language'] or 'n/a')}",
    ]
    if r.get("skipped"):
        out.append("- Skipped at import: " + ", ".join(f"{k} ×{v}" for k, v in r["skipped"].items()))
    out += [
        "",
        "## Scan",
        "",
        f"- ID: `{s['id']}` · Status: **{s['status']}**",
        f"- Started: {s['started_at']} · Finished: {s['finished_at']} · Duration: {s['duration_ms']} ms",
        f"- Python files found: {s['files_analyzed']} · Findings: {s['finding_count']}"
        + (" (capped)" if s["truncated"] else ""),
        f"- Configuration: `{_inline(s['configuration'])}`",
        "",
        "| Analyser | Status | Version | Files analysed | Findings | Note |",
        "|---|---|---|---|---|---|",
    ]
    for a in s["analyzers"]:
        files = "-" if a.get("files_analyzed") is None else f"{a['files_analyzed']} of {s['files_analyzed']}"
        out.append(
            f"| {_inline(a['tool'])} | {a['status']} | {_inline(a.get('version') or '-')} | {files} | {a['finding_count']} "
            f"| {_inline(a.get('detail') or '')} |"
        )

    summary = report["summary"]
    out += ["", "## Summary", "", "| Severity | Count |", "|---|---|"]
    out += [f"| {sev} | {summary['by_severity'][sev]} |" for sev in SEVERITIES]
    if summary["top_files"]:
        out += ["", "Most affected files:", ""]
        out += [f"- {_inline(path)} — {count}" for path, count in summary["top_files"]]

    rs = report["review_summary"]
    out += ["", "## Review summary", "", "_Generated from stored data by fixed rules, not by an AI model._", ""]
    out += [f"- Outstanding: {_inline(c)}" for c in rs["outstanding_concerns"]] or ["- No outstanding concerns recorded."]
    out += [f"- Unverified: {_inline(u)}" for u in rs["unverified_recommendations"]]
    out += [f"- Verified results: none. {rs['note']}"]

    findings = report["findings"]
    out += ["", f"## Findings ({len(findings)})", ""]
    for n, f in enumerate(findings[:MAX_MARKDOWN_FINDINGS], 1):
        location = f"{f['file_path']}:{f['line']}"
        out += [
            f"### {n}. [{f['severity']}] {_inline(f['rule_id'])} — {_inline(location)}",
            "",
            f"- Tool: {_inline(f['tool'])} · Review status: {f['review_status']}"
            + (f" · Confidence: {_inline(f['confidence'])}" if f.get("confidence") else ""),
            f"- Severity basis: {_inline(f['severity_basis'])}",
            f"- {_inline(f['message'])}",
        ]
        if f.get("remediation_ref"):
            out.append(f"- Reference: {_inline(f['remediation_ref'])}")
        if f.get("snippet"):
            out += ["", _fenced(f["snippet"], "python")]
        out.append("")
    if len(findings) > MAX_MARKDOWN_FINDINGS:
        out += [f"_{len(findings) - MAX_MARKDOWN_FINDINGS} more finding(s) are in the JSON report._", ""]

    if report["ai_explanations"]:
        out += ["## AI explanations", "", f"_{DISCLAIMER}_", ""]
        for e in report["ai_explanations"]:
            resp = e["response"]
            out += [
                f"### Finding `{e['finding_id'][:8]}` (model {_inline(e['model'])})",
                "",
                f"- Explanation: {_inline(resp.get('explanation', ''))}",
                f"- Potential impact: {_inline(resp.get('potential_impact', ''))}",
                f"- Suggested remediation: {_inline(resp.get('suggested_remediation', ''))}",
                f"- Model's stated limits: {_inline(resp.get('confidence_limitations', ''))}",
                "",
            ]

    if report["patch_proposals"]:
        out += ["## Patch proposals", ""]
        for p in report["patch_proposals"]:
            out += [
                f"### {_inline(p['file_path'])} — {p['status']} ({p['source']})",
                "",
                f"- Verification: **{p['verification_status']}**. Validation checks are structural only.",
                "",
                _fenced(p["diff"], "diff"),
                "",
            ]

    out += ["## Verification", "", report["verification"]["note"], "", "## Known limitations", ""]
    out += [f"- {_inline(n)}" for n in report["known_limitations"]]
    out += ["", "## Recommendations", "", f"_{report['recommendations']['basis']}_", ""]
    out += [f"- {_inline(i)}" for i in report["recommendations"]["items"]]
    return "\n".join(out) + "\n"
