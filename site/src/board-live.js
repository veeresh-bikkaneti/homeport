// Wires the live board page: tabs, filters, the first paint from the build-time snapshot, then a live read of GitHub
// on open, on Refresh and every ten minutes.
import { readBoard, TEN_MINUTES } from "../scripts/board-load.mjs";
import { boardHtml, backlogHtml, taskboardHtml, dashboardHtml, summaryHtml, leftOutHtml } from "../scripts/board-view.mjs";
import { progressHtml } from "../scripts/board-progress.mjs";
import { FILTERS, readFilters, writeFilters, isFiltering, applyFilters } from "../scripts/board-filter.mjs";

const REPO = "veeresh-bikkaneti/homeport";
const EVERY = 10 * 60 * 1000; // one read is about 6 anonymous requests; the cache and this timer keep an hour under GitHub's 60
const $ = (id) => document.getElementById(id);
const VIEWS = ["board", "backlog", "tasks", "dash", "progress", "rules"];
const FILTERED = ["board", "backlog"]; // the views the filter row works on

let current = "board";
let shown = null; // the data on screen

// A browser that blocks site data throws on the first touch of localStorage. No storage only means no cache.
function storage() {
  try { return localStorage; } catch { return null; }
}

function filter() {
  const filters = readFilters(location.search);
  $("board-filters").hidden = !FILTERED.includes(current);
  if (!FILTERED.includes(current)) return;
  const { shown: n, total } = applyFilters($(`view-${current}`), filters);
  $("f-clear").hidden = !isFiltering(filters);
  $("f-count").textContent = isFiltering(filters) ? `Showing ${n} of ${total}` : "";
}

function paint(data) {
  shown = data;
  const now = new Date();
  $("board-summary").innerHTML = summaryHtml(data, now);
  $("board-left").innerHTML = leftOutHtml(data);
  $("view-board").innerHTML = boardHtml(data);
  $("view-backlog").innerHTML = backlogHtml(data, now);
  $("view-tasks").innerHTML = taskboardHtml(data);
  $("view-dash").innerHTML = dashboardHtml(data, now);
  $("view-progress").innerHTML = progressHtml(data);
  filter();
}

function show(view) {
  current = view;
  for (const v of VIEWS) {
    $(`tab-${v}`).setAttribute("aria-selected", String(v === view));
    $(`tab-${v}`).tabIndex = v === view ? 0 : -1;
    $(`view-${v}`).hidden = v !== view;
  }
  if (location.hash.slice(1) !== view) history.replaceState(null, "", `#${view}`);
  filter();
}

const wanted = () => (VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "board");

function wireFilters() {
  const now = readFilters(location.search);
  for (const k of FILTERS) $(`f-${k}`).value = now[k];
  const set = (filters) => {
    history.replaceState(null, "", `${location.pathname}${writeFilters(location.search, filters)}${location.hash}`);
    shown ? paint(shown) : filter(); // a fresh paint puts folded lanes back the way they start
  };
  const read = () => Object.fromEntries(FILTERS.map((k) => [k, $(`f-${k}`).value.trim()]));
  $("board-filters").addEventListener("input", () => set(read()));
  $("board-filters").addEventListener("submit", (e) => e.preventDefault());
  $("f-clear").addEventListener("click", () => {
    for (const k of FILTERS) $(`f-${k}`).value = "";
    set(read());
    $("f-q").focus();
  });
}

function wireTabs() {
  const bar = document.querySelector(".tabs");
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-view]");
    if (b) show(b.dataset.view);
  });
  bar.addEventListener("keydown", (e) => {
    const i = VIEWS.indexOf(current);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: VIEWS.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    show(VIEWS[(next + VIEWS.length) % VIEWS.length]);
    $(`tab-${current}`).focus();
  });
}

function start() {
  const status = $("board-status");
  let busy = false;
  let snap = null;
  try { snap = JSON.parse($("board-data").textContent); } catch { /* a broken snapshot only means no first paint */ }
  // fresh: true skips the cache (the Refresh button). The page load and the timer accept a copy up to ten minutes old.
  async function refresh({ fresh = false } = {}) {
    if (busy) return;
    busy = true;
    status.textContent = "Reading GitHub…";
    try {
      const data = await readBoard({ fetch: (...a) => fetch(...a), repo: REPO, storage: storage(), snapshot: snap, maxAge: fresh ? 0 : TEN_MINUTES });
      paint(data);
      $("board-at").textContent = `${data.from === "cache" ? "Cached" : "Live"}, read ${new Date(data.at).toLocaleTimeString()}`;
      status.textContent = "";
    } catch (e) {
      status.textContent = `Showing the last copy: ${e.message}.`;
    } finally {
      busy = false;
    }
  }
  wireTabs();
  wireFilters();
  if (snap) paint(snap);
  $("board-refresh").addEventListener("click", () => refresh({ fresh: true }));
  addEventListener("hashchange", () => show(wanted()));
  show(wanted());
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, EVERY);
}

start();
