// The Tech view's board and backlog as HTML strings, plus the helpers every board view shares. The Product view is
// board-product.mjs and the progress row, facts and pull requests are board-tech.mjs.
// Pure: data in, markup out. Every value from GitHub goes through esc(), so an issue title is text, never markup.
import { COLUMNS, LANES, WIP, DOD, tasksOf, rollup, taskColumn, storyColumn, flagOf, swimlaneOf, laneOf, agentOf, testOutcome, isOpen, has } from "./board-rules.mjs";

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// An issue title as HTML: escaped first, then `code` marks become <code>, the way GitHub shows them.
export const titleHtml = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
const mark = { Done: "✓", Doing: "▸", "To do": "○" };
export const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }) : "");
export const link = (i) => `<a href="${esc(i.html_url)}">#${esc(i.number)}</a>`;

// The story's children: its tasks and its test cases (both are sub-issues). The Done rule counts every child.
export const kidsOf = (story, data) => [...tasksOf(story, data.tasks || []), ...tasksOf(story, data.tests || [])];

const initials = (name) => esc((name.match(/[A-Za-z0-9]/g) || ["?"]).slice(0, 2).join("").toUpperCase());
export const avatar = (name, size = "") => name
  ? `<span class="who${size}" title="Assigned to ${esc(name)}"><span class="av" style="--h:${[...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7)}" aria-hidden="true">${initials(name)}</span><span class="nm">${esc(name)}</span></span>`
  : `<span class="who${size} none" title="Nobody holds it yet"><span class="av" aria-hidden="true">?</span><span class="nm">Unassigned</span></span>`;

const agentText = (name) => name
  ? `<span class="who" title="Assigned to ${esc(name)}">${esc(name)}</span>`
  : `<span class="who" title="Nobody holds it yet">Unassigned</span>`;

// On a task row, show the agent only when it differs from the story's.
const childAgent = (task, storyAgent) => {
  const a = agentOf(task);
  return a && a !== storyAgent ? `<span class="who-sm" title="Assigned to ${esc(a)}">${esc(a)}</span>` : "";
};

// What kind of work an item is, and the goal and size its labels name. The filters read the same values.
export const typeOf = (s) => (has(s, "bug") ? "Bug" : has(s, "spike") ? "Spike" : has(s, "enhancement") && !has(s, "story") ? "Enhancement" : "Story");
export const goalIdOf = (s) => (s.labels || []).map((l) => /^goal: (G\d+)$/.exec(l)?.[1]).find(Boolean) || "";
export const sizeOf = (s) => ["S", "M", "L"].find((z) => has(s, `size: ${z}`)) || "";
const itemData = (s) => `data-item data-type="${typeOf(s)}" data-lane="${esc(swimlaneOf(s))}" data-goal="${goalIdOf(s)}"`;
const goalTag = (id) => (id ? `<span class="gchip" style="--gh:${((Number(id.slice(1)) - 1) * 53 + 170) % 360}" title="Goal ${id}, see the Product page">${id}</span>` : "");
const chips = (s) => `<p class="chips"><span class="type">${typeOf(s)}</span>${goalTag(goalIdOf(s))}${sizeOf(s) ? `<span class="chip" title="Relative size">Size ${sizeOf(s)}</span>` : ""}${has(s, "P0") ? `<span class="chip hot">P0</span>` : ""}${laneOf(s) === "Unplanned" ? `<span class="chip hot">Needs a lane</span>` : `<span class="chip">${esc(laneOf(s))}</span>`}${isOpen(s) && has(s, "ready") ? `<span class="chip go">Ready</span>` : ""}</p>`;

export function storyCard(story, tasks, tests = []) {
  const kids = [...tasks, ...tests];
  const r = rollup(kids), flag = flagOf(story, kids), col = storyColumn(story, kids);
  const sa = agentOf(story);
  const passed = tests.filter((t) => testOutcome(t) === "Passed").length;
  const failed = tests.filter((t) => testOutcome(t) === "Failed").length;
  // A finished card stays short: its count is enough, and the checklist is one click away on GitHub.
  const taskList = tasks.length && col !== "Closed"
    ? `<ul>${tasks.map((t) => { const tc = taskColumn(t); const who = childAgent(t, sa); return `<li class="${tc === "Done" ? "d" : ""}" data-col="${esc(tc)}"><span aria-hidden="true">${mark[tc]}</span> ${titleHtml(t.title)}${who ? ` · ${who}` : ""}</li>`; }).join("")}</ul>`
    : "";
  const testsLine = tests.length
    ? `<p class="tests">Tests: ${passed}/${tests.length} tests passed${failed ? ` · <span class="flag">${failed} failed</span>` : ""}</p>`
    : "";
  const openCount = !kids.length
    ? progressText(r, col === "Closed")
    : r.open
      ? `<span class="${col === "Resolved" || flag ? "flag" : ""}">${r.open} open</span>`
      : `${r.done}/${r.total} tasks done`;
  return `<li class="story" id="story-${esc(story.number)}" data-col="${esc(col)}" ${itemData(story)}>
  ${chips(story)}
  <h3><span class="id">#${esc(story.number)}</span> ${titleHtml(story.title)}</h3>
  ${r.total ? `<div class="bar" role="img" aria-label="${r.done} of ${r.total} children done"><i style="width:${r.pct}%"></i></div>` : ""}
  ${taskList}${testsLine}
  <div class="meta"><span class="meta-left"><span>${openCount}</span>${agentText(sa)}</span><a class="open-link" href="${esc(story.html_url)}">Open #${esc(story.number)}</a></div>
  ${flag ? `<p class="meta"><span class="${isOpen(story) ? "good" : "flag"}">${esc(flag)}</span></p>` : ""}
</li>`;
}

