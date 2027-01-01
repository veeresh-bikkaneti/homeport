// Menu icons: one inline SVG per screen link, made with svg() from dom.js. The links stay in index.html,
// so the page works and the links are readable before any script runs.
// Layer: components. Imports only ../ui/dom.js.
import { svg } from "../ui/dom.js";

// Path data for 24x24 line icons, drawn with stroke="currentColor" in shell.css.
const ICONS = {
  chat: "M4 5h16v11H9l-5 4z",
  monitor: "M3 12h4l2-6 4 12 2-6h6",
  agents: "M7 8h10v11H7z M12 3v5 M9.5 13.5h.01 M14.5 13.5h.01",
  models: "M12 3l8 4.5v9L12 21l-8-4.5v-9z M12 12l8-4.5 M12 12v9 M12 12L4 7.5",
  log: "M5 6h14 M5 12h14 M5 18h9",
};

export function mount(root) {
  for (const link of root.querySelectorAll("a[data-screen-link]")) {
    const name = link.getAttribute("data-screen-link");
    const icon = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": "true", focusable: "false" });
    icon.append(svg("path", { d: ICONS[name] || "" }));
    link.prepend(icon);
  }
}

export function update() {
  // The menu does not change with the view.
}
