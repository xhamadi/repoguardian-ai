import { h, icon, emptyState, skeleton, clear, fmtInt, withBusy } from "../dom.js";
import { api } from "../api.js";
import { state, currentRepo } from "../state.js";
import { navigate } from "../router.js";

export function pageHead(title, description, ...actions) {
  return h("div", { class: "page-head" }, h("div", {}, h("h1", {}, title), description && h("p", {}, description)), actions.length ? h("div", { class: "row" }, ...actions) : null);
}

/** Returns the active repository, or renders an onboarding empty state and returns null. */
export function requireRepo(root, title, description) {
  const repo = currentRepo();
  if (repo) return repo;
  clear(root).append(
    pageHead(title, description),
    h("div", { class: "card" }, emptyState({
      iconName: "folder",
      title: "Import a repository first",
      body: "RepoGuardian analyses Python code from a ZIP file or a public GitHub repository. Nothing is uploaded anywhere: files stay on this computer.",
      action: h("button", { class: "btn primary", type: "button", onClick: () => navigate("repositories") }, icon("upload", 16), "Import repository"),
    })),
  );
  return null;
}

export function noScanState(root, title, description, repo) {
  clear(root).append(
    pageHead(title, description),
    h("div", { class: "card" }, emptyState({
      iconName: "scan",
      title: `${repo.name} has not been scanned yet`,
      body: "Run a scan to see findings here.",
      action: h("button", { class: "btn primary", type: "button", onClick: () => navigate("scan") }, icon("play", 16), "Run a scan"),
    })),
  );
}

/**
 * Reports progress of a running AI request about once a second until the returned function is called.
 * Loading a model can take minutes, so say which phase it is instead of looking stuck.
 */
export function watchAi(onText) {
  const start = Date.now();
  let loaded = null;
  let checking = false;
  const draw = () => {
    // Ollama was seen to list a new model only after its first answer, so "not listed" can mean either phase.
    const phase = loaded === false ? "Loading the model, then answering" : loaded ? "Model is answering" : "Waiting for the model";
    onText(`${phase}… ${Math.round((Date.now() - start) / 1000)} s`);
  };
  const check = async () => {
    if (checking) return;
    checking = true;
    try { loaded = (await api.get("/ai/status")).model_loaded ?? null; } catch { loaded = null; } finally { checking = false; }
  };
  draw();
  check();
  const tick = setInterval(draw, 1000);
  const poll = setInterval(check, 5000);
  return () => { clearInterval(tick); clearInterval(poll); };
}

/** withBusy for buttons that start an AI request: the label shows the phase and the elapsed time. */
export const withAiBusy = (button, fn) => withBusy(button, "Waiting for the model…", async () => {
  const stop = watchAi((text) => { button.textContent = text; });
  try { return await fn(); } finally { stop(); }
});

/** "5 of 6" for an analyzer, or a dash when it did not run. */
export const coverageText = (a, total) => (a.files_analyzed === null || a.files_analyzed === undefined ? "–" : `${fmtInt(a.files_analyzed)} of ${fmtInt(total)}`);

/** Warning that lists files an analyzer could not read, or null when nothing was missed. */
export function missedFilesBanner(analyzers) {
  const missed = analyzers.filter((a) => a.files_missed);
  if (!missed.length) return null;
  return h("div", { class: "banner warn", role: "note" }, icon("alert"), h("div", { class: "stack" },
    h("strong", {}, "Some Python files were not fully analysed."),
    ...missed.map((a) => h("div", { class: "small break" }, `${a.tool}: ${fmtInt(a.files_missed)} file(s) not analysed: ${(a.missed_examples || []).join(", ")}${a.files_missed > (a.missed_examples || []).length ? ", …" : ""}`))));
}

export const loading = () => h("div", { class: "card" }, skeleton(4));

export const aiNotice = (ai) =>
  !ai || (ai.enabled && ai.state === "ready")
    ? null
    : h("div", { class: "banner warn", role: "note" }, icon("info"), h("div", {}, h("strong", {}, "Local AI is not available. "), (ai && ai.detail) || "AI features are turned off.", " Scanning, review, manual fixes and reports still work without it."));

export { state };
