import { h, icon, emptyState, skeleton, clear } from "../dom.js";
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

export const loading = () => h("div", { class: "card" }, skeleton(4));

export const aiNotice = (ai) =>
  !ai || (ai.enabled && ai.state === "ready")
    ? null
    : h("div", { class: "banner warn", role: "note" }, icon("info"), h("div", {}, h("strong", {}, "Local AI is not available. "), (ai && ai.detail) || "AI features are turned off.", " Scanning, review, manual fixes and reports still work without it."));

export { state };
