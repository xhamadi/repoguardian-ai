import { h, icon, clear, errorBanner, emptyState, toast } from "./dom.js";
import { state, subscribe, refreshRepos, refreshSystem, refreshAi, selectRepo, currentRepo, prefs, aiReady } from "./state.js";
import { parseHash, navigate, hashFor } from "./router.js";
import { isAbort } from "./api.js";

const ROUTES = [
  { path: "overview", title: "Overview", icon: "dashboard", load: () => import("./views/overview.js") },
  { path: "repositories", title: "Repositories", icon: "folder", load: () => import("./views/repositories.js") },
  { path: "scan", title: "New Scan", icon: "scan", load: () => import("./views/scan.js") },
  { path: "findings", title: "Findings Explorer", icon: "list", load: () => import("./views/findings.js") },
  { path: "ai-review", title: "AI Review", icon: "sparkles", load: () => import("./views/ai-review.js") },
  { path: "fix-studio", title: "Fix Studio", icon: "wrench", load: () => import("./views/fix-studio.js") },
  { path: "tests", title: "Test Assistant", icon: "flask", load: () => import("./views/tests.js") },
  { path: "analytics", title: "Analytics", icon: "chart", load: () => import("./views/analytics.js") },
  { path: "reports", title: "Reports", icon: "file", load: () => import("./views/reports.js") },
  { path: "settings", title: "Settings", icon: "sliders", load: () => import("./views/settings.js") },
];

let controller = null;
let navToken = 0;
let renderedRepoId = null;
const els = {};

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  prefs.set("theme", theme);
}
export const currentTheme = () => document.documentElement.getAttribute("data-theme") || "dark";
export function toggleTheme() {
  applyTheme(currentTheme() === "dark" ? "light" : "dark");
  renderChrome();
}

function buildShell() {
  const app = document.getElementById("app");
  const collapsed = prefs.get("sidebarCollapsed") === true;

  els.shell = h("div", { class: `shell${collapsed ? " collapsed" : ""}` });
  els.nav = h("nav", { class: "nav", "aria-label": "Primary" });
  els.brand = h("div", { class: "brand" }, icon("shield", 26), h("div", { class: "label" }, "RepoGuardian AI", h("span", { class: "tag" }, "Local-first code review")));
  els.collapseBtn = h("button", { class: "btn ghost small collapse-btn", type: "button", "aria-label": "Collapse sidebar", onClick: toggleSidebar }, icon("left", 16), h("span", { class: "label" }, "Collapse"));
  els.footAi = h("div", { class: "row" });
  els.footVer = h("div", { class: "foot-text" });
  const sidebar = h("aside", { class: "sidebar", id: "sidebar" }, els.brand, els.nav, h("div", { class: "sidebar-foot" }, els.footAi, els.footVer, els.collapseBtn));

  els.crumbs = h("div", { class: "crumbs", "aria-label": "Breadcrumb" });
  els.repoSelect = h("select", { "aria-label": "Active repository", onChange: (e) => selectRepo(e.target.value || null) });
  els.search = h("input", { type: "search", placeholder: "Search findings…", "aria-label": "Search findings", class: "hide-sm", style: "width:200px" });
  const searchForm = h("form", { class: "row", onSubmit: (e) => {
    e.preventDefault();
    navigate("findings", { q: els.search.value.trim() });
  } }, els.search);
  els.scanChip = h("span", { class: "status-chip", id: "scan-chip" });
  els.aiChip = h("button", { class: "status-chip", type: "button", title: "Re-check local AI status", onClick: async () => {
    await refreshAi();
    toast(aiReady() ? "Local AI is ready." : state.ai && state.ai.detail ? state.ai.detail : "Local AI is not available.", aiReady() ? "success" : "info", 4500);
  } });
  els.themeBtn = h("button", { class: "btn icon ghost", type: "button", onClick: toggleTheme });
  els.menuBtn = h("button", { class: "btn icon ghost menu-btn", type: "button", "aria-label": "Open navigation", "aria-controls": "sidebar", onClick: () => els.shell.classList.toggle("drawer-open") }, icon("menu"));
  const topbar = h("header", { class: "topbar" }, els.menuBtn, els.crumbs, h("span", { class: "spacer" }), els.repoSelect, searchForm, h("button", { class: "btn primary small", type: "button", onClick: () => navigate("scan") }, icon("play", 14), "New scan"), els.scanChip, els.aiChip, els.themeBtn);
  els.main = h("main", { id: "main", tabindex: "-1" });
  els.shell.append(sidebar, h("div", { class: "scrim", onClick: () => els.shell.classList.remove("drawer-open") }), h("div", { class: "main-col" }, topbar, els.main));
  clear(app).append(els.shell);
  els.nav.addEventListener("click", () => els.shell.classList.remove("drawer-open"));
}

