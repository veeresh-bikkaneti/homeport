// Wires the live board page: the Product | Tech switch, the Tech tabs and filters, the first paint from the
// build-time snapshot, then a live read of GitHub on open, on Refresh and every ten minutes.
import { readBoard, TEN_MINUTES } from "../scripts/board-load.mjs";
import { boardHtml, backlogHtml } from "../scripts/board-view.mjs";
import { productHtml } from "../scripts/board-product.mjs";
import { progressRowHtml, factsHtml, pullsHtml } from "../scripts/board-tech.mjs";
import { FILTERS, readFilters, writeFilters, isFiltering, applyFilters } from "../scripts/board-filter.mjs";
import { readRoute, writeRoute, isRoute, TABS, VIEW_KEY, TITLES } from "../scripts/board-route.mjs";

const REPO = "veeresh-bikkaneti/homeport";
const EVERY = 10 * 60 * 1000; // one read is about 6 anonymous requests (issue pages plus releases); the cache and this timer keep an hour under GitHub's 60
const $ = (id) => document.getElementById(id);
const FILTERED = ["board", "backlog"]; // the tabs the filter row works on

let route = { view: "product", tab: "board" };
let shown = null; // the data on screen
let readAt = ""; // when the live read on screen was made
// The entrance motion runs this long (the longest animation, 0.9s, plus the last card's 0.18s delay). A live read
// that lands sooner waits, so a fast read from the cache does not repaint the page and cut the motion off.
const ENTRANCE_MS = 1100;
let calmAt = 0;
let pending = 0;

function age() {
  if (!readAt) return;
  const n = Math.max(0, Math.round((Date.now() - new Date(readAt)) / 60000));
  $("board-at").textContent = `Read live from GitHub Issues ${n} minute${n === 1 ? "" : "s"} ago.`;
}

// A browser that blocks site data throws on the first touch of localStorage. No storage only means no cache.
function storage() {
  try { return localStorage; } catch { return null; }
}

const stored = () => { try { return storage()?.getItem(VIEW_KEY) || ""; } catch { return ""; } };
const remember = (view) => { try { storage()?.setItem(VIEW_KEY, view); } catch { /* not remembered, still shown */ } };
const parse = (id) => { try { return JSON.parse($(id).textContent); } catch { return null; } };

function chips(type) {
  for (const b of $("board-filters").querySelectorAll(".pill")) b.setAttribute("aria-pressed", String(b.dataset.type === type));
}

function filter() {
  const filters = readFilters(location.search);
  chips(filters.type);
  $("board-filters").hidden = !FILTERED.includes(route.tab);
  if (!FILTERED.includes(route.tab)) return;
  const { shown: n, total } = applyFilters($(`body-${route.tab}`), filters);
  $("f-clear").hidden = !isFiltering(filters);
  $("f-count").textContent = isFiltering(filters) ? `Showing ${n} of ${total}` : "";
}

function paint(data) {
  shown = data;
  // A repaint is not an entrance: without this every refresh and keystroke would replay the motion.
  for (const id of ["mode-product", "mode-tech", ...TABS.map((t) => `view-${t}`)]) $(id).classList?.remove("enter");
  const now = new Date();
  $("mode-product").innerHTML = productHtml(data, now);
  $("tech-progress").innerHTML = progressRowHtml(data);
  $("tech-facts").innerHTML = factsHtml(data, now);
  $("body-board").innerHTML = boardHtml(data);
  $("body-backlog").innerHTML = backlogHtml(data, now);
  $("body-pulls").innerHTML = pullsHtml(data);
  filter();
}

// The entrance animation replays once: drop the class, let the browser notice, put it back.
function enter(el) {
  el.classList?.remove("enter");
  void el.offsetWidth;
  el.classList?.add("enter");
  const still = globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  calmAt = still ? 0 : Date.now() + ENTRANCE_MS;
}

// Paints a live read now, or once the entrance motion has finished.
function paintSoon(data, then) {
  clearTimeout(pending);
  const done = () => { paint(data); then(); };
  const wait = calmAt - Date.now();
  if (wait > 0) pending = setTimeout(done, wait);
  else done();
}

