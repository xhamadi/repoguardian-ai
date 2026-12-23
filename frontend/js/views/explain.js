import { h, icon, fmtDate } from "../dom.js";

const section = (title, text) => h("div", {}, h("h3", {}, title), h("p", { style: "white-space:pre-wrap;margin-top:4px", class: "break" }, text));

/** Renders an /ai/explain response. All text is model output and is shown as plain text. */
export function explanationCard(view) {
  const e = view.explanation;
  return h("div", { class: "stack" },
    h("div", { class: "banner warn" }, icon("alert"), view.disclaimer || "AI-generated and unverified."),
    section("Explanation", e.explanation),
    section("Potential impact", e.potential_impact),
    section("Suggested remediation", e.suggested_remediation),
    section("Confidence and limitations", e.confidence_limitations),
    h("p", { class: "small muted" }, `Model: ${view.model} · ${fmtDate(view.created_at)}`));
}

/** Numbered code excerpt; the line at `hitLine` is highlighted. */
export function codeExcerpt(text, firstLine, hitLine) {
  const lines = String(text).replace(/\n$/, "").split("\n");
  return h("pre", { class: "code", tabindex: "0", "aria-label": "Source excerpt" }, ...lines.map((l, i) => {
    const no = firstLine + i;
    return h("div", { class: `code-line${no === hitLine ? " hit" : ""}` }, h("span", { class: "ln" }, no), h("code", {}, l || " "));
  }));
}
