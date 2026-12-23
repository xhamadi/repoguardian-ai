import { h, icon, pill, toast, clear, errorBanner, emptyState, fmtInt, label, copyText } from "../dom.js";
import { api, isAbort } from "../api.js";
import { state, aiReady, aiUnavailableReason, refreshAi } from "../state.js";
import { navigate, replaceParams } from "../router.js";
import { pageHead, requireRepo, noScanState, aiNotice, watchAi, withAiBusy } from "./common.js";
import { explanationCard, codeExcerpt } from "./explain.js";

const CHIPS = [
  "Why is this a problem?",
  "What is the potential impact?",
  "Is this likely a false positive?",
  "What is the smallest safe fix?",
  "How could I test for this?",
];

export async function mount(root, { params, signal }) {
  const repo = requireRepo(root, "AI Review", "Ask a local model about one finding at a time.");
  if (!repo) return;
  if (!repo.latest_scan_id) return noScanState(root, "AI Review", "Ask a local model about one finding at a time.", repo);

  const { items } = await api.get(`/scans/${repo.latest_scan_id}/findings`, { signal, query: { sort: "severity", direction: "desc", page_size: 200 } });
  if (!items.length) {
    clear(root).append(pageHead("AI Review"), h("div", { class: "card" }, emptyState({ iconName: "check", title: "No findings to review", body: "The latest scan produced no findings." })));
    return;
  }
  let finding = items.find((x) => x.id === params.get("finding")) || items[0];
  const histories = new Map(); // finding id -> messages (kept in memory only)
  let pending = null;

  const picker = h("select", { "aria-label": "Finding to discuss", style: "width:100%", onChange: (e) => { finding = items.find((x) => x.id === e.target.value); replaceParams("ai-review", { finding: finding.id }); drawContext(); drawChat(); } },
    ...items.map((x) => h("option", { value: x.id, selected: x.id === finding.id }, `${x.severity.toUpperCase()} · ${x.rule_id} · ${x.file_path}:${x.line}`)));
  const contextHost = h("div", { class: "stack" });
  const chatHost = h("div", { class: "chat", role: "log", "aria-live": "polite", "aria-label": "Conversation" });
  const chipHost = h("div", { class: "chips" });
  const input = h("input", { type: "text", maxlength: 500, placeholder: "Ask a question about this finding (max 500 characters)", "aria-label": "Your question", style: "flex:1;min-width:200px" });
  const sendBtn = h("button", { class: "btn primary", type: "button" }, "Send");
  const cancelBtn = h("button", { class: "btn", type: "button", hidden: true }, "Stop waiting");
  const explainOut = h("div");
  const explainBtn = h("button", { class: "btn", type: "button" }, icon("sparkles", 16), "Full structured explanation");
  const aiHost = h("div");

  const hist = () => { if (!histories.has(finding.id)) histories.set(finding.id, []); return histories.get(finding.id); };

  async function drawContext() {
    clear(explainOut);
    clear(contextHost).append(h("p", { class: "break" }, finding.message), h("p", { class: "mono small muted break" }, `${finding.file_path}:${finding.line} · ${finding.tool} · `, pill(finding.severity)));
    try {
      const src = await api.get(`/findings/${finding.id}/source`, { signal });
      contextHost.append(codeExcerpt(src.text, src.first_line, src.line));
    } catch (err) {
      if (!isAbort(err)) contextHost.append(h("p", { class: "muted small" }, "Source is no longer available."));
    }
  }

  function drawChat() {
    clear(chatHost);
    const messages = hist();
    if (!messages.length) chatHost.append(h("p", { class: "muted" }, "No questions yet. Pick a suggestion or type your own. Conversations are kept in this page only, not saved."));
    for (const m of messages) {
      chatHost.append(m.role === "user"
        ? h("div", { class: "msg user" }, m.text)
        : h("div", { class: "msg" }, m.text, m.meta ? h("div", { class: "meta" }, m.meta) : null));
    }
    chatHost.scrollTop = chatHost.scrollHeight;
  }

  function drawControls() {
    const ok = aiReady();
    const why = aiUnavailableReason();
    [input, sendBtn, explainBtn].forEach((el) => (el.disabled = !ok || !!pending));
    clear(chipHost).append(...CHIPS.map((c) => h("button", { class: "chip", type: "button", disabled: !ok || !!pending, title: ok ? "" : why, onClick: () => ask(c) }, c)));
    clear(aiHost).append(aiNotice(state.ai), !ok ? h("button", { class: "btn small", type: "button", style: "margin-top:8px", onClick: async () => { await refreshAi(); drawControls(); } }, icon("refresh", 14), "Re-check AI") : null);
  }

  async function ask(question) {
    question = (question || input.value).trim();
    if (!question || pending) return;
    input.value = "";
    hist().push({ role: "user", text: question });
    const target = finding;
    pending = new AbortController();
    hist().push({ role: "ai", text: "Thinking…", meta: "A small local model can take a while on CPU." });
    const slot = hist()[hist().length - 1];
    cancelBtn.hidden = false;
    drawChat();
    drawControls();
    const stopWatching = watchAi((text) => {
      slot.text = text;
      const live = chatHost.lastElementChild; // update in place: redrawing every second would spam screen readers
      if (finding.id === target.id && live && live.firstChild) live.firstChild.textContent = text;
    });
    try {
      const r = await api.post("/ai/ask", { finding_id: target.id, question }, { signal: pending.signal });
      stopWatching();
      slot.text = r.answer.answer;
      slot.meta = `Limitations: ${r.answer.confidence_limitations}\n${r.disclaimer} Model: ${r.model}`;
    } catch (err) {
      slot.text = isAbort(err) ? "Stopped waiting. The local model may still be working in the background, but its answer will be discarded." : `Could not get an answer: ${err.message}`;
      slot.meta = isAbort(err) ? "" : err.code || "";
    } finally {
      stopWatching();
      pending = null;
      cancelBtn.hidden = true;
      if (finding.id === target.id) drawChat();
      drawControls();
    }
  }

  sendBtn.addEventListener("click", () => ask());
  input.addEventListener("keydown", (e) => e.key === "Enter" && ask());
  cancelBtn.addEventListener("click", () => pending && pending.abort());
  explainBtn.addEventListener("click", () => withAiBusy(explainBtn, async () => {
    try { clear(explainOut).append(explanationCard(await api.post("/ai/explain", { finding_id: finding.id }))); }
    catch (err) { toast(err.message, "error", 7000); }
  }).then(drawControls));

  // The rule-based review summary needs no AI, so this screen is useful even when the model is offline.
  const summaryHost = h("section", { class: "card" }, h("h2", {}, "Review summary (rule-based, no AI)"));
  try {
    const rep = await api.get(`/reports/${repo.latest_scan_id}`, { signal });
    const rs = rep.review_summary;
    summaryHost.append(
      h("p", { class: "small muted", style: "margin-top:6px" }, rs.note),
      h("p", { style: "margin-top:8px" }, `Verified results: ${fmtInt(rs.verified_results.length)} · Approved proposals: ${fmtInt(rs.approved_proposals)}`),
      rs.outstanding_concerns.length ? h("ul", { style: "margin:8px 0 0;padding-left:18px" }, ...rs.outstanding_concerns.slice(0, 8).map((c) => h("li", { class: "break" }, typeof c === "string" ? c : `${c.severity ? c.severity + ": " : ""}${c.message || c.rule_id || JSON.stringify(c)}${c.file_path ? ` (${c.file_path}${c.line ? ":" + c.line : ""})` : ""}`))) : h("p", { class: "muted" }, "No outstanding concerns."),
    );
  } catch (err) {
    if (!isAbort(err)) summaryHost.append(errorBanner(err));
  }

  clear(root).append(
    pageHead("AI Review", "Ask a local model about a finding. Answers are unverified suggestions. Only the selected finding's code excerpt is sent, and only to Ollama on this computer."),
    aiHost,
    h("div", { class: "grid two", style: "margin-top:12px" },
      h("section", { class: "card stack" }, h("h2", {}, "Finding"), picker, contextHost, h("div", { class: "row" }, explainBtn, h("button", { class: "btn", type: "button", onClick: () => navigate("findings", { finding: finding.id }) }, "Open in Explorer")), explainOut),
      h("section", { class: "card stack" }, h("h2", {}, "Conversation"), chatHost, chipHost, h("div", { class: "row" }, input, sendBtn, cancelBtn)),
    ),
    h("div", { style: "margin-top:16px" }, summaryHost),
  );
  drawControls();
  drawChat();
  await drawContext();
}
