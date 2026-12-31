import { h, icon, pill, fmtDate, fmtDuration, fmtInt, errorBanner, clear, fill } from "../dom.js";
import { api, isAbort } from "../api.js";
import { state, notify, refreshRepos, selectRepo } from "../state.js";
import { navigate } from "../router.js";
import { pageHead, requireRepo, coverageText, missedFilesBanner } from "./common.js";

function analyzerTable(rows, total) {
  return h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Analyzer"), h("th", {}, "Status"), h("th", { class: "num" }, "Files analysed"), h("th", { class: "num" }, "Findings"), h("th", {}, "Detail"))),
    h("tbody", {}, ...rows.map((a) => h("tr", {}, h("td", {}, a.tool, a.version ? h("span", { class: "muted small" }, ` v${a.version}`) : null), h("td", {}, pill(a.status === "ok" ? "ok" : a.status === "unavailable" ? "info" : "failed", a.status)), h("td", { class: "num" }, coverageText(a, total)), h("td", { class: "num" }, fmtInt(a.finding_count)), h("td", { class: "break small muted" }, a.detail || ""))))));
}

export async function mount(root, { signal }) {
  const repo = requireRepo(root, "New Scan", "Run Ruff, Bandit and built-in checks on an imported repository.");
  if (!repo) return;
  const resultHost = h("div");
  const progressHost = h("div");
  const runBtn = h("button", { class: "btn primary", type: "button" }, icon("play", 16), "Start scan");
  const picker = h("select", { "aria-label": "Repository to scan", onChange: (e) => selectRepo(e.target.value) }, ...state.repos.map((r) => h("option", { value: r.id, selected: r.id === repo.id }, r.name)));

  async function run() {
    state.scanRunning = true;
    notify();
    runBtn.disabled = true;
    picker.disabled = true;
    clear(resultHost);
    const start = Date.now();
    const timer = h("span", { class: "small muted" }, "Scanning… 0 s");
    const tick = setInterval(() => (timer.textContent = `Scanning… ${Math.round((Date.now() - start) / 1000)} s`), 500);
    fill(progressHost, h("div", { class: "card stack", role: "status" }, timer, h("div", { class: "indeterminate" }), h("p", { class: "small muted" }, "The analyzers run on a copy-free, read-only view of the imported files. The scan cannot be cancelled once started; it stops on its own at the configured timeout.")));
    try {
      const scan = await api.post("/scans", { repository_id: repo.id });
      await refreshRepos();
      fill(resultHost, renderResult(scan));
    } catch (err) {
      fill(resultHost, errorBanner(err));
    } finally {
      clearInterval(tick);
      clear(progressHost);
      state.scanRunning = false;
      notify();
      runBtn.disabled = false;
      picker.disabled = false;
      loadHistory();
    }
  }

  function renderResult(scan) {
    return h("section", { class: "card stack" },
      h("div", { class: "row between" }, h("h2", {}, "Scan result"), pill(scan.status)),
      scan.error ? h("div", { class: "banner danger", role: "alert" }, icon("alert"), scan.error) : null,
      scan.truncated ? h("div", { class: "banner warn" }, icon("alert"), "The limit of findings per scan was reached. The Detail column says which files have more findings than shown.") : null,
      h("dl", { class: "kv" }, h("dt", {}, "Python files found"), h("dd", {}, fmtInt(scan.files_analyzed)), h("dt", {}, "Findings"), h("dd", {}, fmtInt(scan.finding_count)), h("dt", {}, "Duration"), h("dd", {}, fmtDuration(scan.duration_ms)), h("dt", {}, "Inline suppressions"), h("dd", {}, scan.config.ignore_inline_suppressions ? "Ignored (noqa / nosec do not hide findings)" : "Honoured")),
      missedFilesBanner(scan.analyzers),
      analyzerTable(scan.analyzers, scan.files_analyzed),
      scan.analyzers.some((a) => a.status !== "ok") ? h("p", { class: "small muted" }, "One or more analyzers did not run, so this result is incomplete. See the detail column.") : null,
      h("div", { class: "row" }, h("button", { class: "btn primary", type: "button", onClick: () => navigate("findings") }, icon("list", 16), "Inspect findings"), h("button", { class: "btn", type: "button", onClick: () => navigate("reports") }, icon("file", 16), "Open report")));
  }

  const historyHost = h("div");
  async function loadHistory() {
    try {
      const { items } = await api.get("/scans", { signal, query: { repository_id: repo.id } });
      fill(historyHost, items.length
        ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Started"), h("th", {}, "Status"), h("th", { class: "num" }, "Files"), h("th", { class: "num" }, "Findings"), h("th", { class: "num" }, "Duration"))),
            h("tbody", {}, ...items.map((s) => h("tr", {}, h("td", {}, fmtDate(s.started_at)), h("td", {}, pill(s.status)), h("td", { class: "num" }, fmtInt(s.files_analyzed)), h("td", { class: "num" }, fmtInt(s.finding_count)), h("td", { class: "num" }, fmtDuration(s.duration_ms)))))))
        : h("p", { class: "muted" }, "No scans yet for this repository."));
    } catch (err) {
      if (!isAbort(err)) fill(historyHost, errorBanner(err, loadHistory));
    }
  }

  runBtn.addEventListener("click", run);
  fill(root,
    pageHead("New Scan", "Scans are static analysis only. Imported code is never executed, and the repository's own lint configuration cannot hide findings."),
    h("section", { class: "card stack" },
      h("div", { class: "picker" }, h("label", { class: "field" }, "Repository", picker)),
      h("div", {}, h("strong", {}, "Analyzers"), h("ul", { class: "checks", style: "margin-top:6px" }, ...(state.system ? state.system.analyzers : []).map((a) => h("li", {}, h("span", { class: a.available ? "ok" : "no" }, a.available ? "✓" : "✗"), `${a.name}${a.available ? "" : ` — ${a.detail || "not available"}`}`)))),
      h("div", { class: "row" }, runBtn)),
    progressHost, resultHost,
    h("section", { class: "card", style: "margin-top:16px" }, h("h2", {}, "Scan history"), historyHost),
  );
  await loadHistory();
}
