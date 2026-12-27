// Writes site/board.html: the live board. The page reads GitHub Issues in the browser when it opens and every
// ten minutes. A snapshot taken at build time is embedded too, so the board shows something if GitHub is out of
// reach. Stories are issues labelled "story"; tasks are their sub-issues. Rules: site/scripts/board-rules.mjs.
// Uses the same page shell and theme as the product page.
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SITE_DIR, REPO, shell } from "./board-data.mjs";
import { client } from "./board-github.mjs";
import { boardHtml, backlogHtml, taskboardHtml, dashboardHtml, summaryHtml, leftOutHtml, esc } from "./board-view.mjs";
import { progressHtml } from "./board-progress.mjs";
import { LANES } from "./board-rules.mjs";

export const REPO_SLUG = REPO.replace("https://github.com/", "");

// "<" is escaped so no issue title can close the script tag the JSON sits in.
const embed = (data) => JSON.stringify(data).replace(/</g, "\\u003c");

export function render({ snapshot, now = new Date() }) {
  const views = snapshot
    ? { summary: summaryHtml(snapshot, now), left: leftOutHtml(snapshot), board: boardHtml(snapshot), backlog: backlogHtml(snapshot, now), tasks: taskboardHtml(snapshot), dash: dashboardHtml(snapshot, now), progress: progressHtml(snapshot) }
    : { summary: "", left: "", board: "", backlog: "", tasks: "", dash: "", progress: "" };
  const atText = snapshot ? `Snapshot ${esc(new Date(snapshot.at).toUTCString())}` : "Loading";
  const tab = (view, label, on = false) => `<button role="tab" type="button" id="tab-${view}" aria-controls="view-${view}" aria-selected="${on}" tabindex="${on ? 0 : -1}" data-view="${view}">${label}</button>`;
  const pick = (id, label, options) => `<label>${label}<select id="f-${id}" data-filter="${id}"><option value="">All</option>${options.map((o) => `<option>${o}</option>`).join("")}</select></label>`;
  const main = `  <section class="bhero" aria-label="Introduction">
    <div class="eyebrow"><span><b>●</b> Live from GitHub</span><span>Read only</span><span id="board-at">${atText}</span></div>
    <h1>Homeport <em>board</em></h1>
    <p class="lede">This page shows what is being worked on, what comes next and what is finished.</p>
  </section>
  <section id="board-summary" aria-label="Where things stand">${views.summary}</section>
  <div id="board-left">${views.left}</div>
  <div class="boardbar">
    <div class="tabs" role="tablist" aria-label="Board views">
      ${tab("board", "Board", true)}
      ${tab("backlog", "Backlog")}
      ${tab("tasks", "Taskboard")}
      ${tab("dash", "Story dashboard")}
      ${tab("progress", "Progress")}
      ${tab("rules", "Rules")}
    </div>
    <button id="board-refresh" class="btn" type="button">Refresh</button>
  </div>
  <p class="note">Live from GitHub Issues. Move work on GitHub; this page follows within 10 minutes.</p>
  <p id="board-status" class="status" role="status"></p>
  <form id="board-filters" class="filters" role="search" aria-label="Filter the board and the backlog">
    <label>Search<input id="f-q" data-filter="q" type="search" placeholder="Title or number" autocomplete="off"></label>
    ${pick("goal", "Goal", Array.from({ length: 10 }, (_, i) => `G${i + 1}`))}
    ${pick("lane", "Lane", [...LANES, "Unplanned", "Expedite"])}
    ${pick("type", "Type", ["Story", "Bug", "Spike"])}
    <button id="f-clear" class="btn" type="button" hidden>Clear</button>
    <output id="f-count" for="f-q f-goal f-lane f-type"></output>
  </form>
    <section id="view-board" role="tabpanel" aria-labelledby="tab-board" class="view" tabindex="0">${views.board}</section>
    <section id="view-backlog" role="tabpanel" aria-labelledby="tab-backlog" class="view" tabindex="0" hidden>${views.backlog}</section>
    <section id="view-tasks" role="tabpanel" aria-labelledby="tab-tasks" class="view" tabindex="0" hidden>${views.tasks}</section>
    <section id="view-dash" role="tabpanel" aria-labelledby="tab-dash" class="view" tabindex="0" hidden>${views.dash}</section>
    <section id="view-progress" role="tabpanel" aria-labelledby="tab-progress" class="view" tabindex="0" hidden>${views.progress}</section>
    <section id="view-rules" role="tabpanel" aria-labelledby="tab-rules" class="view" tabindex="0" hidden>
      <h2>How the board behaves</h2>
      <div class="rules">
        <p><b>Only stories move on the board.</b> A story is a GitHub issue labelled <code>story</code>. Tasks show on a story's card as a checklist with a progress bar of closed tasks, the way Azure DevOps rolls up child items. Tasks themselves move on the taskboard.</p>
        <p><b>Columns are states.</b> New, Active, Resolved and Closed, the Agile process states, grouped as Proposed, In progress, Resolved and Completed. A story is Active once it carries <code>state: active</code> or a task has started; Resolved when it carries <code>state: resolved</code>.</p>
        <p><b>Closed needs every task done.</b> A story closed with an open task shows in Resolved, flagged, and the board-rules workflow reopens it with a comment.</p>
        <p><b>Automation.</b> When a task gets <code>doing</code> or closes, its story becomes Active. When the last task closes, the workflow closes the story. Write <code>Closes #N</code> in a pull request body to close a task on merge.</p>
        <p><b>Swim lanes are areas.</b> Product, Quality, Platform, Debt and Docs, from the <code>lane:</code> label. A story labelled <code>P0</code> rides in Expedite, on top. The sprint is the issue's milestone.</p>
        <p><b>Children.</b> Each story is a GitHub issue; its tasks and test cases are sub-issues. A test case is labelled <code>test</code>: closed is Passed, <code>test: failed</code> is Failed, open is Not run. An open test keeps the story out of Closed.</p>
        <p><b>Assigned agent.</b> An <code>agent: name</code> label on the story or child, since agents are not GitHub accounts. With no label, the first assignee shows. On a task, the agent shows only when it differs from the story's.</p>
        <p><b>WIP limits</b> are soft: Active 4, Resolved 3. The count turns red when a column runs over; nothing is blocked. Each column's info mark shows its Definition of Done.</p>
        <p><b>Bugs count too.</b> An issue labelled <code>bug</code> shows even without the <code>story</code> label. Any open issue the board cannot place is named at the top of the page.</p>
      </div>
      <p class="note">Sources: Microsoft Learn pages on the Kanban board, rollup, state categories and work item automation rules.</p>
    </section>
    <noscript><p class="status">This board needs JavaScript to read GitHub. The issues are at <a href="${REPO}/issues?q=label%3Astory">GitHub Issues</a>.</p></noscript>
    <p class="boardfoot">Source: <a href="${REPO}/issues?q=label%3Astory">stories on GitHub Issues</a>. Rules: <a href="${REPO}/blob/main/site/scripts/board-rules.mjs">board-rules.mjs</a>. This is the only current board. The markdown board of the closed first iteration is kept as an <a href="iteration.html">archive</a>.</p>
    <script type="application/json" id="board-data">${snapshot ? embed(snapshot) : "null"}</script>`;
  return shell({
    title: "Board",
    description: "Homeport's live scrum board: the backlog, the sprint, stories and tasks, read from GitHub Issues.",
    active: "board.html", skipTo: "view-board", main, entry: "src/board-page.js",
  });
}

// Takes a snapshot when GitHub answers within ten seconds; otherwise the page starts empty and loads live.
export async function snapshot({ fetchImpl = globalThis.fetch, token = process.env.GITHUB_TOKEN || "" } = {}) {
  if (process.env.BOARD_OFFLINE || !fetchImpl) return null;
  const timed = (url, init) => fetchImpl(url, { ...init, signal: AbortSignal.timeout(10000) });
  try {
    return await client({ repo: REPO_SLUG, fetch: timed, token }).load({ eventPages: 10 }) /* back past the start of the sprint, so start dates do not drift */;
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
