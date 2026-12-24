// Wires the live board page: tabs, the first paint from the build-time snapshot, then a live read of GitHub
// on open, on Refresh and every ten minutes. Does nothing on pages without the board (the archived iteration review).
import { readBoard, TEN_MINUTES } from "../scripts/board-load.mjs";
import { boardHtml, taskboardHtml, dashboardHtml } from "../scripts/board-view.mjs";

const REPO = "veeresh-bikkaneti/homeport";
const EVERY = 10 * 60 * 1000; // one read is about 6 anonymous requests; the cache and this timer keep an hour under GitHub's 60
const $ = (id) => document.getElementById(id);
const VIEWS = ["board", "tasks", "dash", "rules"];

function paint(data) {
  $("view-board").innerHTML = boardHtml(data);
  $("view-tasks").innerHTML = taskboardHtml(data);
  $("view-dash").innerHTML = dashboardHtml(data, new Date());
}

function show(view) {
  for (const v of VIEWS) {
    $(`tab-${v}`).setAttribute("aria-selected", String(v === view));
    $(`view-${v}`).hidden = v !== view;
  }
  if (location.hash.slice(1) !== view) history.replaceState(null, "", `#${view}`);
}

function start() {
  if (!$("view-board")) return;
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
      const data = await readBoard({ fetch: (...a) => fetch(...a), repo: REPO, storage: localStorage, snapshot: snap, maxAge: fresh ? 0 : TEN_MINUTES });
      paint(data);
      $("board-at").textContent = `${data.from === "cache" ? "Cached" : "Live"}, read ${new Date(data.at).toLocaleTimeString()}`;
      status.textContent = "";
    } catch (e) {
      status.textContent = `Showing the last copy: ${e.message}.`;
    } finally {
      busy = false;
    }
  }
  if (snap && !$("view-board").innerHTML.trim()) paint(snap);
  document.querySelector(".tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-view]");
    if (b) show(b.dataset.view);
  });
  $("board-refresh").addEventListener("click", () => refresh({ fresh: true }));
  addEventListener("hashchange", () => show(VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "board"));
  show(VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "board");
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, EVERY);
}

start();
