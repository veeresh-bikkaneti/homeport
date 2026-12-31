// Models screen: what is installed, whether it fits, and a button to switch.
// Layer: components. Imports only ../ui/dom.js.
import { el, button, redraw } from "../ui/dom.js";

const state = { key: "" };
let box = null;

export function mount(root) {
  root.textContent = "";
  state.key = "";
  box = el("div", "cards");
  root.append(el("h2", "", "Models on this PC"), box);
}

export function update(view) {
  if (!box || !view.screens) return;
  const list = view.screens.models.list;
  redraw(state, list, () => {
    box.textContent = "";
    if (!list.length) box.append(el("p", "muted", "No models are installed yet."));
    for (const model of list) {
      const card = el("div", "card");
      card.append(el("b", "", model.name), el("p", "muted", model.fit_text.value || model.fit_text.not_reported));
      if (model.loaded) card.append(el("p", "", "Loaded now."));
      else if (model.can_switch) card.append(button("Switch to this", model.cmd));
      box.append(card);
    }
  });
}
