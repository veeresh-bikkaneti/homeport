// Board views as HTML strings, styled after the approved Homeport board mockup: Board (stories only, in swim
// lanes on one grid), Taskboard (tasks of the sprint, one row per story), Story dashboard.
// Pure: data in, markup out. Every value from GitHub goes through esc(), so an issue title is text, never markup.
import { COLUMNS, TASK_COLUMNS, LANES, WIP, DOD, tasksOf, rollup, taskColumn, storyColumn, flagOf, swimlaneOf, agentOf, testOutcome, isOpen, timing, flow, burndown, has } from "./board-rules.mjs";

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// An issue title as HTML: escaped first, then `code` marks become <code>, the way GitHub shows them.
export const titleHtml = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
const mark = { Done: "✓", Doing: "▸", "To do": "○" };
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }) : "");
const link = (i) => `<a href="${esc(i.html_url)}">#${esc(i.number)}</a>`;
const CFD_HUES = { New: "var(--c-new)", Active: "var(--c-active)", Resolved: "var(--c-resolved)", Closed: "var(--c-closed)" };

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
export const typeOf = (s) => (has(s, "bug") ? "Bug" : has(s, "spike") ? "Spike" : "Story");
export const goalIdOf = (s) => (s.labels || []).map((l) => /^goal: (G\d+)$/.exec(l)?.[1]).find(Boolean) || "";
const sizeOf = (s) => ["S", "M", "L"].find((z) => has(s, `size: ${z}`)) || "";
const itemData = (s) => `data-item data-type="${typeOf(s)}" data-lane="${esc(swimlaneOf(s))}" data-goal="${goalIdOf(s)}"`;
const goalTag = (id) => (id ? `<span class="gchip" style="--gh:${((Number(id.slice(1)) - 1) * 53 + 170) % 360}" title="Goal ${id}, see the Product page">${id}</span>` : "");
const chips = (s) => `<p class="chips"><span class="type">${typeOf(s)}</span>${goalTag(goalIdOf(s))}${sizeOf(s) ? `<span class="chip" title="Relative size">Size ${sizeOf(s)}</span>` : ""}${has(s, "P0") ? `<span class="chip hot">P0</span>` : ""}${isOpen(s) && has(s, "ready") ? `<span class="chip go">Ready</span>` : ""}</p>`;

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

// A long column shows its first items and folds the rest. Closed work is newest first, so the latest stays in view.
const SHOWN = 5;
function cards(here, col) {
  const list = col === "Closed" ? [...here].sort((a, b) => String(b.s.closed_at || "").localeCompare(String(a.s.closed_at || ""))) : here;
  const ul = (items) => `<ul class="stories">${items.map((p) => storyCard(p.s, p.tasks, p.tests)).join("")}</ul>`;
  if (!list.length) return "";
  const rest = list.slice(SHOWN);
  return ul(list.slice(0, SHOWN)) + (rest.length ? `<details class="more"><summary>Show ${rest.length} more</summary>${ul(rest)}</details>` : "");
}

export function boardHtml(data) {
  const { stories } = data;
  const placed = stories.map((s) => { const tasks = tasksOf(s, data.tasks || []), tests = tasksOf(s, data.tests || []); return { s, tasks, tests, col: storyColumn(s, [...tasks, ...tests]), lane: swimlaneOf(s) }; });
  const lanes = [...(placed.some((p) => p.lane === "Expedite") ? ["Expedite"] : []), ...LANES, ...(placed.some((p) => p.lane === "Unplanned") ? ["Unplanned"] : [])];
  const head = `<div class="colh corner"></div>` + COLUMNS.map(([c, group]) => {
    const n = placed.filter((p) => p.col === c).length, lim = WIP[c];
    const count = lim ? `<b class="wip${n > lim ? " over" : ""}" title="Soft WIP limit ${lim}">${n}/${lim}</b>` : `<b class="wip">${n}</b>`;
    return `<div class="colh" data-col="${c}"><span>${c}</span> ${count}<details class="dod"><summary aria-label="Definition of Done for ${c}">ⓘ</summary><p>${esc(DOD[c])}</p></details><small>${group}</small></div>`;
  }).join("");
  const present = lanes.filter((lane) => placed.some((p) => p.lane === lane));
  const rows = present.map((lane) => {
    const mine = placed.filter((p) => p.lane === lane), st = laneStats(mine);
    return `<details class="swim" data-lane="${esc(lane)}" data-open="${st.open}"${st.open ? " open" : ""}><summary>${laneSummary(lane, st)}</summary>` +
      COLUMNS.map(([c]) => { const here = mine.filter((p) => p.col === c); return `<div class="cell" data-col="${c}"><h4>${c}<span class="sr"> in ${esc(lane)}</span></h4>${cards(here, c)}</div>`; }).join("") + `</details>`;
  }).join("");
  const bare = lanes.filter((lane) => !present.includes(lane) && LANES.includes(lane));
  const note = bare.length ? `<p class="lanenote">No stories in ${bare.map(esc).join(", ")}.</p>` : "";
  return `<div class="board">${head}${rows}</div>${note}`;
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
    flagged: mine.filter((p) => !isOpen(p.s) && flagOf(p.s, kids(p))).length,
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
  for (const s of data.stories) if (isOpen(s) && !(sprint && s.milestone?.title === sprint.title)) seen.set(s.number, s);
  return [...seen.values()].sort((a, b) => rank(a) - rank(b) || a.number - b.number);
}