function toggleSidebar() {
  const collapsed = els.shell.classList.toggle("collapsed");
  prefs.set("sidebarCollapsed", collapsed);
  els.collapseBtn.setAttribute("aria-label", collapsed ? "Expand sidebar" : "Collapse sidebar");
}

function aiLabel() {
  const ai = state.ai;
  if (!ai) return { cls: "", text: "AI: checking…" };
  if (!ai.enabled) return { cls: "warn", text: "AI: off" };
  if (ai.state === "ready") return { cls: "ready", text: `AI: ready` };
  if (ai.state === "model_missing") return { cls: "warn", text: "AI: model missing" };
  return { cls: "bad", text: "AI: unavailable" };
}

export function renderChrome() {
  const { route } = parseHash();
  const active = ROUTES.find((r) => r.path === route) || ROUTES[0];

  clear(els.nav).append(
    ...ROUTES.map((r) =>
      h("a", { href: hashFor(r.path), "aria-current": r.path === active.path ? "page" : null, title: r.title }, icon(r.icon), h("span", { class: "label" }, r.title)),
    ),
  );
  clear(els.crumbs).append(h("span", {}, "RepoGuardian"), h("span", {}, active.title));

  const repo = currentRepo();
  clear(els.repoSelect).append(
    state.repos.length ? null : h("option", { value: "" }, "No repositories"),
    ...state.repos.map((r) => h("option", { value: r.id, selected: r.id === state.repoId }, r.name)),
  );
  els.repoSelect.disabled = !state.repos.length;
  els.repoSelect.value = state.repoId || "";

  const ai = aiLabel();
  clear(els.aiChip).append(h("span", { class: `ai-dot ${ai.cls}` }), ai.text);
  clear(els.footAi).append(h("span", { class: `ai-dot ${ai.cls}` }), h("span", { class: "foot-text" }, ai.text));
  els.footVer.textContent = `v${state.system ? state.system.version || "" : ""}`.replace(/^v$/, "");

  els.scanChip.className = `status-chip${state.scanRunning ? " running" : ""}`;
  els.scanChip.textContent = state.scanRunning ? "Scan running…" : repo && repo.latest_finding_count !== null && repo.latest_finding_count !== undefined ? `${repo.latest_finding_count} findings` : "No scan yet";

  const dark = currentTheme() === "dark";
  els.themeBtn.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
  els.themeBtn.title = dark ? "Switch to light theme" : "Switch to dark theme";
  clear(els.themeBtn).append(icon(dark ? "sun" : "moon"));
  document.title = `${active.title} · RepoGuardian AI`;
}

async function renderRoute() {
  const token = ++navToken;
  renderedRepoId = state.repoId;
  if (controller) controller.abort();
  controller = new AbortController();
  const { route, params } = parseHash();
  const def = ROUTES.find((r) => r.path === route);
  renderChrome();
  if (!def) {
    clear(els.main).append(emptyState({ iconName: "info", title: "Page not found", body: `There is no page called "${route}".`, action: h("a", { class: "btn primary", href: "#/overview" }, "Go to Overview") }));
    return;
  }
  const root = h("div", { class: "view" });
  clear(els.main).append(root);
  window.scrollTo({ top: 0 });
  try {
    const mod = await def.load();
    if (token !== navToken) return;
    await mod.mount(root, { params, signal: controller.signal, alive: () => token === navToken });
  } catch (err) {
    if (isAbort(err) || token !== navToken) return;
    console.error(err);
    clear(root).append(errorBanner(err, () => renderRoute()));
  }
}

async function boot() {
  buildShell();
  subscribe(() => {
    renderChrome();
    // Views are scoped to the active repository, so switching it re-renders the current page.
    if (state.repoId !== renderedRepoId) renderRoute();
  });
  window.addEventListener("hashchange", renderRoute);
  window.addEventListener("focus", () => {
    if (state.ai && state.ai.state !== "ready") refreshAi();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") els.shell.classList.remove("drawer-open");
  });
  if (!window.location.hash) history.replaceState(null, "", "#/overview");
  await Promise.all([refreshRepos(), refreshSystem()]);
  if (state.backendError && state.backendError.code === "network_error") {
    clear(els.main).append(
      emptyState({
        iconName: "alert",
        title: "The backend is not running",
        body: "RepoGuardian's local API did not answer. Start it with scripts\\start-backend.ps1 (or `python -m repoguardian.cli serve`) and reload this page.",
        action: h("button", { class: "btn primary", type: "button", onClick: () => window.location.reload() }, "Reload"),
      }),
    );
    return;
  }
  renderRoute();
}

boot();
