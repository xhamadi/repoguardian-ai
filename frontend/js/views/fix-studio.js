import { h, icon, pill, label, fmtDate, toast, copyText, confirmDialog, clear, errorBanner, emptyState, withBusy } from "../dom.js";
import { api, apiUrl, isAbort } from "../api.js";
import { state } from "../state.js";
import { navigate, replaceParams } from "../router.js";
import { diffViewer } from "../diff.js";
import { pageHead, requireRepo } from "./common.js";

const checkList = (checks) => h("ul", { class: "checks" }, ...checks.map((c) => h("li", {}, h("span", { class: c.passed ? "ok" : "no", "aria-label": c.passed ? "passed" : "failed" }, c.passed ? "✓" : "✗"), h("span", {}, h("strong", {}, label(c.name)), h("span", { class: "muted small" }, ` — ${c.detail}`)))));
/** Rejected proposals are not saved; show exactly which checks failed instead of a transient toast. */
function showPatchError(host, err) {
  clear(host).append(h("div", { class: "banner danger", role: "alert" }, icon("alert"), h("div", { class: "stack" }, h("strong", {}, err.message), err.details && Array.isArray(err.details.checks) ? checkList(err.details.checks) : null)));
}
const bullets = (title, items) => (items && items.length ? h("div", {}, h("h3", {}, title), h("ul", { style: "margin:4px 0 0;padding-left:18px" }, ...items.map((i) => h("li", { class: "break" }, i)))) : null);

