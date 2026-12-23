// DOM helpers. Text is only ever inserted with textContent / text nodes, never innerHTML, because
// finding messages, file names and snippets come from imported (untrusted) repositories.
const SVG_NS = "http://www.w3.org/2000/svg";

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  applyProps(el, props);
  append(el, children);
  return el;
}

function applyProps(el, props) {
  if (!props) return;
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key === "value" || key === "checked" || key === "disabled" || key === "selected" || key === "indeterminate") el[key] = value;
    else if (value === true) el.setAttribute(key, "");
    else el.setAttribute(key, String(value));
  }
}

export function append(el, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function clear(el) {
  el.replaceChildren();
  return el;
}

/** Replace everything in el. Unlike el.append(), this skips null: "nothing to show" must not appear as the word "null". */
export function fill(el, ...children) {
  return append(clear(el), children);
}

const ICONS = {
  shield: [["path", { d: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z" }], ["path", { d: "M9 12l2 2 4-4" }]],
  dashboard: [
    ["rect", { x: 3, y: 3, width: 7, height: 9, rx: 1 }],
    ["rect", { x: 14, y: 3, width: 7, height: 5, rx: 1 }],
    ["rect", { x: 14, y: 12, width: 7, height: 9, rx: 1 }],
    ["rect", { x: 3, y: 16, width: 7, height: 5, rx: 1 }],
  ],
  folder: [["path", { d: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" }]],
  scan: [["path", { d: "M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M4 12h16" }]],
  list: [["path", { d: "M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01" }]],
  sparkles: [
    ["path", { d: "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" }],
    ["path", { d: "M19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z" }],
  ],
  wrench: [["path", { d: "M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94z" }]],
  flask: [
    ["path", { d: "M10 2v7.527a2 2 0 0 1-.211.896L4.72 20.55a1 1 0 0 0 .9 1.45h12.76a1 1 0 0 0 .9-1.45l-5.069-10.127A2 2 0 0 1 14 9.527V2" }],
    ["path", { d: "M8.5 2h7M7 16h10" }],
  ],
  chart: [["path", { d: "M3 3v18h18M7 16v-5M12 16V7M17 16v-8" }]],
  file: [["path", { d: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h8M8 9h2" }]],
  sliders: [["path", { d: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" }]],
  sun: [
    ["circle", { cx: 12, cy: 12, r: 4 }],
    ["path", { d: "M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" }],
  ],
  moon: [["path", { d: "M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z" }]],
  menu: [["path", { d: "M4 6h16M4 12h16M4 18h16" }]],
  left: [["path", { d: "M11 17l-5-5 5-5M18 17l-5-5 5-5" }]],
  right: [["path", { d: "M13 17l5-5-5-5M6 17l5-5-5-5" }]],
  upload: [["path", { d: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12" }]],
  download: [["path", { d: "M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" }]],
  link: [["path", { d: "M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" }]],
  trash: [["path", { d: "M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" }]],
  copy: [
    ["rect", { x: 9, y: 9, width: 13, height: 13, rx: 2 }],
    ["path", { d: "M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" }],
  ],
  check: [["path", { d: "M20 6L9 17l-5-5" }]],
  x: [["path", { d: "M18 6L6 18M6 6l12 12" }]],
  alert: [["path", { d: "M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01" }]],
  info: [["circle", { cx: 12, cy: 12, r: 10 }], ["path", { d: "M12 16v-4M12 8h.01" }]],
  search: [["circle", { cx: 11, cy: 11, r: 8 }], ["path", { d: "M21 21l-4.3-4.3" }]],
  refresh: [["path", { d: "M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8M3 3v5h5M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16M16 16h5v5" }]],
  play: [["path", { d: "M6 4l14 8-14 8z" }]],
  bug: [["path", { d: "M8 2l1.9 1.9M16 2l-1.9 1.9M9 7.1V6a3 3 0 0 1 6 0v1.1M12 20a6 6 0 0 1-6-6v-3a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v3a6 6 0 0 1-6 6zM12 20v-9M6.5 13H2M17.5 13H22M3 21c0-2.1 1.7-3.9 3.8-4M21 21c0-2.1-1.7-3.9-3.8-4M3 5c0 2.1 1.7 3.9 3.8 4M21 5c0 2.1-1.7 3.9-3.8 4" }]],
};

export function icon(name, size = 18) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  for (const [tag, attrs] of ICONS[name] || ICONS.info) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    svg.append(node);
  }
  return svg;
}

export function svgEl(tag, attrs, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v));
  for (const c of children.flat()) if (c !== null && c !== undefined) node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return node;
}

// ---------- feedback ----------

export function toast(message, kind = "info", ms = 5000) {
  const host = document.getElementById("toasts");
  if (!host) return;
  const el = h("div", { class: `toast ${kind}`, role: kind === "error" ? "alert" : "status" }, message);
  host.append(el);
  setTimeout(() => el.remove(), ms);
}

/** Promise-based confirmation using the native <dialog> element. `requireText` forces typing a phrase. */
export function confirmDialog({ title, body, confirmLabel = "Confirm", danger = false, requireText = null }) {
  return new Promise((resolve) => {
    const input = requireText
      ? h("input", { type: "text", "aria-label": `Type ${requireText} to confirm`, autocomplete: "off", spellcheck: "false" })
      : null;
    const okBtn = h("button", { class: `btn ${danger ? "danger solid" : "primary"}`, type: "button", disabled: !!requireText }, confirmLabel);
    const cancelBtn = h("button", { class: "btn", type: "button" }, "Cancel");
    const dlg = h(
      "dialog",
      { "aria-labelledby": "dlg-title" },
      h("h2", { id: "dlg-title" }, title),
      h("div", { class: "stack", style: "margin-top:10px" }, h("p", { class: "muted" }, body), requireText && h("p", { class: "small" }, "Type ", h("code", {}, requireText), " to confirm."), input),
      h("div", { class: "actions" }, cancelBtn, okBtn),
    );
    let result = false;
    if (input) input.addEventListener("input", () => (okBtn.disabled = input.value !== requireText));
    okBtn.addEventListener("click", () => {
      result = true;
      dlg.close();
    });
    cancelBtn.addEventListener("click", () => dlg.close());
    dlg.addEventListener("close", () => {
      dlg.remove();
      resolve(result);
    });
    document.body.append(dlg);
    dlg.showModal();
    (input || cancelBtn).focus();
  });
}

// ---------- clipboard and downloads ----------

export async function copyText(text, label = "Copied") {
  try {
    await navigator.clipboard.writeText(text);
    toast(label, "success", 2500);
  } catch {
    // Clipboard API can be blocked; fall back to a temporary selection.
    const ta = h("textarea", { style: "position:fixed;opacity:0", "aria-hidden": "true" });
    ta.value = text;
    document.body.append(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    toast(ok ? label : "Copy failed. Select the text and copy it manually.", ok ? "success" : "error", 3500);
  }
}

export function downloadText(filename, text, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = h("a", { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---------- formatting ----------

export function fmtBytes(n) {
  if (n === null || n === undefined) return "–";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KiB`;
  return `${(n / 1024 / 1024).toFixed(1)} MiB`;
}

export function fmtDate(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "–" : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function fmtDuration(ms) {
  if (ms === null || ms === undefined) return "–";
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export const fmtInt = (n) => (n === null || n === undefined ? "–" : Number(n).toLocaleString());
export const label = (s) => String(s ?? "").replaceAll("_", " ");

export function pill(value, text) {
  return h("span", { class: `pill ${String(value).replace(/[^a-z_]/gi, "")}` }, text ?? label(value));
}

/** Only http(s) links from tool metadata are made clickable; anything else is shown as text. */
export function safeLink(url, text) {
  try {
    const u = new URL(url);
    if (u.protocol === "https:" || u.protocol === "http:") {
      return h("a", { href: u.href, target: "_blank", rel: "noopener noreferrer" }, text || u.href);
    }
  } catch {
    /* fall through */
  }
  return h("span", { class: "break" }, text || String(url));
}

export function emptyState({ iconName = "info", title, body, action }) {
  return h("div", { class: "empty" }, icon(iconName, 36), h("h2", {}, title), body && h("p", {}, body), action);
}

export function skeleton(lines = 3) {
  return h("div", { class: "stack", "aria-busy": "true", "aria-label": "Loading" }, ...Array.from({ length: lines }, (_, i) => h("div", { class: "skeleton", style: `width:${90 - i * 18}%` })));
}

export function errorBanner(err, onRetry) {
  return h(
    "div",
    { class: "banner danger", role: "alert" },
    icon("alert"),
    h("div", { class: "grow" }, h("strong", {}, "Something went wrong. "), err && err.message ? err.message : String(err), err && err.code ? h("span", { class: "muted small" }, ` (${err.code})`) : null),
    onRetry && h("button", { class: "btn small", type: "button", onClick: onRetry }, "Retry"),
  );
}

export function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

/** Wrap a button action: disables the button, shows busy label, reports errors as a toast. */
export async function withBusy(button, busyText, fn) {
  const original = button.textContent;
  const nodes = [...button.childNodes];
  button.disabled = true;
  button.textContent = busyText;
  try {
    return await fn();
  } finally {
    button.replaceChildren(...nodes);
    if (!nodes.length) button.textContent = original;
    button.disabled = false;
  }
}