function show(next) {
  const changed = next.view !== route.view ? $(`mode-${next.view}`) : next.tab !== route.tab ? $(`view-${next.tab}`) : null;
  route = next;
  for (const v of ["product", "tech"]) $(`mode-${v}`).hidden = v !== route.view;
  for (const v of ["product", "tech"]) $(`btn-${v}`).setAttribute("aria-pressed", String(v === route.view));
  for (const t of TABS) {
    $(`tab-${t}`).setAttribute("aria-selected", String(t === route.tab));
    $(`tab-${t}`).tabIndex = t === route.tab ? 0 : -1;
    $(`view-${t}`).hidden = t !== route.tab;
  }
  $("board-title").textContent = TITLES[route.view];
  if (changed) enter(changed);
  filter();
}

function go(next) {
  remember(next.view);
  history.replaceState(null, "", writeRoute(next));
  show(next);
}

function wireFilters() {
  const now = readFilters(location.search);
  for (const k of FILTERS) $(`f-${k}`).value = now[k];
  const set = (filters) => {
    history.replaceState(null, "", `${location.pathname}${writeFilters(location.search, filters)}${location.hash}`);
    shown ? paint(shown) : filter(); // a fresh paint puts folded cards back the way they start
  };
  const read = () => Object.fromEntries(FILTERS.map((k) => [k, $(`f-${k}`).value.trim()]));
  $("board-filters").addEventListener("input", () => set(read()));
  $("board-filters").addEventListener("submit", (e) => e.preventDefault());
  $("board-filters").addEventListener("click", (e) => {
    const chip = e.target.closest(".pill");
    if (!chip) return;
    $("f-type").value = chip.dataset.type;
    set(read());
  });
  $("f-clear").addEventListener("click", () => {
    for (const k of FILTERS) $(`f-${k}`).value = "";
    set(read());
    $("f-q").focus();
  });
}

function wireSwitch() {
  document.querySelector(".switch").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-mode]");
    if (b) go({ ...route, view: b.dataset.mode });
  });
  const bar = document.querySelector(".tabs");
  bar.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-view]");
    if (b) go({ view: "tech", tab: b.dataset.view });
  });
  bar.addEventListener("keydown", (e) => {
    const i = TABS.indexOf(route.tab);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    go({ view: "tech", tab: TABS[(next + TABS.length) % TABS.length] });
    $(`tab-${route.tab}`).focus();
  });
}

function start() {
  const status = $("board-status");
  let busy = false;
  const snap = parse("board-data");
  const goals = parse("board-goals") || [];
  // A read that could not get releases keeps the build's; merge commits only ever come from the build.
  const full = (data) => ({ ...data, goals, shas: snap?.shas || {}, releases: data.releases || snap?.releases || [], pulls: data.pulls || snap?.pulls || [] });
  // fresh: true skips the cache (the Refresh button). The page load and the timer accept a copy up to ten minutes old.
  async function refresh({ fresh = false } = {}) {
    if (busy) return;
    busy = true;
    status.textContent = "Reading GitHub…";
    try {
      const data = await readBoard({ fetch: (...a) => fetch(...a), repo: REPO, storage: storage(), snapshot: snap, maxAge: fresh ? 0 : TEN_MINUTES });
      paintSoon(full(data), () => { readAt = data.at; age(); });
      status.textContent = "";
    } catch (e) {
      status.textContent = `Showing the last copy: ${e.message}.`;
    } finally {
      busy = false;
    }
  }
  wireSwitch();
  wireFilters();
  if (snap) paint(full(snap));
  $("board-refresh").addEventListener("click", () => refresh({ fresh: true }));
  // Other fragments, such as the skip link's, leave the view alone.
  addEventListener("hashchange", () => { if (isRoute(location.hash)) show(readRoute(location.hash, stored())); });
  show(readRoute(location.hash, stored()));
  enter($(`mode-${route.view}`));
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, EVERY);
  setInterval(age, 60 * 1000);
}

start();
