// Shell: owns the page states, the poll loop, the clock, the command gate and the hash screens.
// Components import only ../ui/dom.js. The shell imports the components and mounts them.
import * as status from "../components/status.js";
import * as island from "../components/island.js";
import * as story from "../components/story.js";
import * as path from "../components/path.js";
import * as budget from "../components/budget.js";
import * as needs from "../components/needs.js";
import * as timeline from "../components/timeline.js";
import * as inspector from "../components/inspector.js";
import * as commandBar from "../components/command-bar.js";
import * as homeChat from "../components/home-chat.js";
import * as live from "../components/live.js";
import * as models from "../components/models.js";
import * as monitor from "../components/monitor.js";
import * as agents from "../components/agents.js";
import * as menu from "../components/menu.js";
import * as login from "../components/login.js";
import * as switchPanel from "../components/switch-panel.js";
import * as log from "../components/log.js";
import { say, ask, post, postRecord } from "../ui/actions.js";
import { $ } from "../ui/dom.js";
import { playIsland } from "../scene/island-view.js";
import { OPEN_HELP, pair } from "./session.js";

// Actions stay disabled until the command endpoint exists. It does now.
const COMMANDS_READY = true;

const SLOTS = [
  ["menu", menu],
  ["login", login],
  ["log", log],
  ["status", status],
  ["island", island],
  ["story", story],
  ["path", path],
  ["budget", budget],
  ["needs", needs],
  ["timeline", timeline],
  ["inspector", inspector],
  ["command-bar", commandBar],
  ["home-chat", homeChat],
  ["live", live],
  ["models", models],
  ["monitor", monitor],
  ["agents", agents],
  ["switch-panel", switchPanel],
];
const SCREENS = ["chat", "monitor", "agents", "models", "log"];
const MIN_DELAY_MS = 500;
const RETRY_MS = 3000;
const MOTION_VALUES = ["auto", "on", "off"];
const THEME_VALUES = ["auto", "light", "dark"];

// The token is read once and only sent back in a header. It is never printed.
let token = "";
let mounted = false;
let state = "connecting";
let lastView = null;
let picked = null; // the request the user opened, by its id (view.screens.monitor.requests[].id)
const STATIC_SLOTS = new Set(["menu"]); // built once in index.html and never cleared by showConnecting

function slotEl(name) {
  return document.querySelector(`[data-slot="${name}"]`);
}

// The hash picks one screen. Unknown or empty hashes show Chat.
function currentScreen() {
  const name = window.location.hash.slice(1);
  return SCREENS.includes(name) ? name : "chat";
}

