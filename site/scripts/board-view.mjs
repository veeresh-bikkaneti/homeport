// Board views as HTML strings: Board (stories only), Taskboard (tasks of the sprint), Story dashboard.
// Pure: data in, markup out. Every value from GitHub goes through esc(), so an issue title is text, never markup.
import { COLUMNS, TASK_COLUMNS, LANES, tasksOf, rollup, taskColumn, storyColumn, flagOf, laneOf, isOpen, timing, flow, burndown } from "./board-rules.mjs";

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const mark = { Done: "✓", Doing: "▸", "To do": "○" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }) : "");
const link = (i) => `<a href="${esc(i.html_url)}">#${esc(i.number)}</a>`;

export function storyCard(story, tasks) {
  const r = rollup(tasks), flag = flagOf(story, tasks);
  return `<li class="story" id="story-${esc(story.number)}">
  <h4>${link(story)} ${esc(story.title)}</h4>
  <div class="bar" role="img" aria-label="${r.done} of ${r.total} tasks done"><i style="width:${r.pct}%"></i></div>
  <ul class="tasks">${tasks.map((t) => `<li data-col="${esc(taskColumn(t))}"><span aria-hidden="true">${mark[taskColumn(t)]}</span> ${link(t)} ${esc(t.title)}</li>`).join("")}</ul>
  <p class="meta">${r.total ? `${r.done} of ${r.total} tasks done` : "no tasks yet"}${flag ? ` · <b class="flag">${esc(flag)}</b>` : ""}</p>
</li>`;
}

export function boardHtml({ stories, tasks }) {
  const placed = stories.map((s) => { const mine = tasksOf(s, tasks); return { s, mine, col: storyColumn(s, mine), lane: laneOf(s) }; });
  const lanes = [...LANES, ...(placed.some((p) => p.lane === "Unplanned") ? ["Unplanned"] : [])];
  const head = COLUMNS.map(([c, group]) => `<div class="colh" data-col="${c}">${c}<small>${group} · ${placed.filter((p) => p.col === c).length}</small></div>`).join("");
  const rows = lanes.map((lane) => `<div class="lanecell"><h3>${esc(lane)}</h3><small>${placed.filter((p) => p.lane === lane && p.col !== "Closed").length} open</small></div>` +
    COLUMNS.map(([c]) => { const here = placed.filter((p) => p.lane === lane && p.col === c); return `<div class="cell" data-col="${c}"><h4 class="sr">${esc(lane)}, ${c}</h4>${here.length ? `<ul class="stories">${here.map((p) => storyCard(p.s, p.mine)).join("")}</ul>` : ""}</div>`; }).join("")).join("");
  return `<div class="grid4"><div class="colh corner">Lane</div>${head}${rows}</div>`;
}

export function sprintOf({ stories }) {
  const counts = new Map();
  for (const s of stories.filter(isOpen)) if (s.milestone) counts.set(s.milestone.title, [...(counts.get(s.milestone.title) || []), s.milestone]);
  const best = [...counts.values()].sort((a, b) => b.length - a.length)[0];
  return best ? best[0] : null;
}

export function taskboardHtml(data) {
  const sprint = sprintOf(data);
  const rows = data.stories.filter((s) => storyColumn(s, tasksOf(s, data.tasks)) !== "Closed" && (!sprint || s.milestone?.title === sprint.title));
  if (!rows.length) return `<p class="none">No open stories in the current sprint.</p>`;
  const head = `<div class="colh">Story</div>` + TASK_COLUMNS.map((c) => `<div class="colh">${c}</div>`).join("");
  const body = rows.map((s) => { const mine = tasksOf(s, data.tasks); return `<div class="rowh">${link(s)} ${esc(s.title)}<small>${esc(storyColumn(s, mine))}</small></div>` +
    TASK_COLUMNS.map((c) => `<div class="cell"><ul class="tasks">${mine.filter((t) => taskColumn(t) === c).map((t) => `<li class="task">${link(t)} ${esc(t.title)}</li>`).join("")}</ul></div>`).join(""); }).join("");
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
  const placed = stories.map((s) => { const mine = tasksOf(s, tasks); return { s, mine, col: storyColumn(s, mine), r: rollup(mine), time: timing(s, mine, events) }; });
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
