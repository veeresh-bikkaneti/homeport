// Monitor: live readings, then cards for one request. Picking a row in Recent requests changes the cards.
// "Show everything about this request" opens every number and the exact request (the shell fetches the request).
// Missing readings say "Not reported" and why. Layer: components. Imports only ../ui/dom.js.
import { el, svg, wavePath, readingText, redraw, numberOf, words } from "../ui/dom.js";

const HISTORY = 20;
const W = 200;
const H = 44;
const WAVES = [
  { key: "speed", name: "Tokens per second", max: null },
  { key: "gpu_load", name: "Graphics card", max: 100 },
  { key: "cpu_load", name: "Processor", max: 100 },
  { key: "gpu_power", name: "Card power", max: null },
];
const TIME = [["load", "Loading the model", "seg-load"], ["read", "Reading your message", "seg-read"],
  ["write", "Writing the answer", "seg-write"]];
const SPLIT = [["notes", "Fridge and persona", "seg-notes"], ["chat", "Chat so far", "seg-chat"],
  ["answer", "This answer", "seg-answer"]];
const SETTINGS = [["temperature", "Temperature"], ["top_p", "Top P"], ["max_tokens", "Longest answer"],
  ["num_ctx", "Context window"]];
const NUMBERS = [["prompt_tokens", "Prompt tokens"], ["answer_tokens", "Answer tokens"],
  ["reused_tokens", "Reused from memory"], ["speed", "Speed"], ["first_word", "Time to first word"],
  ["load", "Loading the model"], ["read", "Reading your message"], ["write", "Writing the answer"],
  ["total", "Total time"]];

const state = { rowsKey: "" };
let refs = null;
let openRow = null; // the request whose numbers are open; closed when the pick changes

function card(title, wide) {
  const node = el("section", wide ? "card wide" : "card");
  const head = el("div", "card-head");
  const aside = el("span", "muted card-note");
  head.append(el("h3", "", title), aside);
  const body = el("div", "card-body");
  node.append(head, body);
  return { node, aside, body };
}

function pair(label, value) {
  const node = el("div", "pair");
  node.append(el("span", "muted", label), el("b", "num", value));
  return node;
}

// A stacked bar drawn with SVG rects. The widths are numbers, so no inline style is needed.
function segBar(parts, denom) {
  const bar = svg("svg", { viewBox: "0 0 100 10", preserveAspectRatio: "none", class: "segbar", "aria-hidden": "true", focusable: "false" });
  bar.append(svg("rect", { x: 0, y: 0, width: 100, height: 10, class: "seg-track" }));
  let x = 0;
  for (const part of parts) {
    if (!(part.value > 0) || !(denom > 0)) continue;
    const w = Math.min(100 - x, (part.value / denom) * 100);
    bar.append(svg("rect", { x: x.toFixed(2), y: 0, width: w.toFixed(2), height: 10, class: part.cls }));
    x += w;
  }
  return bar;
}

function miniWave(wave) {
  const node = el("div", "mini");
  node.setAttribute("data-wave", wave.key);
  const head = el("div", "mini-head");
  const value = el("b", "num");
  head.append(el("span", "", wave.name), value);
  const plot = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "wave-plot", role: "img", preserveAspectRatio: "none" });
  const line = svg("path", { class: "wave-line", fill: "none", d: "" });
  plot.append(line);
  const reason = el("p", "muted reading-reason");
  node.append(head, plot, reason);
  return { node, value, plot, line, reason };
}

function row(cells, tag) {
  const tr = el("tr");
  for (const text of cells) tr.append(el(tag, "", text));
  return tr;
}

function numbersTable(item) {
  const table = el("table", "numbers");
  table.append(row(["Number", "Value"], "th"));
  for (const [key, name] of NUMBERS) table.append(row([name, readingText(item[key])], "td"));
  for (const [key, name] of SPLIT) table.append(row([`Context: ${name}`, readingText(item.split && item.split[key])], "td"));
  table.append(row(["Edit result", words(item.edit_result)], "td"));
  table.append(row(["Error", words(item.error)], "td"));
  return table;
}

