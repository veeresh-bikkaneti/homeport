// Board views as HTML strings, laid out like Azure Boards: Board (stories only, in swim lanes), Taskboard (tasks of
// the sprint, one row per story), Story dashboard.
// Pure: data in, markup out. Every value from GitHub goes through esc(), so an issue title is text, never markup.
import { COLUMNS, TASK_COLUMNS, LANES, WIP, DOD, tasksOf, rollup, taskColumn, storyColumn, flagOf, swimlaneOf, agentOf, testOutcome, isOpen, timing, flow, burndown } from "./board-rules.mjs";

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const mark = { Done: "✓", Doing: "▸", "To do": "○" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }) : "");
const link = (i) => `<a href="${esc(i.html_url)}">#${esc(i.number)}</a>`;

// The story's children: its tasks and its test cases (both are sub-issues). The Done rule counts every child.
export const kidsOf = (story, data) => [...tasksOf(story, data.tasks || []), ...tasksOf(story, data.tests || [])];

const initials = (name) => esc((name.match(/[A-Za-z0-9]/g) || ["?"]).slice(0, 2).join("").toUpperCase());
export const avatar = (name, size = "") => name
  ? `<span class="who${size}" title="Assigned to ${esc(name)}"><span class="av" style="--h:${[...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7)}" aria-hidden="true">${initials(name)}</span><span class="nm">${esc(name)}</span></span>`
  : `<span class="who${size} none" title="Nobody holds it yet"><span class="av" aria-hidden="true">?</span><span class="nm">Unassigned</span></span>`;
// A task row names its agent only when it has one: "Unassigned" repeated on every row is noise. The story card still says it.
const taskWho = (t) => (agentOf(t) ? avatar(agentOf(t), " sm") : "");
const testMark = { Passed: "✓", Failed: "✗", "Not run": "–" };

export function storyCard(story, tasks, tests = []) {
  const kids = [...tasks, ...tests];
  const r = rollup(kids), rt = rollup(tasks), flag = flagOf(story, kids), col = storyColumn(story, kids);
  const passed = tests.filter((t) => testOutcome(t) === "Passed").length, failed = tests.filter((t) => testOutcome(t) === "Failed").length;
  const taskList = tasks.length ? `<details class="kids" open><summary><span class="ck" aria-hidden="true">☑</span> ${rt.done}/${rt.total} tasks</summary><ul class="tasks">${tasks.map((t) => `<li data-col="${esc(taskColumn(t))}"><span class="st" aria-hidden="true">${mark[taskColumn(t)]}</span><span class="ti">${link(t)} ${esc(t.title)}</span>${taskWho(t)}</li>`).join("")}</ul></details>` : `<p class="meta">no tasks yet</p>`;
  const testList = tests.length ? `<details class="kids tests"><summary><span class="ck" aria-hidden="true">⚗</span> ${passed}/${tests.length} tests passed${failed ? ` · <b class="flag">${failed} failed</b>` : ""}</summary><ul class="tasks">${tests.map((t) => `<li data-test="${esc(testOutcome(t))}"><span class="st" aria-hidden="true">${testMark[testOutcome(t)]}</span><span class="ti">${link(t)} ${esc(t.title)}</span><span class="out">${esc(testOutcome(t))}</span></li>`).join("")}</ul></details>` : "";
  return `<li class="story" id="story-${esc(story.number)}" data-col="${esc(col)}">
  <div class="ctop"><span class="wit" aria-hidden="true"></span><span class="ctype">User Story</span> ${link(story)}</div>
  <h4>${esc(story.title)}</h4>
  ${avatar(agentOf(story))}
  <dl class="fields"><dt>State</dt><dd>${esc(col)}</dd>${story.milestone ? `<dt>Sprint</dt><dd>${esc(story.milestone.title)}</dd>` : ""}</dl>
  <div class="bar" role="img" aria-label="${r.done} of ${r.total} children done"><i style="width:${r.pct}%"></i></div>
  ${taskList}${testList}
  ${flag ? `<p class="meta"><b class="flag">${esc(flag)}</b></p>` : ""}
</li>`;
}

