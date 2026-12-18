// Writes site/board.html: the live board. The page reads GitHub Issues in the browser when it opens and every
// ten minutes. A snapshot taken at build time is embedded too, so the board shows something if GitHub is out of
// reach. Stories are issues labelled "story"; tasks are their sub-issues. Rules: site/scripts/board-rules.mjs.
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SITE_DIR, REPO, shell } from "./board-data.mjs";
import { client } from "./board-github.mjs";
import { boardHtml, taskboardHtml, dashboardHtml, esc } from "./board-view.mjs";

export const REPO_SLUG = REPO.replace("https://github.com/", "");

// "<" is escaped so no issue title can close the script tag the JSON sits in.
const embed = (data) => JSON.stringify(data).replace(/</g, "\\u003c");

export function render({ snapshot, now = new Date() }) {
  const views = snapshot
    ? { board: boardHtml(snapshot), tasks: taskboardHtml(snapshot), dash: dashboardHtml(snapshot, now) }
    : { board: "", tasks: "", dash: "" };
  const main = `  <section class="bhero" aria-label="Introduction">
    <div class="eyebrow"><span><b>●</b> Live from GitHub Issues</span><span id="board-at">${snapshot ? `Snapshot ${esc(new Date(snapshot.at).toUTCString())}` : "Loading"}</span></div>
    <h1>Scrum <em>board</em></h1>
    <p class="lede">Laid out like Azure Boards: stories move across state columns in swim lanes, their tasks move on the taskboard. A story reaches Closed only when every task and test under it is done.</p>
  </section>
  <div class="tabs" role="tablist" aria-label="Board views">
    <button role="tab" id="tab-board" aria-controls="view-board" aria-selected="true" data-view="board">Board</button>
    <button role="tab" id="tab-tasks" aria-controls="view-tasks" aria-selected="false" data-view="tasks">Taskboard</button>
    <button role="tab" id="tab-dash" aria-controls="view-dash" aria-selected="false" data-view="dash">Story dashboard</button>
    <button role="tab" id="tab-rules" aria-controls="view-rules" aria-selected="false" data-view="rules">Rules</button>
    <button id="board-refresh" type="button">Refresh</button>
  </div>
  <p id="board-status" class="status" role="status"></p>
  <section id="view-board" role="tabpanel" aria-labelledby="tab-board" class="view">${views.board}</section>
  <section id="view-tasks" role="tabpanel" aria-labelledby="tab-tasks" class="view" hidden>${views.tasks}</section>
  <section id="view-dash" role="tabpanel" aria-labelledby="tab-dash" class="view" hidden>${views.dash}</section>
  <section id="view-rules" role="tabpanel" aria-labelledby="tab-rules" class="view" hidden>
    <div class="panel rules">
      <p><b>Only stories move on the board.</b> A story is a GitHub issue labelled <code>story</code>. Its tasks are its sub-issues, shown on the card as a checklist with a progress bar of closed tasks.</p>
      <p><b>Columns are states.</b> New, Active, Resolved and Closed. A story is Active once it carries <code>state: active</code> or a task has started; Resolved when it carries <code>state: resolved</code>.</p>
      <p><b>Closed needs every task done.</b> A story closed with an open task shows in Resolved, flagged, and the board-rules workflow reopens it with a comment.</p>
      <p><b>Automation.</b> When a task gets <code>doing</code> or closes, its story becomes Active. When the last task closes, the workflow closes the story.</p>
      <p><b>Tasks close with their pull request.</b> Write <code>Closes #N</code> in the PR body and the task closes when the PR merges.</p>
      <p><b>Swim lanes</b> come from the <code>lane:</code> label: Product, Quality, Platform, Debt, Docs. A story labelled <code>P0</code> rides in Expedite, on top. The sprint is the issue's milestone.</p>
      <p><b>Children.</b> A story is the parent; its tasks and test cases are its sub-issues. A test case is a sub-issue labelled <code>test</code>: closed is Passed, <code>test: failed</code> is Failed, open is Not run. An open test keeps the story out of Closed, like an open task.</p>
      <p><b>Assigned agent.</b> An <code>agent: name</code> label on the story or child, since agents are not GitHub accounts. With no label, the first assignee shows.</p>
      <p><b>WIP limits</b> are soft, as in Azure Boards: Active 4, Resolved 3. The count turns red when a column runs over; nothing is blocked. Each column's info mark shows its Definition of Done.</p>
    </div>
  </section>
  <noscript><p class="status">This board needs JavaScript to read GitHub. The issues are at <a href="${REPO}/issues?q=label%3Astory">GitHub Issues</a>.</p></noscript>
  <p class="boardfoot">Source: <a href="${REPO}/issues?q=label%3Astory">stories on GitHub Issues</a>. Rules: <a href="${REPO}/blob/main/site/scripts/board-rules.mjs">board-rules.mjs</a>. This is the only current board. The markdown board of the closed first iteration is kept as an <a href="iteration.html">archive</a>.</p>
  <script type="application/json" id="board-data">${snapshot ? embed(snapshot) : "null"}</script>`;
  return shell({
    title: "Scrum board",
    description: "Homeport's live scrum board: stories and tasks read from GitHub Issues, Azure DevOps style, with a taskboard and a story dashboard.",
    active: "board.html", skipTo: "view-board", main,
  });
}

// Takes a snapshot when GitHub answers within ten seconds; otherwise the page starts empty and loads live.
export async function snapshot({ fetchImpl = globalThis.fetch, token = process.env.GITHUB_TOKEN || "" } = {}) {
  if (process.env.BOARD_OFFLINE || !fetchImpl) return null;
  const timed = (url, init) => fetchImpl(url, { ...init, signal: AbortSignal.timeout(10000) });
  try {
    return await client({ repo: REPO_SLUG, fetch: timed, token }).load({ eventPages: 5 });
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
