// Log: what Homeport did, newest first. The events come from the view; nothing is written here.
// Layer: components. Imports only ../ui/dom.js.
import { el, redraw } from "../ui/dom.js";

const state = { key: "" };
let list = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  const panel = el("section", "card");
  panel.append(el("h2", "", "Log"), el("p", "muted", "What Homeport did, newest first."));
  list = el("ol", "events");
  panel.append(list);
  root.append(panel);
}

export function update(view) {
  if (!list || !view.screens || !view.screens.log) return;
  const events = view.screens.log.events || [];
  redraw(state, events, () => {
    list.textContent = "";
    if (!events.length) list.append(el("li", "muted", "Nothing logged yet."));
    for (const event of events) {
      const item = el("li", "event");
      item.setAttribute("data-level", event.level || "");
      const when = event.at ? new Date(event.at).toLocaleTimeString() : "";
      item.append(el("time", "muted num", when), el("b", "", event.level || ""), el("span", "", event.text || ""));
      list.append(item);
    }
  });
}
