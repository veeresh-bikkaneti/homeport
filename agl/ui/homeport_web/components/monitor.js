// Monitor screen: health checks and the recent requests, newest first.
// Layer: components. Imports only ../ui/dom.js.
import { el, readingText, redraw } from "../ui/dom.js";

const COLUMNS = [["prompt_tokens", "Prompt"], ["answer_tokens", "Answer"], ["speed", "Speed"], ["total", "Time"]];
const state = { key: "" };
let checks = null;
let table = null;
let detail = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  checks = el("ul", "checks");
  table = el("div", "scroll");
  detail = el("section", "detail");
  detail.setAttribute("aria-label", "What was sent");
  detail.hidden = true;
  root.append(el("h2", "", "Health checks"), checks, el("h2", "", "Recent requests"), table, detail);
}

// The panel sits outside the table, so a new request does not wipe what you are reading.
export function showDetail(title, text) {
  if (!detail) return;
  detail.textContent = "";
  const close = el("button", "act", "Close");
  close.setAttribute("type", "button");
  close.setAttribute("data-close-detail", "");
  detail.append(el("h2", "", title), close, el("pre", "exact", text));
  detail.hidden = false;
  detail.scrollIntoView({ block: "nearest" });
}

export function clearDetail() {
  if (!detail) return;
  detail.textContent = "";
  detail.hidden = true;
}

function look(label, attribute, id) {
  const button = el("button", "act", label);
  button.setAttribute("type", "button");
  button.setAttribute(attribute, id);
  return button;
}

function rowOf(cells, tag) {
  const tr = el("tr");
  for (const text of cells) tr.append(el(tag, "", text));
  return tr;
}

export function update(view) {
  if (!checks || !view.screens) return;
  const monitor = view.screens.monitor;
  redraw(state, monitor, () => {
    checks.textContent = "";
    for (const check of monitor.health) {
      const item = el("li", "check");
      item.setAttribute("data-level", check.level);
      item.append(el("b", "", check.level === "ok" ? "OK" : check.level === "unknown" ? "?" : "Look"),
        el("span", "", check.text));
      checks.append(item);
    }
    table.textContent = "";
    if (!monitor.requests.length) {
      table.append(el("p", "muted", "No requests yet. Ask something in Chat and it shows up here."));
      return;
    }
    const grid = el("table", "requests");
    grid.append(rowOf(["At", "From", "Result", "Model", ...COLUMNS.map((c) => c[1]), "What was sent"], "th"));
    for (const row of monitor.requests) {
      const result = row.status === "Done" ? "Done" : readingText(row.error);
      const line = rowOf([row.at, row.from, result, readingText(row.model),
        ...COLUMNS.map((c) => readingText(row[c[0]]))], "td");
      const more = el("td");
      if (row.has_exact) more.append(look("Show everything", "data-exact", row.id));
      if (row.has_error_text) more.append(look("Real error", "data-error", row.id));
      line.append(more);
      grid.append(line);
    }
    table.append(grid);
  });
}