function showScreen() {
  const active = currentScreen();
  for (const section of document.querySelectorAll("[data-screen]")) {
    section.hidden = section.getAttribute("data-screen") !== active;
  }
  for (const link of document.querySelectorAll("[data-screen-link]")) {
    if (link.getAttribute("data-screen-link") === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

async function getJson(url) {
  const res = await fetch(url, { cache: "no-store", headers: { "X-Homeport-Token": token } });
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}

async function loadSnapshot() {
  try {
    const snap = await getJson("/api/snapshot");
    const settings = snap.settings || {};
    const root = document.documentElement;
    root.setAttribute("data-motion", MOTION_VALUES.includes(settings.motion) ? settings.motion : "auto");
    root.setAttribute("data-theme", THEME_VALUES.includes(settings.theme) ? settings.theme : "auto");
  } catch {
    // Defaults from index.html stay in place. The poll loop reports a real outage.
  }
}

function setPage(next) {
  state = next;
  document.body.setAttribute("data-page", next);
  $("deck").classList.toggle("dim", next === "stale");
  $("notice").textContent = next === "stale" ? "Lost contact with Homeport. Retrying." : "";
}

function showConnecting() {
  setPage("connecting");
  for (const [name] of SLOTS) {
    if (STATIC_SLOTS.has(name)) continue;
    const slot = slotEl(name);
    slot.textContent = "";
    const note = document.createElement("p");
    note.className = "muted connecting";
    note.textContent = "Connecting...";
    slot.append(note);
  }
}

function mountAll() {
  for (const [name, comp] of SLOTS) comp.mount(slotEl(name));
  mounted = true;
  const island = document.querySelector("[data-island-view]");
  if (island) playIsland(island);
}

// Buttons come from the components. The gate runs after every render.
function applyGate() {
  for (const btn of document.querySelectorAll("[data-cmd]")) {
    if (COMMANDS_READY) {
      btn.disabled = false;
      btn.removeAttribute("title");
    } else {
      btn.disabled = true;
      btn.setAttribute("title", "Available in a later step");
    }
  }
}

function render(view) {
  if (!mounted) mountAll();
  lastView = view;
  // page tells the components whether the view is stale, so they add no new samples.
  // series and paused come from the live pane, which mounts before the Monitor and samples each push once.
  const shown = { ...view, picked, page: state, series: live.history(), paused: live.isPaused(), carried: homeChat.carried() };
  for (const [, comp] of SLOTS) comp.update(shown);
  applyGate();
}

function stamp() {
  $("clock").textContent = "Updated " + new Date().toLocaleTimeString();
}

function show(view) {
  render(view);
  setPage("live");
  stamp();
}

// The server pushes each new view (server-sent events, read with fetch so the run token stays in a header).
// If the stream can't be opened or ends, polling takes over.
async function follow() {
  try {
    const res = await fetch("/api/events", { cache: "no-store", headers: { "X-Homeport-Token": token } });
    if (!res.ok || !res.body) throw new Error("no stream");
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const events = buffer.split("\n\n");
      buffer = events.pop();
      if (events.length) show(JSON.parse(events[events.length - 1].slice("data: ".length)));
    }
  } catch {
    // poll() reports a real outage.
  }
  poll();
}

// One request at a time: the next poll starts only after this one ends.
async function poll() {
  let delay = RETRY_MS;
  let view = null;
  try {
    view = await getJson("/api/view");
  } catch (error) {
    if (state === "live") setPage("stale");
    if (error.message === "HTTP 403") $("notice").textContent = OPEN_HELP; // the server restarted: this sign-in is old
  }
  if (view) {
    show(view);
    const secs = Number(view.refresh_s) || 1;
    delay = Math.max(MIN_DELAY_MS, Math.round(secs * 1000));
  }
  window.setTimeout(poll, delay);
}

// One command at a time is the engine's rule; the page just posts and shows what comes back.
async function route(line, confirm = false) {
  if (!COMMANDS_READY || !line) return;
  try {
    const reply = await post(token, line, confirm);
    if (reply.ask) {
      const alt = reply.alt && { label: reply.alt.label, pick: () => route(reply.alt.line, true) };
      ask(reply.ask, () => route(line, true), reply.raw, alt);
    } else say(reply.msg || "");
  } catch (error) {
    say(String(error.message));
  }
}

const GONE = "Homeport no longer holds this. It keeps the last 20, until it stops.";

function pretty(text) {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

// Exact requests and real errors are fetched only when asked for, and never arrive with the pushed view.
async function reveal(kind, id) {
  try {
    const reply = await getJson(`/api/${kind}/${encodeURIComponent(id)}`);
    if (kind === "exact") monitor.showDetail("Exactly what was sent to the model", pretty(reply.request));
    else monitor.showDetail("The real error", String(reply.message));
  } catch {
    monitor.showDetail("Not held any more", GONE);
  }
}

document.addEventListener("click", (event) => {
  const exact = event.target.closest("[data-exact]");
  const error = event.target.closest("[data-error]");
  if (exact) reveal("exact", exact.getAttribute("data-exact"));
  else if (error) reveal("error", error.getAttribute("data-error"));
  else if (event.target.closest("[data-close-detail]")) monitor.clearDetail();
  else if (event.target.closest("[data-switch-open]")) switchPanel.toggle();
  else if (event.target.closest("[data-pause]")) {
    live.togglePause();
    if (lastView) render(lastView);
  }
});

document.addEventListener("change", async (event) => {
  const box = event.target.closest("[data-record]");
  if (!box) return;
  try {
    const reply = await postRecord(token, box.checked);
    box.checked = reply.agents;
    if (!reply.agents) monitor.clearDetail();
  } catch (error) {
    box.checked = !box.checked;
    say(String(error.message));
  }
  box.blur();
});

function pick(node) {
  picked = node.getAttribute("data-req");
  if (lastView) render(lastView);
}

document.addEventListener("click", (event) => {
  const bar = event.target.closest("[data-req]");
  if (bar) {
    pick(bar);
    return;
  }
  const btn = event.target.closest("[data-cmd]");
  if (!btn || btn.disabled) return;
  route(btn.getAttribute("data-cmd"));
});

document.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" && event.key !== " ") return;
  const bar = event.target.closest("[data-req]");
  if (!bar) return;
  event.preventDefault();
  pick(bar);
});

document.addEventListener("submit", (event) => {
  const form = event.target.closest("form[data-cmd-form]");
  if (!form) return;
  event.preventDefault();
  const input = form.elements.namedItem("line");
  const line = input.value.trim();
  input.value = "";
  route(line);
});

window.addEventListener("hashchange", showScreen);
async function start() {
  showScreen();
  token = await pair();
  showConnecting();
  if (!token) {
    $("notice").textContent = OPEN_HELP;
    return;
  }
  loadSnapshot();
  follow();
}

start();
