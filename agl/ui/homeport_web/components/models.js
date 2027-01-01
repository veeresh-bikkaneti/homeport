// Models: the switch panel and the cards for each installed model, with whether it fits the card.
// Layer: components. Imports only ../ui/dom.js.
import { el, modelCard, redraw } from "../ui/dom.js";

const state = { key: "" };
let box = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  const panel = el("section", "card");
  panel.append(el("h2", "", "Switch model"),
    el("p", "muted", "Pick a model. The next request goes to it, and this chat and its notes go with it."));
  box = el("div", "model-list");
  panel.append(box);
  root.append(panel);
}

export function update(view) {
  if (!box || !view.screens) return;
  const list = view.screens.models.list;
  redraw(state, list, () => {
    box.textContent = "";
    if (!list.length) box.append(el("p", "muted", "No models are installed yet."));
    box.append(...list.map(modelCard));
  });
}