const newestFirst = (a, b) => String(b.closed_at || "").localeCompare(String(a.closed_at || ""));
const loose = (i) => !i.parent_issue_url && !has(i, "task") && !has(i, "test") && (isOpen(i) || (has(i, "enhancement") && i.state_reason !== "not_planned"));

// What the board shows: stories and bugs, plus every other open issue and finished enhancement, so none goes missing.
export function itemsOf(data) {
  const known = new Set(data.stories.map((s) => s.number));
  return [...data.stories, ...(data.all || []).filter((i) => !known.has(i.number) && loose(i))];
}

export const placedOf = (data) => itemsOf(data).map((s) => {
  const tasks = tasksOf(s, data.tasks || []), tests = tasksOf(s, data.tests || []);
  return { s, tasks, tests, col: storyColumn(s, [...tasks, ...tests]) };
});

export const finishedOf = (data) => placedOf(data).filter((p) => p.col === "Closed").map((p) => p.s).sort(newestFirst);

const EMPTY = {
  New: "Nothing is waiting. A new issue lands here.",
  Active: "Nothing is active. Work gets here when a task starts or the issue gets state: active.",
  Resolved: "Nothing is resolved. Work gets here when the code is in and a last task or check is left.",
  Closed: "Nothing is closed yet. Work gets here when every task and test under it is closed.",
};
const SHOWN = 5;

function cards(here, col) {
  const list = col === "Closed" ? [...here].sort((a, b) => newestFirst(a.s, b.s)) : here;
  if (!list.length) return `<p class="empty">${EMPTY[col]}</p>`;
  const ul = (items) => `<ul class="stories">${items.map((p) => storyCard(p.s, p.tasks, p.tests)).join("")}</ul>`;
  if (col !== "Closed" || list.length <= SHOWN) return ul(list);
  return `${ul(list.slice(0, SHOWN))}<details class="more"><summary>Show all ${list.length}</summary>${ul(list.slice(SHOWN))}</details>`;
}

function laneBars(placed) {
  const rows = [...LANES, "Unplanned"].map((lane) => {
    const mine = placed.filter((p) => laneOf(p.s) === lane);
    if (!mine.length) return "";
    const done = mine.filter((p) => p.col === "Closed").length, pct = Math.round((100 * done) / mine.length);
    return `<li><span>${lane === "Unplanned" ? "No lane" : lane}</span><span class="track" aria-hidden="true"><i class="fill" style="width:${pct}%"></i></span><span class="num">${pct}% done: ${done} of ${mine.length}</span></li>`;
  }).join("");
  return `<section class="lanes box"><h2>Done and open, by lane</h2><ul class="bars">${rows}</ul></section>`;
}

function column(placed, [col, group]) {
  const here = placed.filter((p) => p.col === col), lim = WIP[col];
  const count = lim ? `<b class="wip${here.length > lim ? " over" : ""}" title="Soft WIP limit ${lim}">${here.length} of ${lim}</b>` : `<b class="wip">${here.length}</b>`;
  return `<section class="column" data-col="${col}" aria-label="${col}"><div class="colh" data-col="${col}"><h3>${col}</h3> ${count}<details class="dod"><summary aria-label="Definition of Done for ${col}">ⓘ</summary><p>${esc(DOD[col])}</p></details><small>${group}</small></div>${cards(here, col)}</section>`;
}

export function boardHtml(data) {
  const placed = placedOf(data);
  return `${laneBars(placed)}<div class="columns">${COLUMNS.map((c) => column(placed, c)).join("")}</div>`;
}

// The sprint is an open milestone, not a count of open stories, so it survives all its stories closing: the open
// milestone with the nearest due date that is not past, else the latest due date. Null when no milestone exists.
export function sprintOf({ stories }, now = new Date()) {
  const today = now.toISOString().slice(0, 10);
  const byTitle = new Map();
  for (const s of stories) if (s.milestone) byTitle.set(s.milestone.title, s.milestone);
  const all = [...byTitle.values()];
  const open = all.filter((m) => (m.state || "open") === "open");
  const pool = open.length ? open : all;
  if (!pool.length) return null;
  const due = (m) => (m.due_on || "9999").slice(0, 10);
  const upcoming = pool.filter((m) => due(m) >= today).sort((a, b) => due(a).localeCompare(due(b)));
  return upcoming[0] || [...pool].sort((a, b) => due(b).localeCompare(due(a)))[0];
}

