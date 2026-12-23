import { h, icon, pill, fmtBytes, toast, confirmDialog, clear, errorBanner, withBusy, label } from "../dom.js";
import { api, apiUrl, isAbort } from "../api.js";
import { state, refreshRepos, refreshAi, refreshSystem, aiUnavailableReason } from "../state.js";
import { toggleTheme, currentTheme } from "../app.js";
import { pageHead } from "./common.js";

export async function mount(root, { signal }) {
  let data;
  try { data = await api.get("/settings", { signal }); } catch (err) { if (!isAbort(err)) clear(root).append(pageHead("Settings"), errorBanner(err)); return; }
  const s = data.settings, ro = data.read_only;
  const errHost = h("div");

  const num = (value, min, max, step = 1) => h("input", { type: "number", value, min, max, step });
  const aiEnabled = h("input", { type: "checkbox", checked: s.ai_enabled });
  const model = h("input", { type: "text", value: s.ai_model, pattern: "[A-Za-z0-9._:/\\-]{1,100}", maxlength: 100, list: "installed-models", autocomplete: "off" });
  const modelList = h("datalist", { id: "installed-models" });
  const modelHint = h("div", { class: "row" });
  const timeout = num(s.ai_timeout_s, 1, 1800);
  const ctx = num(s.ai_num_ctx, 512, 32768, 512);
  const maxChars = num(s.ai_max_context_chars, 500, 50000, 500);
  const toolTimeout = num(s.scan_tool_timeout_s, 5, 1800);
  const aiStatusHost = h("div", { class: "stack" });

  function drawAi() {
    const a = state.ai;
    const names = (a && a.installed_models) || [];
    clear(modelList).append(...names.map((n) => h("option", { value: n })));
    clear(modelHint).append(...(names.length ? [h("span", { class: "small muted" }, "Installed:"), ...names.map((n) => h("button", { class: "chip", type: "button", onClick: () => { model.value = n; } }, n))] : []));
    clear(aiStatusHost).append(a
      ? h("div", { class: "stack" }, h("div", { class: "row" }, pill(a.state === "ready" ? "ready" : a.enabled ? "failed" : "info", a.enabled ? a.state : "disabled")), a.detail ? h("p", { class: "small muted break" }, a.detail) : null,
          h("dl", { class: "kv" }, h("dt", {}, "Ollama address"), h("dd", {}, ro.ollama_url), h("dt", {}, "Model"), h("dd", {}, a.model), h("dt", {}, "Installed models"), h("dd", {}, a.installed_models && a.installed_models.length ? a.installed_models.join(", ") : "none found")))
      : h("p", { class: "muted" }, "Unknown."));
  }

  const saveBtn = h("button", { class: "btn primary", type: "button" }, "Save settings");
  saveBtn.addEventListener("click", () => withBusy(saveBtn, "Saving…", async () => {
    clear(errHost);
    try {
      await api.patch("/settings", { ai_enabled: aiEnabled.checked, ai_model: model.value.trim(), ai_timeout_s: Number(timeout.value), ai_num_ctx: Number(ctx.value), ai_max_context_chars: Number(maxChars.value), scan_tool_timeout_s: Number(toolTimeout.value) });
      toast("Settings saved.", "success", 2500);
      await refreshAi();
      drawAi();
    } catch (err) {
      errHost.append(errorBanner(err));
    }
  }));
  const recheck = h("button", { class: "btn", type: "button" }, icon("refresh", 14), "Re-check AI");
  recheck.addEventListener("click", async () => { await refreshAi(); drawAi(); });

  const limits = (obj, fmt = {}) => h("dl", { class: "kv" }, ...Object.entries(obj).flatMap(([k, v]) => [h("dt", {}, label(k)), h("dd", {}, k.includes("bytes") ? fmtBytes(v) : String(v))]));

  const dangerBtn = (text, onClick) => h("button", { class: "btn danger", type: "button", onClick }, icon("trash", 14), text);
  const dataCard = h("section", { class: "card stack" }, h("h2", {}, "Your data"),
    h("p", { class: "small muted break" }, `Stored locally in: ${ro.data_dir}`),
    h("div", { class: "row" },
      h("a", { class: "btn", href: apiUrl("/data/export"), download: "" }, icon("download", 16), "Export all data (JSON)"),
      dangerBtn("Clear scan history", async () => {
        if (!(await confirmDialog({ title: "Clear all scan history?", body: "This deletes every scan, finding, explanation, proposal and test draft. Imported repositories stay.", confirmLabel: "Clear history", danger: true }))) return;
        try { const r = await api.post("/data/clear-scan-history", { confirm: true }); toast(`Deleted ${r.deleted_scans} scans.`, "success"); await refreshRepos(); } catch (err) { toast(err.message, "error"); }
      }),
      dangerBtn("Delete all repositories", async () => {
        if (!(await confirmDialog({ title: "Delete all repositories?", body: "This removes every imported repository and everything recorded about it. Your original files are not touched.", confirmLabel: "Delete everything", danger: true, requireText: "DELETE" }))) return;
        try { const r = await api.post("/data/delete-repositories", { confirm: true }); toast(`Deleted ${r.deleted_repositories} repositories.`, "success"); await refreshRepos(); } catch (err) { toast(err.message, "error"); }
      })));

  const themeBtn = h("button", { class: "btn", type: "button" }, `Theme: ${currentTheme()} (switch)`);
  themeBtn.addEventListener("click", () => { toggleTheme(); themeBtn.textContent = `Theme: ${currentTheme()} (switch)`; });

  clear(root).append(
    pageHead("Settings", `RepoGuardian AI v${ro.version}. Everything here applies to this computer only.`),
    h("div", { class: "grid two" },
      h("section", { class: "card stack" }, h("h2", {}, "Appearance"), themeBtn),
      h("section", { class: "card stack" }, h("h2", {}, "Scanner"),
        h("ul", { class: "checks" }, ...(state.system ? state.system.analyzers : []).map((a) => h("li", {}, h("span", { class: a.available ? "ok" : "no" }, a.available ? "✓" : "✗"), `${a.name}${a.version ? ` v${a.version}` : ""}${a.available ? "" : ` — ${a.detail || "not available"}`}`))),
        h("label", { class: "field" }, "Per-tool timeout (seconds)", toolTimeout),
        h("p", { class: "small muted" }, `Analysis language: ${ro.supported_languages.join(", ")} only. Other files are imported but not analysed. Inline suppressions (noqa/nosec) are ignored.`)),
      h("section", { class: "card stack" }, h("h2", {}, "Local AI (optional)"),
        h("label", { class: "check" }, aiEnabled, "Enable AI features"),
        h("label", { class: "field" }, "Model", model), modelList, modelHint, h("label", { class: "field" }, "Request timeout (seconds)", timeout), h("label", { class: "field" }, "Context window (tokens)", ctx), h("label", { class: "field" }, "Max code characters sent per request", maxChars),
        h("p", { class: "small muted" }, "The Ollama address is fixed by the REPOGUARDIAN_OLLAMA_URL environment variable and must be on this computer. It cannot be changed here, so code can never be redirected to another host."),
        errHost, h("div", { class: "row" }, saveBtn)),
      h("section", { class: "card stack" }, h("h2", {}, "AI status"), aiStatusHost, h("div", { class: "row" }, recheck)),
    ),
    h("div", { class: "grid two", style: "margin-top:16px" },
      h("section", { class: "card stack" }, h("h2", {}, "Import limits (read-only)"), limits(ro.import_limits)),
      h("section", { class: "card stack" }, h("h2", {}, "Scan limits (read-only)"), limits(ro.scan_limits)),
    ),
    h("div", { style: "margin-top:16px" }, dataCard),
  );
  drawAi();
}
