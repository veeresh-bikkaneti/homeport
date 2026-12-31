// Island scene. The words about it live in story.js.
// Layer: components. Imports only ../ui/dom.js.
import { el } from "../ui/dom.js";

export function mount(root) {
  root.textContent = "";
  const box = el("section", "island");
  box.setAttribute("aria-label", "Island");
  box.append(scene());
  root.append(box);
}

function scene() {
  const canvas = el("canvas", "scene");
  canvas.setAttribute("data-island-view", "models/island.glb");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "A small island with a workshop on the shore");
  return canvas;
}

export function update(view) {
  const box = document.querySelector(".island");
  if (box) box.setAttribute("data-state", view.state || "");
}
