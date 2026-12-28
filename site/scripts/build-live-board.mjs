// Writes site/board.html: the live board. The page reads GitHub Issues in the browser when it opens and every
// ten minutes. A snapshot taken at build time is embedded too, so the board shows something if GitHub is out of
// reach. Stories are issues labelled "story"; tasks are their sub-issues. Rules: site/scripts/board-rules.mjs.
// Uses the same page shell and theme as the product page.
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SITE_DIR, REPO, shell } from "./board-data.mjs";
import { client } from "./board-github.mjs";
import { boardHtml, backlogHtml, esc } from "./board-view.mjs";
import { productHtml, parseGoals } from "./board-product.mjs";
import { progressRowHtml, factsHtml, pullsHtml } from "./board-tech.mjs";
import { LANES } from "./board-rules.mjs";

const ROADMAP = resolve(SITE_DIR, "..", "docs", "ROADMAP.md");
const TABS = [["board", "Board"], ["backlog", "Backlog"], ["pulls", "Pull requests"]];
const TYPES = ["Story", "Bug", "Spike", "Enhancement"];
const RULES = `<details class="how box"><summary>How the board works</summary><div class="rules">
<p><b>Columns are states.</b> New, Active, Resolved and Closed, the Agile process states. A story is Active once it carries <code>state: active</code> or a task has started; Resolved when it carries <code>state: resolved</code>.</p>
<p><b>Closed needs every task done.</b> A story closed with an open task shows in Resolved, flagged, and the board-rules workflow reopens it with a comment.</p>
<p><b>Automation.</b> When a task gets <code>doing</code> or closes, its story becomes Active. When the last task closes, the workflow closes the story. Write <code>Closes #N</code> in a pull request body to close a task on merge.</p>
<p><b>Lanes are areas.</b> Product, Quality, Platform, Debt and Docs, from the <code>lane:</code> label. An issue with no lane is tagged Needs a lane. The sprint is the issue’s milestone.</p>
<p><b>Children.</b> Tasks and test cases are sub-issues. A test case is labelled <code>test</code>: closed is Passed, <code>test: failed</code> is Failed, open is Not run.</p>
<p><b>Assigned agent.</b> An <code>agent: name</code> label, since agents are not GitHub accounts. With no label, the first assignee shows.</p>
<p><b>WIP limits</b> are soft: Active 4, Resolved 3. The count turns red when a column runs over.</p>
</div></details>`;

export const REPO_SLUG = REPO.replace("https://github.com/", "");

// "<" is escaped so no issue title can close the script tag the JSON sits in.
const embed = (data) => JSON.stringify(data).replace(/</g, "\\u003c");

const readGoals = () => parseGoals(readFileSync(ROADMAP, "utf8"));
const json = (id, value) => `<script type="application/json" id="${id}">${embed(value)}</script>`;

function firstPaint(snapshot, goals, now) {
  if (!snapshot) return { product: "", progress: "", facts: "", board: "", backlog: "", pulls: "" };
  const data = { ...snapshot, goals };
  return { product: productHtml(data, now), progress: progressRowHtml(data), facts: factsHtml(data, now), board: boardHtml(data), backlog: backlogHtml(data, now), pulls: pullsHtml(data) };
}

const viewButton = (view, label, on) => `<button type="button" id="btn-${view}" data-mode="${view}" aria-pressed="${on}">${label}</button>`;
const tab = ([id, label], i) => `<button role="tab" type="button" id="tab-${id}" aria-controls="view-${id}" aria-selected="${!i}" tabindex="${i ? -1 : 0}" data-view="${id}">${label}</button>`;
const pick = (id, label, options) => `<label>${label}<select id="f-${id}" data-filter="${id}"><option value="">All</option>${options.map((o) => `<option>${o}</option>`).join("")}</select></label>`;
const chip = (value, i) => `<button type="button" class="pill" data-type="${i ? value : ""}" aria-pressed="${!i}">${value}</button>`;

function filterForm(goals) {
  return `<form id="board-filters" class="filters" role="search" aria-label="Filter the board and the backlog">
    <div class="pills" role="group" aria-label="Type">${["All", ...TYPES].map(chip).join("")}</div>
    <input id="f-type" data-filter="type" type="hidden">
    <label>Search<input id="f-q" data-filter="q" type="search" placeholder="Title or number" autocomplete="off"></label>
    ${pick("lane", "Lane", [...LANES, "Unplanned", "Expedite"])}
    ${pick("goal", "Goal", goals.map((g) => g.id))}
    <button id="f-clear" class="btn" type="button" hidden>Clear</button>
    <output id="f-count" for="f-q f-goal f-lane"></output>
  </form>`;
}

