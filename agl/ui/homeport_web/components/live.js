// Right now: the live pane. Readings, two real-sample waves, the graphics memory bar and the unload timer.
// One push is one sample, and the history lives here. The shell hands it to the Monitor through view.series.
// Idle waves are flat because the server sends 0. A "not reported" reading draws no line and says why.
// Stale and paused pages keep their last samples and add no new points. Nothing animates here.
// Layer: components. Imports only ../ui/dom.js.
import { el, svg, wavePath, button, numberOf } from "../ui/dom.js";

const HISTORY = 20;
const W = 200;
const H = 44;
// Every wave we sample. The pane draws PANE_WAVES; the Monitor draws all four from history().
const WAVES = [
  { key: "speed", name: "Tokens per second", max: null },
  { key: "gpu_load", name: "Graphics card load", max: 100 },
  { key: "cpu_load", name: "Processor", max: 100 },
  { key: "gpu_power", name: "Card power", max: null },
];
const PANE_WAVES = ["speed", "gpu_load"];
const READINGS = [
  ["cpu_load", "Processor"],
  ["context_used", "Context used"],
  ["gpu_temp", "Temperature"],
  ["gpu_power", "Power"],
];

let paused = false;
let lastAt = null;
let lastRequest; // undefined until the first push, so an old request draws no peak
let refs = null;
const samples = Object.fromEntries(WAVES.map((w) => [w.key, []]));

// The sample history for the Monitor. A copy, so the Monitor cannot change it.
export function history() {
  return Object.fromEntries(WAVES.map((w) => [w.key, samples[w.key].slice()]));
}

export function isPaused() {
  return paused;
}

// A reading is {value, unit?, about?} or {not_reported}. Anything else is shown as not reported, never as zero.
function describe(reading) {
  if (reading && typeof reading === "object" && "value" in reading) {
    const unit = reading.unit === "C" ? "\u00B0C" : reading.unit || "";
    return { text: (reading.about ? "about " : "") + reading.value + (unit ? " " + unit : ""), reason: "" };
  }
  const reason = reading && typeof reading.not_reported === "string" ? reading.not_reported : "The server did not say why.";
  return { text: "Not reported", reason };
}