// Rebuilt only when the list or the pick changes. The focused row is put back, so keyboard use does not jump.
function drawRows(rows, selected) {
  const box = refs.recent;
  const focused = document.activeElement && document.activeElement.getAttribute("data-req");
  box.textContent = "";
  if (!rows.length) {
    box.append(el("p", "muted", "No requests yet. Ask something in Chat and it shows up here."));
    return;
  }
  const grid = el("table", "requests");
  grid.append(row(["At", "From", "Model", "Speed", "Total", "Result"], "th"));
  for (const item of rows) {
    const at = String(item.at || "").slice(0, 5); // the server sends the clock time, "10:06:12"
    const tr = row(["", item.from, readingText(item.model),
      readingText(item.speed), readingText(item.total), item.status], "td");
    const isSel = item.id === selected;
    tr.setAttribute("data-req", item.id);
    const pick = el("button", "act quiet", at);
    pick.setAttribute("type", "button");
    pick.setAttribute("data-req", item.id);
    tr.firstElementChild.append(pick);
    tr.setAttribute("aria-current", isSel ? "true" : "false");
    tr.className = isSel ? "sel" : "";
    grid.append(tr);
  }
  box.append(grid);
  if (focused) {
    const again = box.querySelector(`[data-req="${focused}"]`);
    if (again) (again.querySelector("button") || again).focus({ preventScroll: true });
  }
}

function renderLive(view) {
  for (const wave of WAVES) {
    const panel = refs.waves[wave.key];
    const reading = view.live ? view.live[wave.key] : null;
    const text = readingText(reading);
    const reason = reading && typeof reading.not_reported === "string" ? reading.not_reported : "";
    panel.value.textContent = text;
    panel.reason.textContent = reason;
    panel.reason.hidden = !reason;
    const series = (view.series && view.series[wave.key]) || [];
    panel.line.setAttribute("d", wavePath(series, HISTORY, W, H, wave.max));
    panel.plot.setAttribute("aria-label", `${wave.name}, now ${text}`);
  }
  refs.pause.textContent = view.paused ? "Resume" : "Pause";
  refs.livePaused.textContent = view.paused ? "Paused. The lines stay as they were." : "";
  refs.livePaused.hidden = !view.paused;
}

function renderSpeed(row) {
  refs.speed.big.textContent = row ? readingText(row.speed) : "Not reported";
  refs.speed.note.textContent = row ? words(row.speed_note) : "";
  refs.speed.aside.textContent = row && row.at ? "Answer at " + row.at : "";
}

function renderContext(live, row) {
  const used = numberOf(live.context_used);
  const total = numberOf(live.context_total);
  const pct = used !== null && total ? Math.round((used / total) * 100) : null;
  refs.context.big.textContent = pct === null ? "Not reported" : `${pct}%`;
  refs.context.sub.textContent = used !== null && total ? `${used} of ${total} tokens` : "";
  refs.context.aside.textContent = used !== null && total ? `${total - used} tokens free` : "";
  const split = row ? row.split : null;
  refs.context.bar.textContent = "";
  refs.context.legend.textContent = "";
  if (split) {
    const parts = SPLIT.map(([key, name, cls]) => ({ key, name, cls, value: numberOf(split[key]) }));
    refs.context.bar.append(segBar(parts, total));
    for (const [key, name] of SPLIT) refs.context.legend.append(pair(name, readingText(split[key])));
  } else {
    refs.context.legend.append(pair("Split", "Not reported"),
      el("p", "muted reading-reason", "Homeport splits the context only for Home Chat requests."));
  }
  refs.context.note.textContent = row ? words(row.context_note) : "";
}

function renderTime(row) {
  refs.time.body.textContent = "";
  if (!row) {
    refs.time.aside.textContent = "";
    refs.time.body.append(el("p", "muted", "No request picked yet."));
    return;
  }
  const parts = TIME.map(([key, name, cls]) => ({ key, name, cls, value: numberOf(row[key]) }));
  const sum = parts.reduce((acc, part) => acc + (part.value || 0), 0);
  refs.time.aside.textContent = readingText(row.total) + " in all";
  refs.time.body.append(segBar(parts, sum));
  for (const [key, name] of TIME) refs.time.body.append(pair(name, readingText(row[key])));
}

function renderHealth(mon) {
  refs.health.textContent = "";
  for (const check of mon.health || []) {
    const item = el("li", "check");
    item.setAttribute("data-level", check.level);
    const label = check.level === "ok" ? "OK" : check.level === "unknown" ? "?" : "Look";
    item.append(el("b", "", label), el("span", "", check.text));
    refs.health.append(item);
  }
}

function renderPlain(box, pairs) {
  box.textContent = "";
  for (const [label, value] of pairs) box.append(pair(label, value));
}

// The buttons under the table act on the picked request. They are kept, not rebuilt, so focus stays on them.
function renderActions(row) {
  refs.exact.setAttribute("data-exact", row ? row.id : "");
  refs.exact.hidden = !(row && row.has_exact);
  refs.error.setAttribute("data-error", row ? row.id : "");
  refs.error.hidden = !(row && row.has_error_text);
}

