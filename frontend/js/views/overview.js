import { h, icon, pill, fmtDate, fmtInt, emptyState, clear } from "../dom.js";
import { api } from "../api.js";
import { state, currentRepo } from "../state.js";
import { navigate, hashFor } from "../router.js";
import { barList, SEVERITY_TONE, severityLegend } from "../charts.js";
import { pageHead, loading, aiNotice } from "./common.js";

function stat(iconName, tone, title, value, hint) {
  return h("div", { class: "card stat", style: `--tone:${tone}` }, h("div", { class: "top" }, h("span", { class: "icon-wrap" }, icon(iconName, 16)), title), h("div", { class: "value" }, value), h("div", { class: "hint" }, hint));
}

export async function mount(root, { signal }) {
  const head = pageHead("Overview", "Where your repositories stand, based on real scan data stored on this computer.");
  if (!state.repos.length) {
    clear(root).append(head, h("div", { class: "card" }, emptyState({
      iconName: "shield",
      title: "Welcome to RepoGuardian AI",
      body: "Import a Python repository (ZIP or public GitHub URL), scan it with Ruff, Bandit and built-in checks, then review findings, optionally with a local AI model.",
      action: h("button", { class: "btn primary", type: "button", onClick: () => navigate("repositories") }, icon("upload", 16), "Import your first repository"),
    })), aiNotice(state.ai));
    return;
  }
  root.append(head, loading());
  const repo = currentRepo();
  const a = await api.get("/analytics", { signal, query: { repository_id: repo && repo.id } });
  const latest = a.scan_history[a.scan_history.length - 1];
  const high = a.totals.high_severity_in_latest_scans;
  clear(root).append(
    head,
    aiNotice(state.ai),
    h("p", { class: "muted small", style: "margin:12px 0" }, `Showing: ${repo ? repo.name : "all repositories"} (change it with the selector at the top).`),
    h("div", { class: "grid stats" },
      stat("folder", "var(--accent)", "Repositories", fmtInt(state.repos.length), `${fmtInt(repo ? repo.file_count : 0)} files in active repository`),
      stat("scan", "var(--accent-2)", "Scans", fmtInt(a.totals.scans), latest ? `Last: ${fmtDate(latest.started_at)}` : "No scans yet"),
      stat("list", "var(--warning)", "Findings (latest scan)", fmtInt(a.totals.findings_in_latest_scans), "Static-analysis results; not all are real bugs"),
      stat("alert", "var(--danger)", "High severity", fmtInt(high), "Severity is a rule-category heuristic"),
    ),
    h("div", { class: "grid two", style: "margin-top:16px" },
      h("section", { class: "card" }, h("h2", {}, "Findings by severity"), barList(a.by_severity, { toneFor: (k) => SEVERITY_TONE[k], empty: "No findings. Run a scan or the code is clean for the enabled analyzers." }), severityLegend()),
      h("section", { class: "card" }, h("h2", {}, "Recent scans"),
        a.scan_history.length
          ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "When"), h("th", {}, "Status"), h("th", { class: "num" }, "Findings"))),
              h("tbody", {}, ...a.scan_history.slice(-5).reverse().map((s) => h("tr", {}, h("td", {}, fmtDate(s.started_at)), h("td", {}, pill(s.status)), h("td", { class: "num" }, fmtInt(s.finding_count)))))))
          : h("p", { class: "muted" }, "No scans yet.")),
    ),
    h("section", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Workflow"),
      h("div", { class: "chips" }, ...[
        ["1. Import", "repositories"], ["2. Scan", "scan"], ["3. Inspect findings", "findings"], ["4. Explain with AI", "ai-review"],
        ["5. Propose fix & review diff", "fix-studio"], ["6. Suggest tests", "tests"], ["7. Export report", "reports"],
      ].map(([text, route]) => h("a", { class: "chip", href: hashFor(route), style: "text-decoration:none" }, text)))),
    h("section", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Analyzers"),
      h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Analyzer"), h("th", {}, "Status"), h("th", {}, "Version"))),
        h("tbody", {}, ...(state.system ? state.system.analyzers : []).map((x) => h("tr", {}, h("td", {}, x.name), h("td", {}, pill(x.available ? "ready" : "failed", x.available ? "available" : "not installed"), !x.available && x.detail ? h("span", { class: "muted small" }, ` ${x.detail}`) : null), h("td", {}, x.version || "–")))))),
      h("p", { class: "muted small", style: "margin-top:8px" }, "Analysis supports Python only. Nothing from imported repositories is ever executed.")),
  );
}
