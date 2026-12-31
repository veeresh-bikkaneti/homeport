// The story in plain sentences: what the island is showing, and what you can do about it.
// Layer: components. Imports only ../ui/dom.js.
import { el, button } from "../ui/dom.js";

let list = null;

export function mount(root) {
  root.textContent = "";
  list = el("ol", "story");
  root.append(list);
}

export function update(view) {
  if (!list) return;
  list.textContent = "";
  for (const line of view.lines || []) {
    const item = el("li", "line");
    item.setAttribute("data-tone", line.tone || "muted");
    item.append(el("p", "line-plain", line.plain || ""), el("p", "line-raw", line.raw || ""));
    if (line.action) item.append(button(line.action.label || "", line.action.cmd || ""));
    list.append(item);
  }
}