export async function mount(root, { params, signal }) {
  const repo = requireRepo(root, "Fix Studio", "Review proposed changes as diffs.");
  if (!repo) return;
  let selected = params.get("proposal");
  const manualFinding = params.get("finding");
  const listHost = h("div", { class: "stack" });
  const detailHost = h("div", { class: "stack" });

  async function loadList() {
    try {
      const { items } = await api.get("/proposals", { signal, query: { repository_id: repo.id } });
      clear(listHost).append(items.length
        ? h("div", { class: "stack" }, ...items.map((p) => h("button", { class: `btn${p.id === selected ? " selected" : ""}`, type: "button", style: "justify-content:space-between;text-align:left", onClick: () => open(p.id) },
            h("span", { class: "mono break" }, p.file_path), h("span", { class: "row" }, pill(p.status), h("span", { class: "small" }, p.source)))))
        : h("p", { class: "muted small" }, "No proposals for this repository yet."));
    } catch (err) {
      if (!isAbort(err)) clear(listHost).append(errorBanner(err, loadList));
    }
  }

  function open(id) {
    selected = id;
    replaceParams("fix-studio", { proposal: id });
    loadList();
    loadDetail();
  }

  async function loadDetail() {
    if (!selected) return;
    clear(detailHost).append(h("div", { class: "skeleton" }));
    try {
      const p = await api.get(`/proposals/${selected}`, { signal });
      renderDetail(p);
    } catch (err) {
      if (!isAbort(err)) clear(detailHost).append(errorBanner(err, loadDetail));
    }
  }

  async function decide(p, verb, btn) {
    await withBusy(btn, verb === "approve" ? "Approving…" : "Rejecting…", async () => {
      try {
        await api.post(`/proposals/${p.id}/${verb}`);
        toast(verb === "approve" ? "Approved. This records your decision only; nothing was applied or verified." : "Rejected.", "success", 4500);
      } catch (err) {
        toast(err.message, "error", 8000);
      }
    });
    await loadList();
    await loadDetail();
  }

  function renderDetail(p) {
    const approveBtn = h("button", { class: "btn primary", type: "button", disabled: p.status !== "proposed" }, icon("check", 16), "Approve");
    const rejectBtn = h("button", { class: "btn danger", type: "button", disabled: p.status !== "proposed" }, icon("x", 16), "Reject");
    approveBtn.addEventListener("click", () => decide(p, "approve", approveBtn));
    rejectBtn.addEventListener("click", () => decide(p, "reject", rejectBtn));
    const editor = h("textarea", { class: "code", spellcheck: "false", "aria-label": "Edit proposed file content", hidden: true });
    editor.value = p.proposed_content;
    const saveBtn = h("button", { class: "btn primary", type: "button", hidden: true }, "Save as new proposal");
    const editErr = h("div");
    const editBtn = h("button", { class: "btn", type: "button" }, "Edit proposed content");
    editBtn.addEventListener("click", () => { editor.hidden = !editor.hidden; saveBtn.hidden = editor.hidden; });
    saveBtn.addEventListener("click", () => withBusy(saveBtn, "Validating…", async () => {
      try { const n = await api.post("/proposals", { finding_id: p.finding_id, proposed_content: editor.value }); toast("New proposal created.", "success"); open(n.id); }
      catch (err) { showPatchError(editErr, err); }
    }));
    const patchLink = p.status === "approved"
      ? h("a", { class: "btn", href: apiUrl(`/proposals/${p.id}/patch`), download: `proposal-${p.id.slice(0, 8)}.patch` }, icon("download", 16), "Download patch")
      : h("button", { class: "btn", type: "button", disabled: true, title: "Only approved proposals can be exported as a patch." }, icon("download", 16), "Download patch");
    const copyBtn = h("button", { class: "btn", type: "button", disabled: p.status !== "approved", title: p.status === "approved" ? "" : "Only approved proposals can be exported." }, icon("copy", 16), "Copy patch");
    copyBtn.addEventListener("click", async () => { try { copyText(await api.text(`/proposals/${p.id}/patch`), "Patch copied"); } catch (err) { toast(err.message, "error"); } });
    const d = p.details || {};
    clear(detailHost).append(
      h("section", { class: "card stack" },
        h("div", { class: "row between" }, h("h2", { class: "mono break" }, p.file_path), h("div", { class: "row" }, pill(p.status), pill("not_verified", "Not verified"))),
        h("p", { class: "small muted" }, `${p.source === "ai" ? `AI draft (${p.model})` : "Manual edit"} · created ${fmtDate(p.created_at)}${p.decided_at ? ` · decided ${fmtDate(p.decided_at)}` : ""}`),
        h("div", { class: "banner warn" }, icon("alert"), p.label),
        h("div", { class: "banner info" }, icon("info"), "The imported source is never modified. Approving records your decision and enables patch export. It does not apply the change, run tests or verify it."),
        h("h3", {}, "Validation (structure only)"), checkList(p.validation.checks),
        h("h3", {}, "Diff"), diffViewer(p.diff_text),
        d.explanation ? h("div", {}, h("h3", {}, "Explanation (AI-generated, unverified)"), h("p", { class: "break", style: "white-space:pre-wrap" }, d.explanation)) : null,
        bullets("Assumptions", d.assumptions), bullets("Risks", d.risks), bullets("Suggested validation", d.suggested_validation),
        h("div", { class: "row" }, approveBtn, rejectBtn, editBtn, patchLink, copyBtn, h("button", { class: "btn", type: "button", onClick: () => navigate("findings", { finding: p.finding_id }) }, "View finding"), h("button", { class: "btn", type: "button", onClick: () => navigate("tests", { finding: p.finding_id }) }, icon("flask", 16), "Tests")),
        editor, saveBtn, editErr),
    );
  }

  // Manual proposal for a finding: loads the whole file for editing.
  async function startManual(findingId) {
    clear(detailHost).append(h("div", { class: "skeleton" }));
    try {
      const [fd, file] = await Promise.all([api.get(`/findings/${findingId}`, { signal }), api.get(`/findings/${findingId}/file`, { signal })]);
      const editor = h("textarea", { class: "code", spellcheck: "false", "aria-label": `Edit ${file.file_path}`, style: "min-height:380px" });
      editor.value = file.text;
      const btn = h("button", { class: "btn primary", type: "button" }, "Create proposal and review diff");
      const errHost = h("div");
      btn.addEventListener("click", () => withBusy(btn, "Validating…", async () => {
        try { const p = await api.post("/proposals", { finding_id: findingId, proposed_content: editor.value }); toast("Proposal created. Review the diff below.", "success"); open(p.id); }
        catch (err) { showPatchError(errHost, err); }
      }));
      clear(detailHost).append(h("section", { class: "card stack" },
        h("h2", {}, "Edit manually"),
        h("p", { class: "break" }, `Finding: ${fd.rule_id} at ${fd.file_path}:${fd.line}: ${fd.message}`),
        h("p", { class: "small muted" }, "Edit the full file below. Your edit is stored as a proposal for review; the imported copy is not changed."),
        editor, h("div", { class: "row" }, btn), errHost));
    } catch (err) {
      if (!isAbort(err)) clear(detailHost).append(errorBanner(err));
    }
  }

  clear(root).append(
    pageHead("Fix Studio", "Every fix is a proposal you review as a diff. Nothing is applied to your repository, and nothing is labelled verified."),
    h("div", { class: "side-layout" },
      h("section", { class: "card stack" }, h("h2", {}, "Proposals"), listHost, h("button", { class: "btn small", type: "button", onClick: () => navigate("findings") }, "Pick a finding to fix")),
      detailHost),
  );
  await loadList();
  if (selected) await loadDetail();
  else if (manualFinding) await startManual(manualFinding);
  else clear(detailHost).append(h("div", { class: "card" }, emptyState({ iconName: "wrench", title: "Select a proposal", body: "Choose one on the left, or open a finding in the Findings Explorer and choose “Propose fix (AI)” or “Edit manually”." })));
}
