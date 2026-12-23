import { h, icon, fmtInt, fmtDate, label, clear, errorBanner, emptyState } from "../dom.js";
import { api, isAbort } from "../api.js";
import { state } from "../state.js";
import { barList, lineChart, SEVERITY_TONE, severityLegend } from "../charts.js";
import { navigate } from "../router.js";
import { pageHead, loading } from "./common.js";

export async function mount(root, { signal }) {
  const f = { repository_id: state.repoId || "", since: "", until: "" };
  const body = h("div");
  const repoSel = h("select", { "aria-label": "Repository filter", onChange: (e) => (f.repository_id = e.target.value) }, h("option", { value: "" }, "All repositories"), ...state.repos.map((r) => h("option", { value: r.id, selected: r.id === f.repository_id }, r.name)));
  const since = h("input", { type: "date", "aria-label": "From date", onChange: (e) => (f.since = e.target.value) });
  const until = h("input", { type: "date", "aria-label": "To date", onChange: (e) => (f.until = e.target.value) });
  const apply = h("button", { class: "btn primary", type: "button", onClick: load }, "Apply");
  const reset = h("button", { class: "btn", type: "button", onClick: () => { f.repository_id = ""; f.since = ""; f.until = ""; repoSel.value = ""; since.value = ""; until.value = ""; load(); } }, "Reset");

  const card = (title, ...kids) => h("section", { class: "card stack" }, h("h2", {}, title), ...kids);

  async function load() {
    clear(body).append(loading());
    try {
      const a = await api.get("/analytics", { signal, query: f });
      if (!a.totals.scans) {
        return clear(body).append(h("div", { class: "card" }, emptyState({ iconName: "chart", title: "No scan data in this range", body: "Analytics are computed only from completed scans stored on this computer. Run a scan, or widen the date range.", action: h("button", { class: "btn primary", type: "button", onClick: () => navigate("scan") }, "Run a scan") })));
      }
      const trend = a.scan_history.map((s) => ({ label: new Date(s.started_at).toLocaleDateString(undefined, { month: "short", day: "numeric" }), value: s.finding_count }));
      clear(body).append(
        h("div", { class: "grid stats" },
          ...[["Repositories", a.totals.repositories], ["Scans", a.totals.scans], ["Findings (latest scan per repo)", a.totals.findings_in_latest_scans], ["High severity", a.totals.high_severity_in_latest_scans]].map(([t, v]) => h("div", { class: "card stat" }, h("div", { class: "top" }, t), h("div", { class: "value" }, fmtInt(v))))),
        h("p", { class: "small muted", style: "margin:8px 0" }, "Distributions use the latest finished scan of each repository. Severity is a rule-category heuristic, not a measured risk score. No overall “quality score” is shown because none is defined."),
        h("div", { class: "grid two" },
          card("Severity", barList(a.by_severity, { toneFor: (k) => SEVERITY_TONE[k] }), severityLegend()),
          card("Tools", barList(a.by_tool, { tone: "var(--accent-2)" })),
          card("Top rules", barList(a.by_rule.slice(0, 10), { format: (k) => k, tone: "var(--accent)" })),
          card("Top files", barList(a.by_file.slice(0, 10), { format: (k) => k, tone: "var(--warning)" })),
          card("Review status", barList(a.by_review_status, { tone: "var(--success)" })),
          card("Fix proposals", barList(a.proposal_outcomes, { tone: "var(--accent)", empty: "No proposals yet." }), h("p", { class: "small muted" }, "Verification: " + (a.verification_outcomes.length ? a.verification_outcomes.map((v) => `${label(v.key)} ${v.count}`).join(", ") : "none") + ". RepoGuardian does not execute code, so proposals stay “not verified”.")),
        ),
        h("div", { style: "margin-top:16px" }, card("Findings per scan", a.has_trend_data ? lineChart(trend) : emptyState({ iconName: "chart", title: "Trend needs at least two scans", body: "Run another scan to see how findings change over time." }))),
        h("div", { style: "margin-top:16px" }, card("Scan history", h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Started"), h("th", {}, "Status"), h("th", { class: "num" }, "Files"), h("th", { class: "num" }, "Findings"))), h("tbody", {}, ...a.scan_history.slice().reverse().map((s) => h("tr", {}, h("td", {}, fmtDate(s.started_at)), h("td", {}, label(s.status)), h("td", { class: "num" }, fmtInt(s.files_analyzed)), h("td", { class: "num" }, fmtInt(s.finding_count))))))))),
      );
    } catch (err) {
      if (!isAbort(err)) clear(body).append(errorBanner(err, load));
    }
  }

  clear(root).append(
    pageHead("Analytics", "Real aggregates over the scans stored on this computer."),
    h("div", { class: "card row", style: "margin-bottom:16px" }, h("label", { class: "field" }, "Repository", repoSel), h("label", { class: "field" }, "From (UTC day)", since), h("label", { class: "field" }, "To (UTC day, inclusive)", until), h("div", { class: "row", style: "align-self:flex-end" }, apply, reset)),
    body,
  );
  await load();
}