export function boardHtml(data) {
  const { stories } = data;
  const placed = stories.map((s) => { const tasks = tasksOf(s, data.tasks || []), tests = tasksOf(s, data.tests || []); return { s, tasks, tests, col: storyColumn(s, [...tasks, ...tests]), lane: swimlaneOf(s) }; });
  const lanes = [...(placed.some((p) => p.lane === "Expedite") ? ["Expedite"] : []), ...LANES, ...(placed.some((p) => p.lane === "Unplanned") ? ["Unplanned"] : [])];
  const head = COLUMNS.map(([c, group]) => {
    const n = placed.filter((p) => p.col === c).length, lim = WIP[c];
    const count = lim ? `<b class="wip${n > lim ? " over" : ""}" title="Soft WIP limit ${lim}">${n}/${lim}</b>` : `<b class="wip">${n}</b>`;
    return `<div class="colh" data-col="${c}"><span>${c}</span> ${count}<details class="dod"><summary aria-label="Definition of Done for ${c}">ⓘ</summary><p>${esc(DOD[c])}</p></details><small>${group}</small></div>`;
  }).join("");
  const present = lanes.filter((lane) => placed.some((p) => p.lane === lane));
  const rows = present.map((lane) => {
    const mine = placed.filter((p) => p.lane === lane), st = laneStats(mine);
    return `<details class="swim" data-lane="${esc(lane)}" data-open="${st.open}"${st.open ? " open" : ""}><summary>${laneSummary(lane, st)}</summary><div class="lanegrid">` +
      COLUMNS.map(([c]) => { const here = mine.filter((p) => p.col === c); return `<div class="cell" data-col="${c}"><h4 class="sr">${esc(lane)}, ${c}</h4>${here.length ? `<ul class="stories">${here.map((p) => storyCard(p.s, p.tasks, p.tests)).join("")}</ul>` : ""}</div>`; }).join("") + `</div></details>`;
  }).join("");
  const bare = lanes.filter((lane) => !present.includes(lane) && LANES.includes(lane));
  const note = bare.length ? `<p class="lanenote">No stories in ${bare.map(esc).join(", ")}.</p>` : "";
  return `<div class="kanban"><div class="colrow">${head}</div>${rows}${note}</div>`;
}

// What a swim lane header says about its stories: how many are open, how far the tasks and tests under them
// have got, how many are flagged by the Done rule, and which agents hold the work. A lane with nothing open
// starts folded, so the board opens on the work that is still moving.
export function laneStats(mine) {
  const kids = (p) => [...p.tasks, ...p.tests];
  const r = rollup(mine.flatMap(kids));
  return {
    stories: mine.length,
    open: mine.filter((p) => p.col !== "Closed").length,
    active: mine.filter((p) => p.col === "Active").length,
    done: r.done, total: r.total, pct: r.pct,
    flagged: mine.filter((p) => flagOf(p.s, kids(p))).length,
    holders: [...new Set(mine.flatMap((p) => [agentOf(p.s), ...kids(p).map(agentOf)]).filter(Boolean))],
  };
}

export function laneSummary(lane, st) {
  const bits = [
    `${st.stories} stor${st.stories === 1 ? "y" : "ies"}, ${st.open ? `${st.open} open${st.active ? ` (${st.active} active)` : ""}` : "all closed"}`,
    st.total ? `${st.done}/${st.total} tasks and tests done` : "no tasks yet",
    ...(st.flagged ? [`<b class="flag">${st.flagged} flagged</b>`] : []),
    ...(st.holders.length ? [`held by ${st.holders.map(esc).join(", ")}`] : []),
  ];
  return `<span class="lname">${esc(lane)}</span><span class="lprog" role="img" aria-label="${st.done} of ${st.total} done"><i style="width:${st.pct}%"></i></span><small>${bits.join(" · ")}</small>`;
}

