// Small shared store: the repository list, the selected repository, system/AI status.
import { api, isAbort } from "./api.js";

const listeners = new Set();

export const state = {
  repos: [],
  reposLoaded: false,
  repoId: null,
  system: null,
  ai: null,
  backendError: null,
  scanRunning: false,
};

function store(key, value) {
  try {
    if (value === undefined) return JSON.parse(localStorage.getItem(key));
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage unavailable: everything still works, preferences just don't persist */
  }
  return null;
}
export const prefs = { get: (k) => store(`rg.${k}`), set: (k, v) => store(`rg.${k}`, v) };

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
export function notify() {
  for (const fn of listeners) fn(state);
}

export const currentRepo = () => state.repos.find((r) => r.id === state.repoId) || null;

export async function refreshRepos() {
  try {
    const { items } = await api.get("/repositories");
    state.repos = items;
    state.reposLoaded = true;
    state.backendError = null;
    if (!items.some((r) => r.id === state.repoId)) {
      const saved = prefs.get("repoId");
      state.repoId = items.some((r) => r.id === saved) ? saved : items.length ? items[0].id : null;
    }
  } catch (err) {
    if (!isAbort(err)) state.backendError = err;
  }
  notify();
  return state.repos;
}

export function selectRepo(id) {
  state.repoId = id;
  prefs.set("repoId", id);
  notify();
}

export async function refreshSystem() {
  try {
    state.system = await api.get("/system/status");
    state.ai = state.system.ai;
  } catch (err) {
    if (!isAbort(err)) state.backendError = err;
  }
  notify();
}

export async function refreshAi() {
  try {
    state.ai = await api.get("/ai/status");
  } catch (err) {
    if (!isAbort(err)) state.backendError = err;
  }
  notify();
  return state.ai;
}

export const aiReady = () => !!(state.ai && state.ai.enabled && state.ai.state === "ready");

export function aiUnavailableReason() {
  const ai = state.ai;
  if (!ai) return "AI status is unknown.";
  if (!ai.enabled) return "AI features are turned off in Settings.";
  if (ai.state === "ready") return "";
  return ai.detail || "The local AI model is not available.";
}