export function render({ snapshot, now = new Date(), goals = readGoals() }) {
  const views = firstPaint(snapshot, goals, now);
  const atText = snapshot ? `Showing the copy from ${esc(new Date(snapshot.at).toUTCString())}.` : "Reading GitHub Issues.";
  const panel = (id, i, extra = "") => `<section id="view-${id}" role="tabpanel" aria-labelledby="tab-${id}" class="view" tabindex="0"${i ? " hidden" : ""}><div id="body-${id}">${views[id]}</div>${extra}</section>`;
  const main = `  <section class="bhero" aria-label="Introduction">
    <div>
      <h1 id="board-title">How Homeport is going</h1>
      <p class="lede" id="board-at">${atText}</p>
    </div>
    <div class="controls">
      <div class="switch" role="group" aria-label="View">${viewButton("product", "Product", true)}${viewButton("tech", "Tech", false)}</div>
      <button id="board-refresh" class="btn" type="button">Refresh</button>
    </div>
  </section>
  <p id="board-status" class="status" role="status"></p>
  <div id="board-views">
    <div id="mode-product" class="mode">${views.product}</div>
    <div id="mode-tech" class="mode" hidden>
      <div id="tech-progress">${views.progress}</div>
      <div id="tech-facts">${views.facts}</div>
      <div class="tabs" role="tablist" aria-label="Board views">${TABS.map(tab).join("")}</div>
      ${filterForm(goals)}
      ${panel("board", 0, RULES)}
      ${panel("backlog", 1)}
      ${panel("pulls", 2)}
    </div>
  </div>
  <noscript><p class="status">This board needs JavaScript to read GitHub. The issues are at <a href="${REPO}/issues">GitHub Issues</a>.</p></noscript>
  <p class="boardfoot">Source: <a href="${REPO}/issues">GitHub Issues</a>. Move work there; this page follows within 10 minutes. Rules: <a href="${REPO}/blob/main/site/scripts/board-rules.mjs">board-rules.mjs</a>. This is the only current board. The markdown board of the closed first iteration is kept as an <a href="iteration.html">archive</a>.</p>
  ${json("board-data", snapshot || null)}
  ${json("board-goals", goals)}`;
  return shell({
    title: "Board",
    description: "Homeport's live scrum board: the backlog, the sprint, stories and tasks, read from GitHub Issues.",
    active: "board.html", skipTo: "board-views", main, entry: "src/board-page.js",
  });
}

// The short merge commit of recent pull requests. The page never asks for these, so they cost no anonymous request.
async function mergeShas(github) {
  try {
    const list = await github.call("/pulls?state=closed&sort=updated&direction=desc&per_page=50");
    return Object.fromEntries(list.filter((p) => p.merged_at && p.merge_commit_sha).map((p) => [p.number, p.merge_commit_sha.slice(0, 7)]));
  } catch {
    return {};
  }
}

// Takes a snapshot when GitHub answers within ten seconds; otherwise the page starts empty and loads live.
export async function snapshot({ fetchImpl = globalThis.fetch, token = process.env.GITHUB_TOKEN || "" } = {}) {
  if (process.env.BOARD_OFFLINE || !fetchImpl) return null;
  const timed = (url, init) => fetchImpl(url, { ...init, signal: AbortSignal.timeout(10000) });
  try {
    const github = client({ repo: REPO_SLUG, fetch: timed, token });
    const data = await github.load({ eventPages: 10 }); // back past the start of the sprint, so start dates do not drift
    return { ...data, shas: await mergeShas(github) };
  } catch (e) {
    console.log(`board: no snapshot (${e.message}); the page will load live`);
    return null;
  }
}

export async function build() {
  const snap = await snapshot();
  writeFileSync(resolve(SITE_DIR, "board.html"), render({ snapshot: snap }));
  console.log(`board: rendered site/board.html${snap ? ` with ${snap.stories.length} stories and ${snap.tasks.length} tasks` : " without a snapshot"}`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) build();
