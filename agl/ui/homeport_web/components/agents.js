// Agents screen: each coding app, whether it goes through Homeport, and when it last asked.
// Layer: components. Imports only ../ui/dom.js.
import { el, button, readingText, redraw } from "../ui/dom.js";

const state = { key: "" };
let port = null;
let box = null;
let record = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  port = el("p", "muted");
  box = el("div", "cards");
  const label = el("label", "record");
  record = el("input");
  record.setAttribute("type", "checkbox");
  record.setAttribute("data-record", "");
  label.append(record, el("span", "", "Keep what my coding apps send, so I can read it"));
  const note = el("p", "muted", "Off unless you turn it on. It holds prompts and file contents in memory only, "
    + "the last 20 requests, until Homeport stops. Home Chat requests are always readable.");
  root.append(el("h2", "", "Coding apps"), port, label, note, box);
}

export function update(view) {
  if (!box || !view.screens) return;
  const agents = view.screens.agents;
  if (document.activeElement !== record) record.checked = Boolean(agents.record_text);
  redraw(state, agents, () => {
    port.textContent = "Pass-through port: " + readingText(agents.passthrough);
    box.textContent = "";
    if (!agents.list.length) box.append(el("p", "muted", "No coding app is set up for a local model yet."));
    for (const agent of agents.list) {
      const card = el("div", "card");
      card.append(el("b", "", agent.name), el("p", "", agent.through_text),
        el("p", "muted", "Last request: " + readingText(agent.last_request)));
      if (agent.connect_cmd) card.append(button("Connect it", agent.connect_cmd));
      box.append(card);
    }
  });
}
