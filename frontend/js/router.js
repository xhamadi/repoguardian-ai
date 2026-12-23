// Hash router helpers: "#/findings?finding=abc&q=x".
export function parseHash(hash = window.location.hash) {
  const raw = hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  return { route: path || "overview", params: new URLSearchParams(query) };
}

export function hashFor(route, params) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  const s = qs.toString();
  return `#/${route}${s ? `?${s}` : ""}`;
}

export function navigate(route, params) {
  const next = hashFor(route, params);
  if (window.location.hash === next) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else window.location.hash = next;
}

/** Replace the query string without adding a history entry or re-rendering. */
export function replaceParams(route, params) {
  history.replaceState(null, "", hashFor(route, params));
}