// Seconds as m:ss, the way the unload timer reads on the page.
function clock(seconds) {
  const s = Math.max(0, Math.round(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function row(name) {
  const node = el("div", "reading");
  const label = el("span", "reading-label", name);
  const value = el("span", "reading-value");
  const reason = el("p", "reading-reason");
  node.append(label, value, reason);
  return { node, value, reason };
}

function setReading(target, reading) {
  const { text, reason } = describe(reading);
  target.value.textContent = text;
  target.reason.textContent = reason;
  target.reason.hidden = !reason;
}

function wavePanel(wave) {
  const node = el("div", "wave");
  const head = el("div", "wave-head");
  const name = el("span", "wave-name", wave.name);
  const value = el("span", "wave-value num");
  head.append(name, value);
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "wave-plot", role: "img", preserveAspectRatio: "none" });
  const line = svg("path", { class: "wave-line", fill: "none", d: "" });
  plot.append(line);
  node.append(head, plot);
  return { node, value, plot, line };
}

// One pause for the whole page: the pane button and the Monitor button both end up here.
export function togglePause() {
  paused = !paused;
  refs.pause.setAttribute("aria-pressed", String(paused));
  refs.pause.textContent = paused ? "Resume" : "Pause";
}

function build(slot) {
  slot.textContent = "";
  const head = el("div", "pane-head");
  const title = el("h2", "", "Right now");
  const pause = el("button", "pause", "Pause");
  pause.setAttribute("type", "button");
  pause.setAttribute("aria-pressed", "false");
  pause.addEventListener("click", togglePause);
  head.append(title, pause);
  const waves = Object.fromEntries(PANE_WAVES.map((key) => {
    const wave = WAVES.find((w) => w.key === key);
    return [key, { wave, ...wavePanel(wave) }];
  }));
  const memory = el("div", "memory");
  const memHead = el("div", "wave-head");
  const memName = el("span", "wave-name", "Graphics memory");
  const memPct = el("span", "wave-value num");
  memHead.append(memName, memPct);
  const bar = el("progress", "membar");
  bar.setAttribute("max", "100");
  bar.setAttribute("aria-label", "Graphics memory used");
  const memUsed = el("p", "muted reading-reason");
  const fit = el("p", "fit");
  memory.append(memHead, bar, memUsed, fit);
  const readings = el("div", "readings");
  const rows = READINGS.map(([key, name]) => ({ key, ...row(name) }));
  readings.append(...rows.map((r) => r.node));
  const unload = el("div", "unload");
  const unloadLabel = el("p", "muted", "Model unloads in");
  const unloadValue = el("p", "unload-value num");
  unload.append(unloadLabel, unloadValue);
  const keepBtn = button("Keep it loaded", "keep loaded");
  const keep = el("p", "keep");
  const note = el("div", "note");
  const noteTitle = el("h3", "note-title");
  const noteText = el("p", "note-text");
  note.append(noteTitle, noteText);
  const stamp = el("p", "muted at");
  slot.append(head, ...PANE_WAVES.map((k) => waves[k].node), memory, readings, unload, keepBtn, keep, note, stamp);
  refs = { slot, pause, waves, bar, memPct, memUsed, fit, rows, unloadValue, keepBtn, keep, note, noteTitle, noteText, stamp };
}

// The server repeats the last request's speed on every push, which would draw a model that never stops.
// So the speed line gets that number once, when the request first shows up, and 0 while nothing finishes.
function speedSample(view) {
  const rows = (view.screens && view.screens.monitor && view.screens.monitor.requests) || [];
  const newest = rows[0] ? rows[0].at + "|" + JSON.stringify(rows[0].id) : "";
  const fresh = lastRequest !== undefined && newest !== lastRequest;
  lastRequest = newest;
  return fresh ? numberOf(rows[0] && rows[0].speed) : 0;
}

// One push is one sample: a repeated "at" adds nothing. Stale and paused pages add none either.
function pushSamples(view) {
  for (const wave of WAVES) {
    samples[wave.key].push(wave.key === "speed" ? speedSample(view) : numberOf(view.live[wave.key]));
    if (samples[wave.key].length > HISTORY) samples[wave.key].shift();
  }
}

function drawWave(panel, series, reading) {
  const { text } = describe(reading);
  panel.line.setAttribute("d", wavePath(series, HISTORY, W, H, panel.wave.max));
  panel.value.textContent = text;
  panel.plot.setAttribute("aria-label", `${panel.wave.name}, now ${text}`);
}

function drawMemory(live) {
  const used = numberOf(live.gpu_mem_used);
  const total = numberOf(live.gpu_mem_total);
  const pct = used !== null && total ? Math.round((used / total) * 100) : null;
  refs.bar.hidden = pct === null;
  if (pct !== null) refs.bar.setAttribute("value", String(pct));
  refs.memPct.textContent = pct === null ? "Not reported" : `${pct}%`;
  const usedText = describe(live.gpu_mem_used);
  const totalText = describe(live.gpu_mem_total);
  refs.memUsed.textContent = pct === null ? usedText.reason || totalText.reason : `${usedText.text} of ${totalText.text} used.`;
  refs.memUsed.hidden = !refs.memUsed.textContent;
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
  for (const key of PANE_WAVES) drawWave(refs.waves[key], samples[key], live[key]);
  drawMemory(live);
  const fit = live.fit_text && live.fit_text.value ? live.fit_text.value : "";
  refs.fit.textContent = fit;
  refs.fit.hidden = !fit;
  for (const r of refs.rows) setReading(r, live[r.key]);
  const unloadIn = numberOf(live.unload_in);
  refs.unloadValue.textContent = unloadIn === null ? describe(live.unload_in).text : clock(unloadIn);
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