export function sprintOf({ stories }) {
  const counts = new Map();
  for (const s of stories.filter(isOpen)) if (s.milestone) counts.set(s.milestone.title, [...(counts.get(s.milestone.title) || []), s.milestone]);
  const best = [...counts.values()].sort((a, b) => b.length - a.length)[0];
  return best ? best[0] : null;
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

export function taskboardHtml(data) {
  const sprint = sprintOf(data);
  const rows = data.stories.filter((s) => storyColumn(s, kidsOf(s, data)) !== "Closed" && (!sprint || s.milestone?.title === sprint.title));
  if (!rows.length) return `<p class="none">No open stories in the current sprint.</p>`;
  const head = `<div class="colh">Story</div>` + TASK_COLUMNS.map((c) => `<div class="colh">${c}</div>`).join("");
  const body = rows.map((s) => { const mine = tasksOf(s, data.tasks); return `<div class="rowh"><div class="story mini" data-col="${esc(storyColumn(s, kidsOf(s, data)))}"><div class="ctop"><span class="wit" aria-hidden="true"></span>${link(s)}</div><b>${esc(s.title)}</b>${avatar(agentOf(s), " sm")}<small>${esc(storyColumn(s, kidsOf(s, data)))} · ${rollup(mine).done}/${mine.length} tasks</small></div></div>` +
    TASK_COLUMNS.map((c) => `<div class="cell"><ul class="tasks">${mine.filter((t) => taskColumn(t) === c).map((t) => `<li class="task"><span class="ti">${link(t)} ${esc(t.title)}</span>${taskWho(t)}</li>`).join("")}</ul></div>`).join(""); }).join("");
  return `${sprint ? `<p class="sprint">${esc(sprint.title)}${sprint.due_on ? `, ends ${day(sprint.due_on)}` : ""}</p>` : ""}<div class="grid3">${head}${body}</div>`;
}

const isoDay = (iso) => iso.slice(0, 10);
export function windowOf(data, now) {
  const sprint = sprintOf(data);
  const today = isoDay(now.toISOString());
  const from = sprint?.created_at ? isoDay(sprint.created_at) : isoDay(new Date(now - 13 * 86400000).toISOString());
  const due = sprint?.due_on ? isoDay(sprint.due_on) : today;
  return { from, to: due < today ? due : today, due };
}

export function dashboardHtml(data, now = new Date()) {
  const { stories, tasks, events } = data;
  const placed = stories.map((s) => { const mine = tasksOf(s, tasks), kids = kidsOf(s, data); return { s, mine, col: storyColumn(s, kids), r: rollup(mine), time: timing(s, kids, events) }; });
  const closed = placed.filter((p) => p.col === "Closed").length;
  const all = rollup(tasks);
  const waiting = placed.filter((p) => p.col === "Resolved").length;
  const cycles = placed.map((p) => p.time.cycle).filter((x) => x !== null).sort((a, b) => a - b);
  const median = cycles.length ? cycles[Math.floor(cycles.length / 2)] : null;
  const win = windowOf(data, now);
  const cfd = flow(stories, tasks, events, win);
  const top = Math.max(1, ...cfd.map((d) => d.New + d.Active + d.Resolved + d.Closed));
  const burn = burndown(tasks.filter((t) => { const p = stories.find((s) => s.url === t.parent_issue_url); return p && p.milestone?.title === sprintOf(data)?.title; }), { from: win.from, to: win.due });
  const btop = Math.max(1, ...burn.map((b) => b.open));
  const today = isoDay(now.toISOString());
  const order = ["Closed", "Resolved", "Active", "New"];
  return `<h2 class="finding">${stories.length - closed} of ${stories.length} stories are still open</h2>
<ul class="tiles">
  <li class="tile"><b>${closed}<small>/${stories.length}</small></b><span>Stories closed</span><em>every task done</em></li>
  <li class="tile"><b>${all.done}<small>/${all.total}</small></b><span>Tasks done</span><em>closed sub-issues</em></li>
  <li class="tile"><b>${waiting}</b><span>Resolved</span><em>waiting on a task or a check</em></li>
  <li class="tile"><b>${median === null ? "n/a" : `${median}<small> d</small>`}</b><span>Median cycle time</span><em>first active to closed</em></li>
</ul>
<div class="panel"><h3>Progress by story</h3>${placed.map((p) => `<div class="prow"><span>${link(p.s)} ${esc(p.s.title)}</span><div class="bar"><i style="width:${p.r.pct}%"></i></div><b>${p.r.pct}%</b></div>`).join("")}</div>
<div class="panel"><h3>Cumulative flow <small>stories by state at the end of each day</small></h3>
  <div class="cfd">${cfd.map((d) => `<div title="${esc(day(d.day))}: ${order.map((k) => `${d[k]} ${k}`).join(", ")}">${order.map((k) => `<s data-col="${k}" style="height:${(100 * d[k]) / top}%"></s>`).join("")}</div>`).join("")}</div>
  <div class="axis"><span>${esc(day(win.from))}</span><span>${esc(day(win.to))}</span></div>
  <p class="legend">${[...order].reverse().map((k) => `<span data-col="${k}"><i></i>${k}</span>`).join("")}</p></div>
<div class="panel"><h3>Task burndown <small>open tasks in the sprint at the end of each day</small></h3>
  <div class="burn">${burn.map((b, i) => `<div title="${esc(day(b.day))}: ${b.day > today ? "not yet" : `${b.open} open`}"><s class="ideal" style="height:${(100 * (burn[0].open * (1 - i / Math.max(1, burn.length - 1)))) / btop}%"></s>${b.day > today ? "" : `<s style="height:${(100 * b.open) / btop}%"></s>`}</div>`).join("")}</div>
  <div class="axis"><span>${esc(day(win.from))}</span><span>${esc(day(win.due))}</span></div>
  <p class="legend"><span class="actual"><i></i>Open tasks</span><span class="ideal"><i></i>Ideal line</span></p></div>
<div class="panel"><h3>Lead and cycle time</h3><div class="scroll"><table><thead><tr><th>Story</th><th>Created</th><th>Started</th><th>Closed</th><th>Lead</th><th>Cycle</th></tr></thead><tbody>
${placed.map((p) => `<tr><td>${link(p.s)} ${esc(p.s.title)}</td><td>${esc(day(p.time.created))}</td><td>${esc(day(p.time.started))}</td><td>${esc(day(p.time.closed))}</td><td>${p.time.lead === null ? "" : `${p.time.lead} d`}</td><td>${p.time.cycle === null ? "" : `${p.time.cycle} d`}</td></tr>`).join("")}
</tbody></table></div></div>`;
}