export function mount(root) {
  root.textContent = "";
  state.rowsKey = "";
  const liveCard = card("Live", true);
  const waves = Object.fromEntries(WAVES.map((w) => [w.key, miniWave(w)]));
  const minis = el("div", "minis");
  minis.append(...WAVES.map((w) => waves[w.key].node));
  const livePaused = el("p", "muted");
  const pause = el("button", "act quiet", "Pause");
  pause.setAttribute("type", "button");
  pause.setAttribute("data-pause", "");
  liveCard.body.append(pause, minis, livePaused);
  const speed = card("Speed");
  const speedBig = el("p", "big num");
  const speedNote = el("p", "muted");
  speed.body.append(speedBig, speedNote);
  const context = card("Context window");
  const ctxBig = el("p", "big num");
  const ctxSub = el("p", "sub");
  const ctxBar = el("div", "barbox");
  const ctxLegend = el("div", "legend");
  const ctxNote = el("p", "muted");
  context.body.append(ctxBig, ctxSub, ctxBar, ctxLegend, ctxNote);
  const time = card("Where the time went");
  const health = card("Health checks");
  const healthList = el("ul", "checks");
  health.body.append(healthList);
  const runs = card("Where the model runs");
  const settings = card("Settings used");
  settings.aside.textContent = "What the request sent";
  const computer = card("This computer");
  const recent = card("Recent requests", true);
  const recentBox = el("div", "recent");
  const exact = el("button", "act quiet", "Show everything about this request");
  exact.setAttribute("type", "button");
  const error = el("button", "act quiet", "Real error");
  error.setAttribute("type", "button");
  recent.body.append(recentBox, exact, error);
  // Clicking "Show everything" fills the numbers here first; the shell then fetches the exact request.
  const detail = card("Every number, and the exact request", true);
  detail.node.hidden = true;
  const detailTitle = el("h3", "", "");
  const numbers = el("div", "numbers-box");
  const detailPre = el("pre", "exact");
  const close = el("button", "act quiet", "Close");
  close.setAttribute("type", "button");
  close.setAttribute("data-close-detail", "");
  detail.body.append(detailTitle, numbers, detailPre, close);
  exact.addEventListener("click", () => {
    openRow = refs.current;
    numbers.textContent = "";
    if (openRow) numbers.append(numbersTable(openRow));
  });
  const grid = el("div", "mon-grid");
  grid.append(liveCard.node, speed.node, context.node, time.node, health.node, runs.node, settings.node,
    computer.node, recent.node, detail.node);
  root.append(grid);
  refs = {
    waves, pause, livePaused, current: null, recent: recentBox, exact, error,
    speed: { big: speedBig, note: speedNote, aside: speed.aside },
    context: { big: ctxBig, sub: ctxSub, bar: ctxBar, legend: ctxLegend, note: ctxNote, aside: context.aside },
    time: { body: time.body, aside: time.aside },
    health: healthList, runs: runs.body, settings: settings.body, computer: computer.body,
    detail: detail.node, detailTitle, detailPre,
  };
}

export function update(view) {
  if (!refs || !view.screens) return;
  const mon = view.screens.monitor;
  const rows = mon.requests || [];
  const row = rows.find((r) => r.id === view.picked) || rows[0] || null;
  refs.current = row;
  if (openRow && (!row || openRow.id !== row.id)) clearDetail();
  renderLive(view);
  renderSpeed(row);
  renderContext(view.live || {}, row);
  renderTime(row);
  renderHealth(mon);
  renderPlain(refs.runs, [["On the graphics card", readingText((mon.spill || {}).gpu_pct)],
    ["Spilled to processor", readingText((mon.spill || {}).cpu_pct)], ["Model size", readingText((mon.spill || {}).size)]]);
  const settings = row && row.settings ? row.settings : {};
  renderPlain(refs.settings, SETTINGS.map(([key, name]) => [name, readingText(settings[key])]));
  const live = view.live || {};
  renderPlain(refs.computer, [["Processor load", readingText(live.cpu_load)],
    ["RAM in use", readingText(live.ram_used)], ["Card temperature", readingText(live.gpu_temp)]]);
  renderActions(row);
  const selected = row ? row.id : "";
  redraw(state, { rows, selected }, () => drawRows(rows, selected));
}

// Called by the shell with the exact request or the real error it fetched.
export function showDetail(title, text) {
  if (!refs) return;
  refs.detailTitle.textContent = title;
  refs.detailPre.textContent = text;
  refs.detail.hidden = false;
  refs.detail.scrollIntoView({ block: "nearest" });
}

export function clearDetail() {
  if (!refs) return;
  openRow = null;
  refs.detailTitle.textContent = "";
  refs.detailPre.textContent = "";
  refs.detail.hidden = true;
}