// The backlog as a table: the order work is picked up in.
export function backlogHtml(data, now = new Date()) {
  const items = backlogOf(data, sprintOf(data, now));
  if (!items.length) return `<p class="none">The backlog is empty. Every open item is in the sprint.</p>`;
  const rows = items.map((s, i) => `<tr ${itemData(s)}><td class="rank">${i + 1}</td><td class="bid">${link(s)}</td><td>${titleHtml(s.title)}</td><td><span class="type">${typeOf(s)}</span></td><td>${goalTag(goalIdOf(s)) || "-"}</td><td>${esc(swimlaneOf(s))}</td><td>${sizeOf(s) || "-"}</td><td>${has(s, "ready") ? `<span class="chip go">Ready</span>` : "Not ready yet"}</td></tr>`).join("");
  return `<p class="note">Open work that is not in the sprint. Top is next: P0 first, then Ready, then the oldest issue.</p>
<div class="tablewrap"><table class="backlog"><thead><tr><th scope="col">#</th><th scope="col">Issue</th><th scope="col">What</th><th scope="col">Type</th><th scope="col">Goal</th><th scope="col">Lane</th><th scope="col">Size</th><th scope="col">State</th></tr></thead><tbody>${rows}</tbody></table></div>`;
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

export function taskboardHtml(data) {
  const sprint = sprintOf(data);
  const rows = data.stories.filter((s) => storyColumn(s, kidsOf(s, data)) !== "Closed" && (!sprint || s.milestone?.title === sprint.title));
  if (!rows.length) return `<p class="none">No open stories in the current sprint.</p>`;
  const head = `<div class="colh">Story</div>` + TASK_COLUMNS.map((c) => `<div class="colh">${c}</div>`).join("");
  const body = rows.map((s) => {
    const mine = tasksOf(s, data.tasks);
    const col = storyColumn(s, kidsOf(s, data));
    const sa = agentOf(s);
    const rt = rollup(mine);
    return `<div class="rowh"><b class="id">#${esc(s.number)}</b> ${titleHtml(s.title)}<div class="note">${esc(col)} · ${rt.done}/${rt.total} tasks${sa ? ` · ${esc(sa)}` : ""}</div></div>` +
      TASK_COLUMNS.map((c) => `<div>${mine.filter((t) => taskColumn(t) === c).map((t) => { const who = childAgent(t, sa); return `<div class="task">${titleHtml(t.title)}<div class="meta"><span>${who}</span><a class="open-link" href="${esc(t.html_url)}">Open #${esc(t.number)}</a></div></div>`; }).join("")}</div>`).join("");
  }).join("");
  return `${sprint ? `<p class="sprint">${esc(sprint.title)}${sprint.due_on ? `, ends ${day(sprint.due_on)}` : ""}</p>` : ""}<div class="tb grid3">${head}${body}</div>`;
}

const isoDay = (iso) => iso.slice(0, 10);
export function windowOf(data, now) {
  const sprint = sprintOf(data);
  const today = isoDay(now.toISOString());
  const from = sprint?.created_at ? isoDay(sprint.created_at) : isoDay(new Date(now - 13 * 86400000).toISOString());
  const due = sprint?.due_on ? isoDay(sprint.due_on) : today;
  return { from, to: due < today ? due : today, due };
}

function burndownSvg(burn, today) {
  const w = 600, H = 200, p = 30;
  const max = Math.max(1, ...burn.map((b) => b.open));
  const last = Math.max(1, burn.length - 1);
  const x = (i) => p + (i * (w - 2 * p)) / last;
  const y = (v) => H - p - (v * (H - 2 * p)) / max;
  const actual = burn.filter((b) => b.day <= today);
  const pts = actual.map((b, i) => `${x(i).toFixed(1)},${y(b.open).toFixed(1)}`).join(" ");
  const end = actual.length ? actual[actual.length - 1] : null;
  const endIdx = actual.length - 1;
  const step = Math.max(1, Math.ceil(burn.length / 7));
  const labels = burn.map((b, i) => (i % step === 0 || i === burn.length - 1 ? `<text x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(day(b.day))}</text>` : "")).join("");
  return `<svg id="burn" width="100%" height="200" viewBox="0 0 ${w} ${H}" role="img" aria-label="Open tasks burndown${end ? `, ${end.open} open` : ""}">
  <line x1="${x(0).toFixed(1)}" y1="${y(burn[0]?.open || 0).toFixed(1)}" x2="${x(last).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="currentColor" stroke-dasharray="4 4" opacity=".4"/>
  ${pts ? `<polyline fill="none" stroke="var(--holo)" stroke-width="3" points="${pts}"/>` : ""}
  ${labels}
  ${end ? `<text x="${(x(endIdx) + 4).toFixed(1)}" y="${Math.max(14, y(end.open) - 8).toFixed(1)}" text-anchor="end">${end.open} open</text>` : ""}
  <text x="${x(last).toFixed(1)}" y="${y(0) - 6}" text-anchor="end">ideal</text>
</svg>`;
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
  const sprint = sprintOf(data);
  const burn = burndown(tasks.filter((t) => { const p = stories.find((s) => s.url === t.parent_issue_url); return p && (!sprint || p.milestone?.title === sprint.title); }), { from: win.from, to: win.due });
  const today = isoDay(now.toISOString());
  const cfdOrder = ["New", "Active", "Resolved", "Closed"];
  const bare = placed.filter((p) => !p.r.total).length;
  const noun = stories.some((s) => s.kind === "bug") ? "stories and bugs" : "stories";
  return `<h2>${stories.length - closed} of ${stories.length} ${noun} are still open</h2>
<p class="note">Live counts from GitHub Issues.</p>
<div class="kpis">
  <div class="kpi"><b>${closed}/${stories.length}</b><span>${noun} closed</span></div>
  <div class="kpi"><b>${all.done}/${all.total}</b><span>tasks done</span></div>
  <div class="kpi"><b>${waiting}</b><span>resolved but waiting on a task</span></div>
  <div class="kpi"><b>${median === null ? "n/a" : median === 0 ? "&lt;1 d" : `${median} d`}</b><span>median time from start to closed</span></div>
</div>
<h2>Progress by story</h2>${bare ? `<p class="note">${bare} more ${bare === 1 ? "item has" : "items have"} no tasks to count.</p>` : ""}${placed.filter((p) => p.r.total).map((p) => `<div class="row"><span><b class="id">#${esc(p.s.number)}</b> ${titleHtml(p.s.title)}</span><div class="bar"><i style="width:${p.r.pct}%"></i></div><span>${progressText(p.r, p.col === "Closed")}</span></div>`).join("")}
<h2>Cumulative flow</h2><div class="cfd">${cfd.map((d) => `<div title="${esc(day(d.day))}: ${cfdOrder.map((k) => `${d[k]} ${k}`).join(", ")}">${cfdOrder.map((k) => `<s style="height:${((100 * d[k]) / top).toFixed(2)}%;background:${CFD_HUES[k]}"></s>`).join("")}</div>`).join("")}</div>
<div class="days"><span>${esc(day(win.from))}</span><span>${esc(day(win.to))}</span></div>
<div class="legend">${cfdOrder.map((k) => `<span><i style="background:${CFD_HUES[k]}"></i>${k}</span>`).join("")}</div>
<h2>Task burndown</h2>${burndownSvg(burn, today)}
<h2>Lead and cycle time</h2><div class="scroll"><table><thead><tr><th>Story</th><th>Created</th><th>Started</th><th>Closed</th><th>Lead</th><th>Cycle</th></tr></thead><tbody>
${placed.map((p) => `<tr><td>${link(p.s)} ${titleHtml(p.s.title)}</td><td>${esc(day(p.time.created))}</td><td>${esc(day(p.time.started))}</td><td>${esc(day(p.time.closed))}</td><td>${p.time.lead === null ? "" : `${p.time.lead} d`}</td><td>${p.time.cycle === null ? "" : `${p.time.cycle} d`}</td></tr>`).join("")}
</tbody></table></div>`;
}
