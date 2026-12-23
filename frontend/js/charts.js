// Dependency-free charts. Everything is built from real API data; empty data renders an empty state.
import { h, svgEl, fmtInt, label, emptyState } from "./dom.js";

export const SEVERITY_TONE = { high: "var(--danger)", medium: "var(--warning)", low: "var(--accent-2)", info: "var(--muted)" };

/** Horizontal bar list. rows: [{key, count}] */
export function barList(rows, { tone = "var(--accent)", toneFor, max, empty = "No data", format = label, onSelect } = {}) {
  if (!rows || !rows.length) return h("p", { class: "muted" }, empty);
  const top = max ?? Math.max(...rows.map((r) => r.count), 1);
  const list = h("div", { class: "bars", role: "list" });
  for (const row of rows) {
    const fill = h("div", { class: "bar-fill", style: `--tone:${(toneFor && toneFor(row.key)) || tone}` });
    const name = onSelect
      ? h("button", { class: "btn ghost small name", type: "button", title: row.key, onClick: () => onSelect(row.key), style: "justify-content:flex-start;padding:0 4px;border:0" }, format(row.key))
      : h("span", { class: "name", title: row.key }, format(row.key));
    list.append(h("div", { class: "bar-row", role: "listitem" }, name, h("div", { class: "bar-track", "aria-hidden": "true" }, fill), h("span", { class: "val" }, fmtInt(row.count))));
    // Width is applied after insertion so the CSS transition animates it.
    requestAnimationFrame(() => (fill.style.width = `${Math.max(2, Math.round((row.count / top) * 100))}%`));
  }
  return list;
}

/** Simple line chart of finding counts per scan. points: [{label, value}] (needs >= 2). */
export function lineChart(points, { tone = "var(--accent)", yLabel = "Findings" } = {}) {
  if (!points || points.length < 2) {
    return emptyState({ iconName: "chart", title: "Not enough scans for a trend", body: "A trend line needs at least two scans in the selected range." });
  }
  const W = 640, H = 220, pad = { l: 44, r: 16, t: 14, b: 34 };
  const maxV = Math.max(...points.map((p) => p.value), 1);
  const niceMax = Math.ceil(maxV / 5) * 5 || 5;
  const x = (i) => pad.l + (i * (W - pad.l - pad.r)) / (points.length - 1);
  const y = (v) => pad.t + (1 - v / niceMax) * (H - pad.t - pad.b);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, class: "chart-svg", role: "img", "aria-label": `${yLabel} per scan, ${points.length} scans` });
  svg.style.setProperty("--tone", tone);
  for (let i = 0; i <= 4; i++) {
    const v = (niceMax * i) / 4;
    svg.append(svgEl("line", { class: "grid-line", x1: pad.l, x2: W - pad.r, y1: y(v), y2: y(v) }), svgEl("text", { x: pad.l - 8, y: y(v) + 4, "text-anchor": "end" }, Math.round(v)));
  }
  svg.append(svgEl("polyline", { class: "line", points: points.map((p, i) => `${x(i)},${y(p.value)}`).join(",") }));
  const step = Math.ceil(points.length / 6);
  points.forEach((p, i) => {
    svg.append(svgEl("circle", { class: "dot", cx: x(i), cy: y(p.value), r: 4 }, svgEl("title", {}, `${p.label}: ${p.value}`)));
    if (i % step === 0 || i === points.length - 1) svg.append(svgEl("text", { x: x(i), y: H - 10, "text-anchor": "middle" }, p.label));
  });
  return svg;
}

/** Colour-keyed legend for a severity bar list. */
export function severityLegend() {
  return h("div", { class: "legend" }, ...Object.entries(SEVERITY_TONE).filter(([k]) => k !== "info").map(([k, v]) => h("span", { style: `--tone:${v}` }, h("i"), k)));
}
