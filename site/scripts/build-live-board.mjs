// Writes site/board.html: the live board. The page reads GitHub Issues in the browser when it opens and every
// ten minutes. A snapshot taken at build time is embedded too, so the board shows something if GitHub is out of
// reach. Stories are issues labelled "story"; tasks are their sub-issues. Rules: site/scripts/board-rules.mjs.
// Uses its own mockup shell (src/board-mockup.js) instead of the main site theme.
import { writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { SITE_DIR, REPO } from "./board-data.mjs";
import { client } from "./board-github.mjs";
import { boardHtml, taskboardHtml, dashboardHtml, esc } from "./board-view.mjs";

export const REPO_SLUG = REPO.replace("https://github.com/", "");

// "<" is escaped so no issue title can close the script tag the JSON sits in.
const embed = (data) => JSON.stringify(data).replace(/</g, "\\u003c");

export function render({ snapshot, now = new Date() }) {
  const views = snapshot
    ? { board: boardHtml(snapshot), tasks: taskboardHtml(snapshot), dash: dashboardHtml(snapshot, now) }
    : { board: "", tasks: "", dash: "" };
  const atText = snapshot ? `Snapshot ${esc(new Date(snapshot.at).toUTCString())}` : "Loading";
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Homeport board</title>
  <meta name="description" content="Homeport's live scrum board: stories and tasks read from GitHub Issues, with a taskboard and a story dashboard.">
  <meta name="color-scheme" content="light dark">
  <link rel="icon" href="brand/homeport-mark.svg" type="image/svg+xml">
</head>
<body>
  <a class="skip" href="#view-board">Skip to the board</a>
  <header>
    <h1>Homeport board</h1>
    <p class="sub">Stories move across the board. Tasks move on the taskboard. A story reaches Closed only when every task under it is done.</p>
    <nav class="tabs" role="tablist" aria-label="Board views">
      <button role="tab" id="tab-board" aria-controls="view-board" aria-selected="true" data-view="board">Board</button>
      <button role="tab" id="tab-tasks" aria-controls="view-tasks" aria-selected="false" data-view="tasks">Taskboard</button>
      <button role="tab" id="tab-dash" aria-controls="view-dash" aria-selected="false" data-view="dash">Story dashboard</button>
      <button role="tab" id="tab-rules" aria-controls="view-rules" aria-selected="false" data-view="rules">Rules</button>
      <button id="board-refresh" type="button">Refresh</button>
    </nav>
  </header>
  <main>
    <div class="note-bar">
      <p class="note">Live from GitHub Issues. Move work on GitHub; this page follows within 10 minutes.</p>
      <p class="note" id="board-at">${atText}</p>
    </div>
    <p id="board-status" class="status" role="status"></p>
    <section id="view-board" role="tabpanel" aria-labelledby="tab-board" class="view">${views.board}</section>
    <section id="view-tasks" role="tabpanel" aria-labelledby="tab-tasks" class="view" hidden>${views.tasks}</section>
    <section id="view-dash" role="tabpanel" aria-labelledby="tab-dash" class="view" hidden>${views.dash}</section>
    <section id="view-rules" role="tabpanel" aria-labelledby="tab-rules" class="view" hidden>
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
      </div>
      <p class="note">Sources: Microsoft Learn pages on the Kanban board, rollup, state categories and work item automation rules.</p>
    </section>
    <noscript><p class="status">This board needs JavaScript to read GitHub. The issues are at <a href="${REPO}/issues?q=label%3Astory">GitHub Issues</a>.</p></noscript>
    <p class="boardfoot">Source: <a href="${REPO}/issues?q=label%3Astory">stories on GitHub Issues</a>. Rules: <a href="${REPO}/blob/main/site/scripts/board-rules.mjs">board-rules.mjs</a>. This is the only current board. The markdown board of the closed first iteration is kept as an <a href="iteration.html">archive</a>. <a href="index.html">Homeport site</a>.</p>
    <script type="application/json" id="board-data">${snapshot ? embed(snapshot) : "null"}</script>
  </main>
  <script type="module" src="src/board-mockup.js"></script>
</body>
</html>
`;
}

// Takes a snapshot when GitHub answers within ten seconds; otherwise the page starts empty and loads live.
export async function snapshot({ fetchImpl = globalThis.fetch, token = process.env.GITHUB_TOKEN || "" } = {}) {
  if (process.env.BOARD_OFFLINE || !fetchImpl) return null;
  const timed = (url, init) => fetchImpl(url, { ...init, signal: AbortSignal.timeout(10000) });
  try {
    return await client({ repo: REPO_SLUG, fetch: timed, token }).load({ eventPages: 3 });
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
