// Live pane: readings and real-sample waves. One push is one sample, and the history lives here.
// Idle waves are flat because the server sends 0. A "not reported" reading draws no line and says why.
// Stale and paused pages keep their last samples and add no new points. Nothing animates, so
// reduced motion and motion off need no extra work here.
import { el, svg } from "../ui/dom.js";

const HISTORY = 20;
const W = 200;
const H = 44;
const WAVES = [
  { key: "speed", name: "Tokens per second", max: null, unit: "tok/s" },
  { key: "gpu_load", name: "Graphics card load", max: 100, unit: "%" },
  { key: "cpu_load", name: "Processor load", max: 100, unit: "%" },
];
const READINGS = [
  ["context_used", "Context used"],
  ["gpu_mem_used", "Graphics memory"],
  ["gpu_temp", "Card temperature"],
  ["gpu_power", "Card power"],
  ["ram_used", "RAM in use"],
  ["unload_in", "Unloads in"],
];

let paused = false;
let lastAt = null;
let refs = null;
const samples = Object.fromEntries(WAVES.map((w) => [w.key, []]));

function unitText(unit) {
  return unit === "C" ? "\u00B0C" : unit || "";
}

// A reading is {value, unit?, about?} or {not_reported}. Anything else is shown as not reported, never as zero.
function describe(reading) {
  if (reading && typeof reading === "object" && "value" in reading) {
    const unit = unitText(reading.unit);
    return { text: (reading.about ? "about " : "") + reading.value + (unit ? " " + unit : ""), reason: "" };
  }
  const reason = reading && typeof reading.not_reported === "string" ? reading.not_reported : "The server did not say why.";
  return { text: "Not reported", reason };
}

function row(name) {
  const node = el("div", "reading");
  const label = el("span", "reading-label", name);
  const value = el("span", "reading-value");
  const reason = el("p", "reading-reason");
  node.append(label, value, reason);
  return { node, value, reason };
}

function wavePanel(wave) {
  const node = el("div", "wave");
  const head = el("div", "wave-head");
  const name = el("span", "wave-name", wave.name);
  const value = el("span", "wave-value num");
  head.append(name, value);
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "wave-plot", role: "img", preserveAspectRatio: "none" });
  const line = svg("polyline", { class: "wave-line", fill: "none", points: "" });
  plot.append(line);
  node.append(head, plot);
  return { node, value, plot, line };
}

function build(slot) {
  slot.textContent = "";
  const head = el("div", "pane-head");
  const title = el("h2", "", "Live");
  const pause = el("button", "pause");
  pause.setAttribute("type", "button");
  pause.setAttribute("aria-pressed", "false");
  pause.addEventListener("click", () => {
    paused = !paused;
    pause.setAttribute("aria-pressed", String(paused));
    pause.textContent = paused ? "Resume" : "Pause";
  });
  pause.textContent = "Pause";
  head.append(title, pause);
  const waves = WAVES.map(wavePanel);
  const readings = READINGS.map(([key, name]) => ({ key, ...row(name) }));
  const fit = el("p", "fit");
  const keep = el("p", "keep");
  const note = el("div", "note");
  const noteTitle = el("h3", "note-title");
  const noteText = el("p", "note-text");
  note.append(noteTitle, noteText);
  const stamp = el("p", "muted at");
  slot.append(head, ...waves.map((w) => w.node), ...readings.map((r) => r.node), fit, keep, note, stamp);
  refs = { slot, pause, waves, readings, fit, keep, note, noteTitle, noteText, stamp };
}

function pushSamples(view) {
  for (const wave of WAVES) {
    const reading = view.live[wave.key];
    const value = reading && typeof reading.value === "number" ? reading.value : null;
    samples[wave.key].push(value);
    if (samples[wave.key].length > HISTORY) samples[wave.key].shift();
  }
}

function drawWave(wave, series, reading) {
  const { text } = describe(reading);
  const top = series.filter((v) => v !== null);
  const scale = wave.max || Math.max(1, ...top);
  const step = W / (HISTORY - 1);
  const offset = HISTORY - series.length;
  let points = "";
  series.forEach((v, i) => {
    if (v === null) return;
    const x = ((offset + i) * step).toFixed(1);
    const y = (H - 3 - Math.min(1, Math.max(0, v / scale)) * (H - 6)).toFixed(1);
    points += `${x},${y} `;
  });
  refs.waves[WAVES.indexOf(wave)].line.setAttribute("points", points.trim());
  refs.waves[WAVES.indexOf(wave)].value.textContent = text;
  refs.waves[WAVES.indexOf(wave)].plot.setAttribute("aria-label", `${wave.name}, now ${text}`);
}

function setReading(target, reading) {
  const { text, reason } = describe(reading);
  target.value.textContent = text;
  target.reason.textContent = reason;
  target.reason.hidden = !reason;
}

export function mount(slot) {
  build(slot);
}

export function update(view) {
  if (!refs || !view || !view.live) return;
  const live = view.live;
  const stale = view.page === "stale";
  if (!stale && !paused && live.at && live.at !== lastAt) {
    pushSamples(view);
    lastAt = live.at;
  }
  for (const wave of WAVES) drawWave(wave, samples[wave.key], live[wave.key]);
  for (const r of refs.readings) {
    const source = r.key === "gpu_mem_used" ? live.gpu_mem_used : live[r.key];
    if (r.key === "gpu_mem_used") {
      const total = describe(live.gpu_mem_total).text;
      const used = describe(source);
      r.value.textContent = used.text === "Not reported" ? used.text : `${used.text} of ${total}`;
      r.reason.textContent = used.reason;
      r.reason.hidden = !used.reason;
    } else if (r.key === "ram_used") {
      const total = describe(live.ram_total).text;
      const used = describe(live.ram_used);
      r.value.textContent = used.text === "Not reported" ? used.text : `${used.text} of ${total}`;
      r.reason.textContent = used.reason;
      r.reason.hidden = !used.reason;
    } else if (r.key === "context_used") {
      const total = describe(live.context_total).text;
      const used = describe(live.context_used);
      r.value.textContent = used.text === "Not reported" ? used.text : `${used.text} of ${total}`;
      r.reason.textContent = used.reason;
      r.reason.hidden = !used.reason;
    } else {
      setReading(r, source);
    }
  }
  const fit = live.fit_text && live.fit_text.value ? live.fit_text.value : "";
  refs.fit.textContent = fit;
  refs.fit.hidden = !fit;
  refs.keep.textContent = live.keep ? "Kept loaded. The model stays in memory." : "";
  refs.keep.hidden = !live.keep;
  const note = live.note || {};
  const hasNote = Boolean(note.title || note.text);
  refs.note.hidden = !hasNote;
  refs.noteTitle.textContent = note.title || "";
  refs.noteText.textContent = note.text || "";
  refs.pause.textContent = paused ? "Resume" : "Pause";
  const when = live.at ? new Date(live.at).toLocaleTimeString() : "unknown";
  refs.stamp.textContent = (stale ? "Stale. Last sample " : "Sampled ") + when;
}
