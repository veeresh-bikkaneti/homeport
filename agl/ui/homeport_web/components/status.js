// Status lamp, state word and one-line verdict.
// Layer: components. Imports only ../ui/dom.js.
import { el, button } from "../ui/dom.js";

let refs = null;

export function mount(root) {
  root.textContent = "";
  const box = el("section", "status");
  box.setAttribute("aria-label", "Status");
  const lamp = el("span", "lamp");
  lamp.setAttribute("aria-hidden", "true");
  const text = el("div", "status-text");
  const word = el("b", "status-word");
  const verdict = el("p", "status-verdict");
  text.append(word, verdict);
  const actions = el("div", "status-actions");
  const swap = el("button", "act", "Switch model");
  swap.setAttribute("type", "button");
  swap.setAttribute("data-switch-open", "");
  swap.setAttribute("aria-expanded", "false");
  const unload = button("Unload", "unload");
  actions.append(swap, unload);
  box.append(lamp, text, actions);
  root.append(box);
  refs = { box, word, verdict, swap, unload };
}

export function update(view) {
  if (!refs) return;
  refs.box.setAttribute("data-state", view.state || "");
  refs.word.textContent = view.word || "";
  refs.verdict.textContent = view.verdict || "";
  refs.swap.hidden = !(view.header && view.header.can_switch);
  refs.unload.hidden = !(view.header && view.header.can_unload);
}
