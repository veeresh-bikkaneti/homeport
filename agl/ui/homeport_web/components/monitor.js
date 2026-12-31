// Monitor screen: health checks and the recent requests, newest first.
// Layer: components. Imports only ../ui/dom.js.
import { el, readingText, redraw } from "../ui/dom.js";

const COLUMNS = [["prompt_tokens", "Prompt"], ["answer_tokens", "Answer"], ["speed", "Speed"], ["total", "Time"]];
const state = { key: "" };
let checks = null;
let table = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  checks = el("ul", "checks");
  table = el("div", "scroll");
  root.append(el("h2", "", "Health checks"), checks, el("h2", "", "Recent requests"), table);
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
    grid.append(rowOf(["At", "From", "Result", "Model", ...COLUMNS.map((c) => c[1])], "th"));
    for (const row of monitor.requests) {
      const result = row.status === "Done" ? "Done" : readingText(row.error);
      grid.append(rowOf([row.at, row.from, result, readingText(row.model),
        ...COLUMNS.map((c) => readingText(row[c[0]]))], "td"));
    }
    table.append(grid);
  });
}
