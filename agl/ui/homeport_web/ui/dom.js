// Tiny DOM helpers. Components import only this file.
// Data goes in with textContent and setAttribute. Markup is never built from strings.

// createElementNS needs this namespace id. It is an identifier, not an address: a browser
// never fetches it. The URL gate in the tests allowlists the two w3.org namespace constants.
const SVG_NS = "http://www.w3.org/2000/svg";

export function $(id) {
  return document.getElementById(id);
}

export function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

export function svg(tag, attrs = {}) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}

// The words for a reading {value, unit?} or {not_reported}. Never a made-up zero.
export function readingText(reading) {
  if (reading && typeof reading === "object" && "value" in reading) {
    return reading.value + (reading.unit ? " " + reading.unit : "");
  }
  return "Not reported";
}

// Call draw only when the data changed, so a push does not steal focus from a button.
export function redraw(state, data, draw) {
  const key = JSON.stringify(data);
  if (key === state.key) return;
  state.key = key;
  draw();
}

// An action button. The shell turns it off until commands are ready.
export function button(label, cmd) {
  const btn = el("button", "act", label);
  btn.setAttribute("type", "button");
  btn.setAttribute("data-cmd", cmd);
  return btn;
}

// One installed model: name, size, fit, and either "Loaded now." or the button that switches to it.
export function modelCard(model) {
  const card = el("div", "model-card");
  card.append(el("b", "", model.name));
  const size = readingText(model.size);
  if (size !== "Not reported") card.append(el("p", "muted", size));
  card.append(el("p", "", words(model.fit_text)));
  if (model.loaded) card.append(el("p", "", "Loaded now."));
  else if (model.cmd) card.append(button("Switch to this", model.cmd));
  return card;
}

export function clampPct(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.min(100, Math.max(0, n));
}

// The path for one wave: one point per slot, newest on the right, scaled to max (or the largest sample).
// A null sample is a gap. The line lifts and starts again after it, so nothing is drawn where there is no sample.
export function wavePath(series, slots, width, height, max) {
  const top = series.filter((v) => v !== null);
  const scale = max || Math.max(1, ...top);
  const step = width / (slots - 1);
  const offset = slots - series.length;
  let d = "";
  series.forEach((v, i) => {
    if (v === null) return;
    const x = ((offset + i) * step).toFixed(1);
    const y = (height - 3 - Math.min(1, Math.max(0, v / scale)) * (height - 6)).toFixed(1);
    d += `${i === 0 || series[i - 1] === null ? "M" : "L"}${x},${y} `;
  });
  return d.trim();
}

// The number in a {value} reading, or null when there is none. A missing number is never zero.
export function numberOf(reading) {
  return reading && typeof reading.value === "number" ? reading.value : null;
}

// The words of a sentence reading {value} or {not_reported}. Empty when neither is there.
export function words(reading) {
  if (reading && typeof reading.value === "string") return reading.value;
  return reading && typeof reading.not_reported === "string" ? reading.not_reported : "";
}
