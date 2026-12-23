import { h, icon, pill, label, fmtDate, fmtInt, fmtDuration, clear, errorBanner, toast, copyText } from "../dom.js";
import { api, apiUrl, isAbort } from "../api.js";
import { barList, SEVERITY_TONE } from "../charts.js";
import { pageHead, requireRepo, noScanState, loading, coverageText, missedFilesBanner } from "./common.js";

export async function mount(root, { signal }) {
  const repo = requireRepo(root, "Reports", "Export a scan as JSON or Markdown.");
  if (!repo) return;
  if (!repo.latest_scan_id) return noScanState(root, "Reports", "Export a scan as JSON or Markdown.", repo);
  const { items: scans } = await api.get("/scans", { signal, query: { repository_id: repo.id } });
  let scanId = repo.latest_scan_id;
  const body = h("div");
  const toolbar = h("div", { class: "row" });
  const sel = h("select", { "aria-label": "Scan", onChange: (e) => { scanId = e.target.value; load(); } }, ...scans.map((s) => h("option", { value: s.id, selected: s.id === scanId }, `${fmtDate(s.started_at)} · ${s.finding_count} findings`)));

  async function load() {
    clear(body).append(loading());
    clear(toolbar).append(
      h("a", { class: "btn primary", href: apiUrl(`/reports/${scanId}`, { format: "json", download: 1 }), download: "" }, icon("download", 16), "Download JSON"),
      h("a", { class: "btn", href: apiUrl(`/reports/${scanId}`, { format: "markdown", download: 1 }), download: "" }, icon("download", 16), "Download Markdown"),
      h("button", { class: "btn", type: "button", disabled: true, title: "PDF export is not implemented in this build. Use JSON or Markdown." }, icon("file", 16), "PDF (not available)"),
      h("button", { class: "btn", type: "button", onClick: async () => { try { copyText(await api.text(`/reports/${scanId}`, { query: { format: "markdown" } }), "Markdown copied"); } catch (err) { toast(err.message, "error"); } } }, icon("copy", 16), "Copy Markdown"),
    );
    try {
      const r = await api.get(`/reports/${scanId}`, { signal });
      const sev = Object.entries(r.summary.by_severity).map(([key, count]) => ({ key, count }));
      clear(body).append(
        h("div", { class: "stack" },
          h("section", { class: "card stack" }, h("h2", {}, "Summary"),
            h("dl", { class: "kv" }, h("dt", {}, "Repository"), h("dd", {}, r.repository.name), h("dt", {}, "Scan"), h("dd", {}, `${fmtDate(r.scan.started_at)} · `, pill(r.scan.status)), h("dt", {}, "Python files found"), h("dd", {}, fmtInt(r.scan.files_analyzed)), h("dt", {}, "Findings"), h("dd", {}, fmtInt(r.scan.finding_count)), h("dt", {}, "Duration"), h("dd", {}, fmtDuration(r.scan.duration_ms)), h("dt", {}, "Generated"), h("dd", {}, `${fmtDate(r.generated_at)} by RepoGuardian ${r.app_version}`)),
            barList(sev, { toneFor: (k) => SEVERITY_TONE[k], empty: "No findings." })),
          h("section", { class: "card stack" }, h("h2", {}, "Analyzers"), missedFilesBanner(r.scan.analyzers), h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Tool"), h("th", {}, "Status"), h("th", { class: "num" }, "Files analysed"), h("th", { class: "num" }, "Findings"), h("th", {}, "Detail"))), h("tbody", {}, ...r.scan.analyzers.map((a) => h("tr", {}, h("td", {}, a.tool), h("td", {}, label(a.status)), h("td", { class: "num" }, coverageText(a, r.scan.files_analyzed)), h("td", { class: "num" }, fmtInt(a.finding_count)), h("td", { class: "small muted break" }, a.detail || ""))))))),
          h("section", { class: "card stack" }, h("h2", {}, "Review summary"), h("p", { class: "small muted" }, r.review_summary.note), h("p", {}, `Approved proposals: ${fmtInt(r.review_summary.approved_proposals)} · Verified results: ${fmtInt(r.review_summary.verified_results.length)}`),
            h("div", { class: "banner warn" }, icon("alert"), r.verification.note)),
          h("section", { class: "card stack" }, h("h2", {}, `Findings (${fmtInt(r.findings.length)})`), r.findings.length ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Severity"), h("th", {}, "Rule"), h("th", {}, "Location"), h("th", {}, "Message"))), h("tbody", {}, ...r.findings.slice(0, 100).map((x) => h("tr", {}, h("td", {}, pill(x.severity)), h("td", { class: "mono" }, x.rule_id), h("td", { class: "mono break" }, `${x.file_path}:${x.line}`), h("td", { class: "break" }, x.message)))))) : h("p", { class: "muted" }, "No findings."), r.findings.length > 100 ? h("p", { class: "small muted" }, "Preview shows the first 100; the downloads contain all of them.") : null),
          h("section", { class: "card stack" }, h("h2", {}, "Known limitations"), h("ul", { style: "margin:0;padding-left:18px" }, ...r.known_limitations.map((l) => h("li", { class: "break" }, l)))),
        ),
      );
    } catch (err) {
      if (!isAbort(err)) clear(body).append(errorBanner(err, load));
    }
  }

  clear(root).append(pageHead("Reports", "Preview and export a scan. Reports state plainly that nothing was executed or verified."), h("div", { class: "card stack", style: "margin-bottom:16px" }, h("label", { class: "field" }, "Scan", sel), toolbar), body);
  await load();
}
