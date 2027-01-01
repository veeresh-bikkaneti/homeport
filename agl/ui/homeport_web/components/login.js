// The start-at-login toggle, at the bottom of the menu. The words come from view.login. Click sends "login on" or
// "login off" through the shell (data-cmd); when the engine says it is not available the box is disabled.
// Layer: components. Imports only ../ui/dom.js.
import { el } from "../ui/dom.js";

let refs = null;

export function mount(root) {
  root.textContent = "";
  const login = el("label", "login");
  const box = el("input");
  box.setAttribute("type", "checkbox");
  box.setAttribute("id", "login-toggle");
  const label = el("span", "login-label");
  const note = el("span", "login-note");
  login.append(box, label, note);
  root.append(login);
  refs = { box, label, note };
}

export function update(view) {
  if (!refs || !view.login) return;
  const { box, label, note } = refs;
  label.textContent = view.login.label || "";
  box.checked = Boolean(view.login.on);
  box.disabled = !view.login.available;
  if (view.login.available) box.setAttribute("data-cmd", view.login.on ? "login off" : "login on");
  else box.removeAttribute("data-cmd");
  note.textContent = view.login.available ? "" : `Not available yet. ${view.login.reason || ""}`;
}
