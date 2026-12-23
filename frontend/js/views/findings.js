import { h, icon, pill, label, fmtInt, toast, copyText, downloadText, safeLink, debounce, errorBanner, clear, skeleton, withBusy, emptyState } from "../dom.js";
import { api, isAbort } from "../api.js";
import { state, aiReady, aiUnavailableReason } from "../state.js";
import { navigate, replaceParams } from "../router.js";
import { pageHead, requireRepo, noScanState } from "./common.js";
import { explanationCard, codeExcerpt } from "./explain.js";

const SEVERITIES = ["high", "medium", "low", "info"];
const STATUSES = ["open", "confirmed", "false_positive", "accepted_risk", "fixed"];

export async function mount(root, { params, signal }) {
  const repo = requireRepo(root, "Findings Explorer", "Browse, filter and review scan findings.");
  if (!repo) return;
  if (!repo.latest_scan_id) return noScanState(root, "Findings Explorer", "Browse, filter and review scan findings.", repo);
  const scanId = repo.latest_scan_id;

  const f = { severity: [], tool: "", review_status: "", file: "", q: params.get("q") || "", sort: "severity", direction: "desc", page: 1, page_size: 25 };
  let selectedId = params.get("finding");
  let lastList = null;

  const filterHost = h("aside", { class: "card panel", "aria-label": "Filters" });
  const tableHost = h("div");
  const detailHost = h("aside", { class: "card panel detail", "aria-label": "Finding detail" });
  const searchBox = h("input", { type: "search", value: f.q, placeholder: "Search message, rule or file…", "aria-label": "Search findings", style: "flex:1;min-width:180px" });

  const sync = () => replaceParams("findings", { finding: selectedId, q: f.q });

  async function loadList() {
    clear(tableHost).append(skeleton(5));
    try {
      lastList = await api.get(`/scans/${scanId}/findings`, { signal, query: { severity: f.severity, tool: f.tool, review_status: f.review_status, file: f.file, q: f.q, sort: f.sort, direction: f.direction, page: f.page, page_size: f.page_size } });
      renderTable();
      renderFilters();
    } catch (err) {
      if (!isAbort(err)) clear(tableHost).append(errorBanner(err, loadList));
    }
  }

  let files = [];
  async function loadFiles() {
    try {
      files = (await api.get(`/scans/${scanId}/files`, { signal })).items;
      renderFilters();
    } catch (err) {
      if (!isAbort(err)) toast(err.message, "error");
    }
  }

  function renderFilters() {
    const counts = (lastList && lastList.counts) || { by_severity: {}, by_tool: {} };
    clear(filterHost).append(
      h("div", { class: "filter-group" }, h("h3", {}, "Severity"),
        ...SEVERITIES.map((s) => h("label", { class: "check" },
          h("input", { type: "checkbox", checked: f.severity.includes(s), onChange: (e) => { f.severity = e.target.checked ? [...f.severity, s] : f.severity.filter((x) => x !== s); f.page = 1; loadList(); } }),
          pill(s), h("span", { class: "muted small" }, fmtInt(counts.by_severity[s] || 0))))),
      h("div", { class: "filter-group" }, h("label", { class: "field" }, "Tool",
        h("select", { onChange: (e) => { f.tool = e.target.value; f.page = 1; loadList(); } }, h("option", { value: "" }, "All tools"), ...Object.keys(counts.by_tool).map((t) => h("option", { value: t, selected: f.tool === t }, `${t} (${counts.by_tool[t]})`))))),
      h("div", { class: "filter-group" }, h("label", { class: "field" }, "Review status",
        h("select", { onChange: (e) => { f.review_status = e.target.value; f.page = 1; loadList(); } }, h("option", { value: "" }, "Any status"), ...STATUSES.map((s) => h("option", { value: s, selected: f.review_status === s }, label(s)))))),
      h("div", { class: "filter-group" }, h("h3", {}, "Files"),
        h("div", { class: "file-list" },
          h("button", { type: "button", "aria-pressed": String(!f.file), onClick: () => { f.file = ""; f.page = 1; loadList(); } }, h("span", {}, "All files")),
          ...files.map((x) => h("button", { type: "button", title: x.file_path, "aria-pressed": String(f.file === x.file_path), onClick: () => { f.file = f.file === x.file_path ? "" : x.file_path; f.page = 1; loadList(); } }, h("span", { class: "break" }, x.file_path), h("span", { class: "muted" }, x.count))))),
      h("button", { class: "btn small", type: "button", onClick: () => { Object.assign(f, { severity: [], tool: "", review_status: "", file: "", q: "", page: 1 }); searchBox.value = ""; sync(); loadList(); } }, "Clear filters"),
    );
  }

  const sortBtn = (key, text) => h("th", { "aria-sort": f.sort === key ? (f.direction === "asc" ? "ascending" : "descending") : "none" },
    h("button", { type: "button", onClick: () => { if (f.sort === key) f.direction = f.direction === "asc" ? "desc" : "asc"; else { f.sort = key; f.direction = key === "severity" ? "desc" : "asc"; } f.page = 1; loadList(); } }, text, f.sort === key ? (f.direction === "asc" ? " ▲" : " ▼") : ""));

  function renderTable() {
    const { items, total, page } = lastList;
    const pages = Math.max(1, Math.ceil(total / f.page_size));
    clear(tableHost).append(
      items.length
        ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, sortBtn("severity", "Severity"), sortBtn("rule_id", "Rule"), sortBtn("file_path", "Location"), h("th", {}, "Message"), sortBtn("review_status", "Status"))),
            h("tbody", {}, ...items.map((x) => h("tr", { class: `clickable${x.id === selectedId ? " selected" : ""}`, tabindex: "0", "aria-label": `${x.severity} ${x.rule_id} in ${x.file_path} line ${x.line}`,
              onClick: () => select(x.id), onKeydown: (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), select(x.id)) },
              h("td", {}, pill(x.severity)), h("td", { class: "mono nowrap" }, x.rule_id, h("div", { class: "muted small" }, x.tool)), h("td", { class: "mono break" }, `${x.file_path}:${x.line}`), h("td", { class: "break" }, x.message), h("td", {}, pill(x.review_status)))))))
        : emptyState({ iconName: "search", title: total === 0 && !f.q && !f.file && !f.tool && !f.review_status && !f.severity.length ? "No findings" : "No findings match these filters", body: "Adjust or clear the filters, or run another scan." }),
      h("div", { class: "pager" }, h("span", { class: "small muted" }, `${fmtInt(total)} finding${total === 1 ? "" : "s"} · page ${page} of ${pages}`),
        h("div", { class: "row" }, h("button", { class: "btn small", type: "button", disabled: page <= 1, onClick: () => { f.page--; loadList(); } }, "Previous"), h("button", { class: "btn small", type: "button", disabled: page >= pages, onClick: () => { f.page++; loadList(); } }, "Next"))),
    );
  }

  function select(id) {
    selectedId = id;
    sync();
    if (lastList) renderTable();
    loadDetail();
  }

  async function loadDetail() {
    if (!selectedId) {
      return clear(detailHost).append(emptyState({ iconName: "bug", title: "Select a finding", body: "Choose a row to see the code, the rule and the review actions." }));
    }
    clear(detailHost).append(skeleton(6));
    try {
      const id = selectedId;
      const [d, src] = await Promise.all([api.get(`/findings/${id}`, { signal }), api.get(`/findings/${id}/source`, { signal }).catch(() => null)]);
      if (id !== selectedId) return;
      renderDetail(d, src);
    } catch (err) {
      if (isAbort(err)) return;
      clear(detailHost).append(errorBanner(err, loadDetail));
    }
  }

  function renderDetail(d, src) {
    const aiOk = aiReady();
    const why = aiOk ? "" : aiUnavailableReason();
    const explainOut = h("div");
    if (d.explanation) explainOut.append(explanationCard(d.explanation));
    const statusSel = h("select", { "aria-label": "Review status", onChange: async (e) => {
      try {
        await api.patch(`/findings/${d.id}`, { review_status: e.target.value });
        toast(`Marked as ${label(e.target.value)}.`, "success", 2500);
        loadList();
      } catch (err) { toast(err.message, "error"); e.target.value = d.review_status; }
    } }, ...STATUSES.map((s) => h("option", { value: s, selected: d.review_status === s }, label(s))));

    const explainBtn = h("button", { class: "btn", type: "button", disabled: !aiOk, title: why || "Ask the local model to explain this finding" }, icon("sparkles", 16), "Explain with AI");
    explainBtn.addEventListener("click", () => withBusy(explainBtn, "Asking the model…", async () => {
      try { clear(explainOut).append(explanationCard(await api.post("/ai/explain", { finding_id: d.id }))); }
      catch (err) { toast(err.message, "error", 7000); }
    }));
    const aiFixBtn = h("button", { class: "btn", type: "button", disabled: !aiOk, title: why || "Ask the local model for a fix proposal" }, icon("wrench", 16), "Propose fix (AI)");
    aiFixBtn.addEventListener("click", () => withBusy(aiFixBtn, "Drafting…", async () => {
      try { const p = await api.post("/ai/propose-fix", { finding_id: d.id }); navigate("fix-studio", { proposal: p.id }); }
      catch (err) { toast(err.message, "error", 7000); }
    }));
    const testBtn = h("button", { class: "btn", type: "button", disabled: !aiOk, title: why || "Ask the local model to draft tests" }, icon("flask", 16), "Suggest tests");
    testBtn.addEventListener("click", () => withBusy(testBtn, "Drafting…", async () => {
      try { const t = await api.post("/ai/suggest-tests", { finding_id: d.id }); navigate("tests", { suggestion: t.id }); }
      catch (err) { toast(err.message, "error", 7000); }
    }));

    const text = `${d.severity.toUpperCase()} ${d.rule_id} (${d.tool})\n${d.file_path}:${d.line}\n${d.message}`;
    clear(detailHost).append(h("div", { class: "stack" },
      h("div", { class: "row between" }, h("h2", { class: "break" }, d.rule_id), pill(d.severity)),
      h("p", { class: "break" }, d.message),
      h("p", { class: "mono small muted break" }, `${d.file_path}:${d.line}${d.column ? `:${d.column}` : ""} · ${d.tool}`),
      src ? codeExcerpt(src.text, src.first_line, src.line) : h("p", { class: "muted small" }, "Source is no longer available."),
      h("p", { class: "small muted" }, d.severity_basis),
      d.remediation_ref ? h("p", { class: "small" }, "Rule reference: ", safeLink(d.remediation_ref)) : null,
      h("div", { class: "banner info" }, icon("info"), d.next_action),
      h("label", { class: "field" }, "Review status", statusSel),
      h("div", { class: "row" }, explainBtn, aiFixBtn, h("button", { class: "btn", type: "button", onClick: () => navigate("fix-studio", { finding: d.id }) }, icon("wrench", 16), "Edit manually"), testBtn),
      !aiOk ? h("p", { class: "small muted" }, `AI actions are disabled: ${why}`) : null,
      explainOut,
      d.proposals.length ? h("div", {}, h("h3", {}, "Fix proposals"), ...d.proposals.map((p) => h("p", { class: "small" }, h("a", { href: `#/fix-studio?proposal=${encodeURIComponent(p.id)}` }, `${p.source} proposal`), " ", pill(p.status), " ", pill(p.verification_status, "not verified")))) : null,
      d.test_suggestions.length ? h("div", {}, h("h3", {}, "Test suggestions"), ...d.test_suggestions.map((t) => h("p", { class: "small" }, h("a", { href: `#/tests?suggestion=${encodeURIComponent(t.id)}` }, "Test draft"), " — not executed"))) : null,
      h("div", { class: "row" },
        h("button", { class: "btn small", type: "button", onClick: () => copyText(text, "Finding copied") }, icon("copy", 14), "Copy"),
        h("button", { class: "btn small", type: "button", onClick: () => downloadText(`finding-${d.id.slice(0, 8)}.json`, JSON.stringify(d, null, 2), "application/json") }, icon("download", 14), "Export JSON"),
        h("button", { class: "btn small", type: "button", onClick: () => navigate("ai-review", { finding: d.id }) }, icon("sparkles", 14), "Open in AI Review")),
    ));
  }

  const onSearch = debounce(() => { f.q = searchBox.value.trim(); f.page = 1; sync(); loadList(); }, 300);
  searchBox.addEventListener("input", onSearch);

  clear(root).append(
    pageHead("Findings Explorer", `${repo.name} · latest scan. Severity is a rule-category heuristic, and findings are static-analysis signals, not confirmed bugs.`),
    h("div", { class: "row", style: "margin-bottom:12px" }, searchBox),
    h("div", { class: "explorer" }, filterHost, tableHost, detailHost),
  );
  renderFilters();
  loadDetail();
  await Promise.all([loadFiles(), loadList()]);
}
