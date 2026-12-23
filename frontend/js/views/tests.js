import { h, icon, pill, label, fmtDate, toast, copyText, clear, errorBanner, emptyState, withBusy } from "../dom.js";
import { api, apiUrl, isAbort } from "../api.js";
import { aiReady, aiUnavailableReason } from "../state.js";
import { navigate, replaceParams } from "../router.js";
import { pageHead, requireRepo, aiNotice, withAiBusy } from "./common.js";
import { state } from "../state.js";

export async function mount(root, { params, signal }) {
  const repo = requireRepo(root, "Test Assistant", "Draft tests for findings.");
  if (!repo) return;
  let selected = params.get("suggestion");
  const listHost = h("div", { class: "stack" });
  const detailHost = h("div");
  let findings = [];
  if (repo.latest_scan_id) {
    try { findings = (await api.get(`/scans/${repo.latest_scan_id}/findings`, { signal, query: { page_size: 200 } })).items; } catch (err) { if (isAbort(err)) return; }
  }
  const findingSel = h("select", { "aria-label": "Finding to write tests for", style: "width:100%" }, ...findings.map((x) => h("option", { value: x.id, selected: x.id === params.get("finding") }, `${x.severity.toUpperCase()} · ${x.rule_id} · ${x.file_path}:${x.line}`)));
  const genBtn = h("button", { class: "btn primary", type: "button", disabled: !aiReady() || !findings.length, title: aiReady() ? "" : aiUnavailableReason() }, icon("sparkles", 16), "Generate test draft (AI)");
  genBtn.addEventListener("click", () => withAiBusy(genBtn, async () => {
    try { const t = await api.post("/ai/suggest-tests", { finding_id: findingSel.value }); selected = t.id; await loadList(); await loadDetail(); }
    catch (err) { toast(err.message, "error", 8000); }
  }));

  async function loadList() {
    try {
      const { items } = await api.get("/test-suggestions", { signal, query: { repository_id: repo.id } });
      clear(listHost).append(items.length
        ? h("div", { class: "stack" }, ...items.map((t) => h("button", { class: `btn${t.id === selected ? " selected" : ""}`, type: "button", style: "justify-content:flex-start;text-align:left", onClick: () => { selected = t.id; replaceParams("tests", { suggestion: t.id }); loadList(); loadDetail(); } }, h("span", { class: "mono break" }, t.file_path))))
        : h("p", { class: "muted small" }, "No test drafts yet."));
    } catch (err) { if (!isAbort(err)) clear(listHost).append(errorBanner(err, loadList)); }
  }

  async function loadDetail() {
    if (!selected) return clear(detailHost).append(h("div", { class: "card" }, emptyState({ iconName: "flask", title: "No test draft selected", body: "Generate one with the local AI model (needs Ollama), or open an existing draft from the list." })));
    clear(detailHost).append(h("div", { class: "skeleton" }));
    try {
      const t = await api.get(`/test-suggestions/${selected}`, { signal });
      const d = t.details || {};
      const editor = h("textarea", { class: "code", spellcheck: "false", "aria-label": "Test code", style: "min-height:340px" });
      editor.value = t.test_code;
      const saveBtn = h("button", { class: "btn primary", type: "button" }, "Save edits");
      saveBtn.addEventListener("click", () => withBusy(saveBtn, "Saving…", async () => {
        try { await api.patch(`/test-suggestions/${t.id}`, { test_code: editor.value }); toast("Saved.", "success", 2000); await loadDetail(); }
        catch (err) { toast(err.message, "error", 7000); }
      }));
      clear(detailHost).append(h("section", { class: "card stack" },
        h("div", { class: "row between" }, h("h2", { class: "mono break" }, t.file_path), h("div", { class: "row" }, pill("not_verified", t.label), pill(t.syntax_valid ? "ok" : "failed", t.syntax_valid ? "Parses as Python" : "Does not parse"))),
        h("div", { class: "banner warn" }, icon("alert"), "These tests are AI-drafted and have never been run. They may fail, test the wrong thing, or need imports adjusted. “Parses as Python” is a syntax check only."),
        h("p", { class: "small muted" }, `Model: ${t.model || "–"} · updated ${fmtDate(t.updated_at)}`),
        editor,
        h("div", { class: "row" }, saveBtn,
          h("button", { class: "btn", type: "button", onClick: () => copyText(editor.value, "Test code copied") }, icon("copy", 16), "Copy"),
          h("a", { class: "btn", href: apiUrl(`/test-suggestions/${t.id}/file`), download: "" }, icon("download", 16), "Download .py (saved version)"),
          h("button", { class: "btn", type: "button", onClick: () => navigate("findings", { finding: t.finding_id }) }, "View finding")),
        d.categories && d.categories.length ? h("p", { class: "small" }, "Categories: ", d.categories.map(label).join(", ")) : null,
        d.edge_cases && d.edge_cases.length ? h("div", {}, h("h3", {}, "Edge cases"), h("ul", { style: "margin:4px 0 0;padding-left:18px" }, ...d.edge_cases.map((e) => h("li", { class: "break" }, e)))) : null,
        d.assumptions && d.assumptions.length ? h("div", {}, h("h3", {}, "Assumptions"), h("ul", { style: "margin:4px 0 0;padding-left:18px" }, ...d.assumptions.map((e) => h("li", { class: "break" }, e)))) : null,
      ));
    } catch (err) { if (!isAbort(err)) clear(detailHost).append(errorBanner(err, loadDetail)); }
  }

  clear(root).append(
    pageHead("Test Assistant", "Draft pytest tests for a finding. RepoGuardian never runs them: every draft is labelled “Test generated — not executed.”"),
    aiNotice(state.ai),
    h("div", { class: "side-layout", style: "margin-top:12px" },
      h("section", { class: "card stack" }, h("h2", {}, "Drafts"), listHost, h("h3", {}, "New draft"), findings.length ? findingSel : h("p", { class: "muted small" }, "Run a scan with findings first."), genBtn),
      detailHost),
  );
  await loadList();
  await loadDetail();
}
