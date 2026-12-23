// Renders a unified diff (as produced by the backend) in unified or side-by-side form.
import { h } from "./dom.js";

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

/** Parse unified diff text into rows: {type: hunk|ctx|add|del, oldNo, newNo, text}. */
export function parseUnified(diffText) {
  const rows = [];
  let oldNo = 0, newNo = 0, inHunk = false;
  for (const line of String(diffText || "").split("\n")) {
    if (!inHunk && (line.startsWith("--- ") || line.startsWith("+++ ") || line === "")) continue;
    const m = HUNK.exec(line);
    if (m) {
      oldNo = Number(m[1]);
      newNo = Number(m[2]);
      inHunk = true;
      rows.push({ type: "hunk", text: line });
    } else if (!inHunk) {
      continue;
    } else if (line.startsWith("+")) {
      rows.push({ type: "add", newNo: newNo++, text: line.slice(1) });
    } else if (line.startsWith("-")) {
      rows.push({ type: "del", oldNo: oldNo++, text: line.slice(1) });
    } else if (line.startsWith("\\")) {
      rows.push({ type: "note", text: line });
    } else if (line.startsWith(" ")) {
      rows.push({ type: "ctx", oldNo: oldNo++, newNo: newNo++, text: line.slice(1) });
    }
  }
  return rows;
}

export function diffStats(diffText) {
  const rows = parseUnified(diffText);
  return { added: rows.filter((r) => r.type === "add").length, removed: rows.filter((r) => r.type === "del").length };
}

function unified(rows) {
  const table = h("table", { class: "diff", "aria-label": "Unified diff" });
  const body = h("tbody");
  for (const r of rows) {
    if (r.type === "hunk") {
      body.append(h("tr", { class: "hunk" }, h("td", { colspan: 4 }, r.text)));
    } else if (r.type === "note") {
      body.append(h("tr", { class: "hunk" }, h("td", { colspan: 4 }, r.text)));
    } else {
      const sign = r.type === "add" ? "+" : r.type === "del" ? "-" : " ";
      body.append(h("tr", { class: r.type === "ctx" ? "" : r.type }, h("td", { class: "ln" }, r.oldNo ?? ""), h("td", { class: "ln" }, r.newNo ?? ""), h("td", { class: "sign" }, sign), h("td", {}, r.text)));
    }
  }
  table.append(body);
  return table;
}

function split(rows) {
  // Pair runs of deletions with the additions that follow them.
  const pairs = [];
  for (let i = 0; i < rows.length; ) {
    const r = rows[i];
    if (r.type === "hunk" || r.type === "note") {
      pairs.push({ hunk: r.text });
      i++;
    } else if (r.type === "ctx") {
      pairs.push({ l: r, r });
      i++;
    } else {
      const dels = [], adds = [];
      while (i < rows.length && rows[i].type === "del") dels.push(rows[i++]);
      while (i < rows.length && rows[i].type === "add") adds.push(rows[i++]);
      for (let k = 0; k < Math.max(dels.length, adds.length); k++) pairs.push({ l: dels[k] || null, r: adds[k] || null });
    }
  }
  const table = h("table", { class: "diff split", "aria-label": "Side-by-side diff" });
  const body = h("tbody");
  for (const p of pairs) {
    if (p.hunk !== undefined) {
      body.append(h("tr", { class: "hunk" }, h("td", { colspan: 4 }, p.hunk)));
      continue;
    }
    const lc = p.l && p.l.type === "del" ? "del" : "";
    const rc = p.r && p.r.type === "add" ? "add" : "";
    body.append(
      h(
        "tr",
        {},
        h("td", { class: `ln ${lc}` }, p.l ? p.l.oldNo : ""),
        h("td", { class: `side ${lc}`, style: lc ? "background:var(--del-bg)" : null }, p.l ? p.l.text : ""),
        h("td", { class: `ln ${rc}` }, p.r ? p.r.newNo : ""),
        h("td", { class: `side ${rc}`, style: rc ? "background:var(--add-bg)" : null }, p.r ? p.r.text : ""),
      ),
    );
  }
  table.append(body);
  return table;
}

/** Returns a container with a unified/side-by-side toggle. */
export function diffViewer(diffText, { initial = "unified" } = {}) {
  const rows = parseUnified(diffText);
  const view = h("div", { class: "diff-wrap" });
  const wrap = h("div", { class: "stack" });
  let mode = initial;
  const btnU = h("button", { type: "button", "aria-pressed": "true" }, "Unified");
  const btnS = h("button", { type: "button", "aria-pressed": "false" }, "Side by side");
  const draw = () => {
    btnU.setAttribute("aria-pressed", String(mode === "unified"));
    btnS.setAttribute("aria-pressed", String(mode === "split"));
    view.replaceChildren(rows.length ? (mode === "unified" ? unified(rows) : split(rows)) : h("p", { class: "muted", style: "padding:12px" }, "No differences."));
  };
  btnU.addEventListener("click", () => ((mode = "unified"), draw()));
  btnS.addEventListener("click", () => ((mode = "split"), draw()));
  const { added, removed } = diffStats(diffText);
  wrap.append(h("div", { class: "row between" }, h("div", { class: "seg", role: "group", "aria-label": "Diff layout" }, btnU, btnS), h("span", { class: "small muted" }, `+${added} −${removed} lines`)), view);
  draw();
  return wrap;
}
