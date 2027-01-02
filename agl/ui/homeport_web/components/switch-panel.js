// Switch model panel: opens above whatever screen you are on, so the chat stays in view while you switch.
// It lists the models and says what goes along with the switch. The buttons send the same "switch" command.
// Layer: components. Imports only ../ui/dom.js.
import { el, modelCard, redraw } from "../ui/dom.js";

const state = { key: "" };
let refs = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  const panel = el("section", "card switch-panel");
  panel.setAttribute("aria-label", "Switch model");
  panel.hidden = true;
  const left = el("div");
  const list = el("div", "model-list");
  left.append(el("h2", "", "Switch model, keep your place"), list);
  const right = el("div");
  const carries = el("dl", "carries");
  right.append(el("h3", "", "What the next model gets"), carries);
  panel.append(left, right);
  panel.addEventListener("click", (event) => {
    if (event.target.closest("[data-cmd]")) show(false);
  });
  root.append(panel);
  refs = { panel, list, carries };
}

function show(open) {
  refs.panel.hidden = !open;
  const opener = document.querySelector("[data-switch-open]");
  if (opener) opener.setAttribute("aria-expanded", String(open));
}

export function toggle() {
  if (refs) show(refs.panel.hidden);
}

export function update(view) {
  if (!refs || !view.screens) return;
  const models = view.screens.models;
  const data = { list: models.list, carried: view.carried, older: models.older };
  redraw(state, data, () => {
    refs.list.textContent = "";
    refs.list.append(...models.list.map(modelCard));
    if (!models.list.length) refs.list.append(el("p", "muted", "No models are installed yet."));
    refs.carries.textContent = "";
    const carried = view.carried || { messages: 0, notes: 0 };
    for (const [name, value] of [["This chat", `${carried.messages} messages`], ["Fridge notes", `All ${carried.notes}`],
      ["Older messages", models.older || ""]]) refs.carries.append(el("dt", "", name), el("dd", "muted", value));
  });
}