// The backlog is every open work item (stories and bugs) outside the sprint. Order: P0 first, then Ready, then
// the issue number. One item is listed once, even if it arrives twice.
export function backlogOf(data, sprint = sprintOf(data)) {
  const rank = (s) => ((s.labels || []).includes("P0") ? 0 : (s.labels || []).includes("ready") ? 1 : 2);
  const seen = new Map();
  for (const s of itemsOf(data)) if (isOpen(s) && !(sprint && s.milestone?.title === sprint.title)) seen.set(s.number, s);
  return [...seen.values()].sort((a, b) => rank(a) - rank(b) || a.number - b.number);
}

// The backlog as a table: the order work is picked up in.
export function backlogHtml(data, now = new Date()) {
  const items = backlogOf(data, sprintOf(data, now));
  if (!items.length) return `<p class="none">The backlog is empty. Every open item is in the sprint.</p>`;
  const rows = items.map((s, i) => `<tr ${itemData(s)}><td class="rank">${i + 1}</td><td class="bid">${link(s)}</td><td>${titleHtml(s.title)}${has(s, "ready") ? ` <span class="chip go">Ready</span>` : ""}</td><td><span class="type">${typeOf(s)}</span></td><td>${laneOf(s) === "Unplanned" ? `<span class="chip hot">Needs a lane</span>` : esc(laneOf(s))}</td><td>${goalTag(goalIdOf(s)) || "-"} ${sizeOf(s) || "-"}</td></tr>`).join("");
  return `<p class="note">Open work that is not in the sprint. Top is next: P0 first, then Ready, then the oldest issue.</p>
<div class="tablewrap"><table class="backlog"><thead><tr><th scope="col">Order</th><th scope="col">Issue</th><th scope="col">What</th><th scope="col">Type</th><th scope="col">Lane</th><th scope="col">Goal and size</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

// Where things stand, readable in ten seconds: four numbers, then what is moving, what is next and what just finished.
export function summaryHtml(data, now = new Date()) {
  const sprint = sprintOf(data, now), brief = sprintBrief(data), backlog = backlogOf(data, sprint);
  const placed = data.stories.map((s) => ({ s, col: storyColumn(s, kidsOf(s, data)) }));
  const moving = placed.filter((p) => p.col === "Active" || p.col === "Resolved").map((p) => p.s);
  const finished = placed.filter((p) => p.col === "Closed").map((p) => p.s).sort((a, b) => String(b.closed_at || "").localeCompare(String(a.closed_at || "")));
  const list = (items, none) => (items.length ? `<ul>${items.slice(0, 3).map((s) => `<li>${link(s)} ${titleHtml(s.title)}</li>`).join("")}</ul>` : `<p>${none}</p>`);
  const tile = (value, label, note) => `<li class="tile"><b>${value}</b><span>${label}</span><em>${note}</em></li>`;
  const ends = brief.due ? `ends ${day(brief.due)}` : "no end date set";
  return `<ul class="tiles">
  ${tile(`${brief.done}<small>/${brief.total}</small>`, `${esc(brief.title)} tasks done`, ends)}
  ${tile(moving.length, "In progress", "being worked on now")}
  ${tile(backlog.length, "In the backlog", `${backlog.filter((s) => has(s, "ready")).length} ready to start`)}
  ${tile(finished.length, "Closed", "finished stories and bugs")}
</ul>
<div class="now">
  <div class="panel"><h2>Working on now</h2>${list(moving, "Nothing is in progress.")}</div>
  <div class="panel"><h2>Up next</h2>${list(backlog, "The backlog is empty.")}</div>
  <div class="panel"><h2>Just finished</h2>${list(finished, "Nothing is finished yet.")}</div>
</div>`;
}

// Open issues with no story, bug or parent label cannot be placed. Say so, and say how to fix it.
export function leftOutHtml(data) {
  const out = data.leftOut || [];
  if (!out.length) return "";
  return `<p class="leftout"><b>${out.length} open issue${out.length === 1 ? " is" : "s are"} not on this board:</b> ${out.map((i) => `${link(i)} ${titleHtml(i.title)}`).join("; ")}. Add the <code>story</code> or <code>bug</code> label on GitHub to show ${out.length === 1 ? "it" : "them"}.</p>`;
}

// Progress text for a story or a row: a percentage when it has children, and words when it has none, so a
// closed story with no tasks never reads 0%.
export function progressText(r, closed) {
  if (r.total) return `${r.pct}%`;
  return closed ? "Closed, no child tasks" : "no tasks yet";
}

// The current sprint in numbers, for the product page: stories by state and the tasks and tests under them.
export function sprintBrief(data) {
  const sprint = sprintOf(data);
  const mine = data.stories.filter((s) => !sprint || s.milestone?.title === sprint.title);
  const by = Object.fromEntries(COLUMNS.map(([c]) => [c, 0]));
  for (const s of mine) by[storyColumn(s, kidsOf(s, data))] += 1;
  const r = rollup(mine.flatMap((s) => kidsOf(s, data)));
  return { title: sprint?.title || "Current sprint", start: sprint?.created_at || null, due: sprint?.due_on || null, stories: mine.length, by, done: r.done, total: r.total, pct: r.pct };
}
