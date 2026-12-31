// Agents: where a request goes (left to right), then each coding app and whether it goes through Homeport.
// Missing readings say "Not reported" and why. Layer: components. Imports only ../ui/dom.js.
import { el, button, readingText, redraw, numberOf, words } from "../ui/dom.js";

const state = { key: "" };
let stepsBox = null;
let port = null;
let box = null;
let record = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  const route = el("section", "card");
  route.append(el("h2", "", "Where a request goes"), el("p", "muted", "Your message travels left to right, then the answer comes back."));
  stepsBox = el("ol", "route");
  route.append(stepsBox);
  const apps = el("section", "card");
  apps.append(el("h2", "", "Agents"),
    el("p", "muted", "Coding apps set up for a local model. An app that skips the pass-through will not show in Monitor."));
  port = el("p", "muted");
  const label = el("label", "record");
  record = el("input");
  record.setAttribute("type", "checkbox");
  record.setAttribute("data-record", "");
  label.append(record, el("span", "", "Keep what my coding apps send, so I can read it"));
  const note = el("p", "muted", "Off unless you turn it on. It holds prompts and file contents in memory only, "
    + "the last 20 requests, until Homeport stops. Home Chat requests are always readable.");
  box = el("div", "app-list");
  apps.append(port, box, label, note);
  root.append(route, apps);
}

function step(name, lines) {
  const item = el("li", "step");
  item.append(el("b", "", name));
  for (const line of lines) item.append(el("p", line.muted ? "muted" : "", line.text));
  return item;
}

function renderRoute(view) {
  const live = view.live || {};
  const agents = view.screens.agents;
  const apps = agents.list || [];
  const header = view.header || {};
  const modelName = header.model && header.model.value ? header.model.value : "Not reported";
  const gpu = numberOf(live.gpu_load);
  const steps = [
    step("Agents", apps.length
      ? [{ text: `${apps.length} set up` }]
      : [{ text: "Not reported", muted: true }, { text: "No coding app is set up for a local model yet.", muted: true }]),
    step("Pass-through", [{ text: "Port " + readingText(agents.passthrough) }]),
    step("Ollama", [{ text: header.status_line || "Not reported", muted: !header.status_line }]),
    step(modelName, [{ text: gpu === null ? "Not reported" : `${gpu}% on the card`, muted: gpu === null }]),
    step("Graphics card", [{ text: readingText(live.gpu_temp) + " · " + readingText(live.gpu_load) }]),
  ];
  stepsBox.textContent = "";
  stepsBox.append(...steps);
}

export function update(view) {
  if (!box || !view.screens) return;
  const agents = view.screens.agents;
  if (document.activeElement !== record) record.checked = Boolean(agents.record_text);
  renderRoute(view);
  redraw(state, agents, () => {
    port.textContent = "Pass-through port: " + readingText(agents.passthrough);
    box.textContent = "";
    if (!agents.list.length) box.append(el("p", "muted", "No coding app is set up for a local model yet."));
    for (const agent of agents.list) {
      const card = el("div", "app-card");
      const goes = agent.through_homeport && agent.through_homeport.value;
      const through = goes ? "Goes through Homeport" : "Does not use the pass-through";
      card.append(el("b", "", agent.name), el("p", "muted", through),
        el("p", "", "Last request: " + words(agent.last_request)));
      if (agent.connect_cmd) card.append(button("Show me how to connect", agent.connect_cmd));
      box.append(card);
    }
  });
}
