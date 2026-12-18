// Board rules, Azure DevOps style. Pure functions over plain issue objects: no fetch, no DOM.
// A story is an issue labelled "story"; its tasks are its sub-issues (each task carries parent_issue_url).
// Columns follow the Agile process states: New (Proposed), Active (In progress), Resolved, Closed (Completed).
// The owner's rule on top of Azure DevOps: a story never counts as Closed while any task under it is open.
export const COLUMNS = [["New", "Proposed"], ["Active", "In progress"], ["Resolved", "Resolved"], ["Closed", "Completed"]];
export const TASK_COLUMNS = ["To do", "Doing", "Done"];
export const LANES = ["Product", "Quality", "Platform", "Debt", "Docs"];
export const LABEL = { story: "story", task: "task", test: "test", failed: "test: failed", doing: "doing", active: "state: active", resolved: "state: resolved", lane: "lane: ", agent: "agent: ", expedite: "P0" };
// Soft WIP limits, as Azure DevOps sets them: a count over the limit turns red, nothing is blocked. Never on the
// first or last column. The numbers are the owner's to tune.
export const WIP = { Active: 4, Resolved: 3 };
// Definition of Done per column, shown behind the info mark on each column header.
export const DOD = {
  New: "Has a lane and at least one task. Ready to pick up.",
  Active: "Someone is on it: a task is Doing or done, or the story carries state: active.",
  Resolved: "The code is in. Waiting on the last task, a test or a check.",
  Closed: "Every task and test under the story is closed. Nothing else counts as done.",
};

const names = (issue) => (issue.labels || []).map((l) => (typeof l === "string" ? l : l.name));
export const has = (issue, label) => names(issue).includes(label);
export const laneOf = (issue) => {
  const lane = names(issue).find((n) => n.startsWith(LABEL.lane));
  const name = lane ? lane.slice(LABEL.lane.length) : "";
  return LANES.includes(name) ? name : "Unplanned";
};
export const isOpen = (issue) => issue.state !== "closed";

// Swim lanes, Azure DevOps style: Expedite on top for P0 stories, then the lane: labels, then Unplanned.
export const swimlaneOf = (issue) => (has(issue, LABEL.expedite) ? "Expedite" : laneOf(issue));

// The assigned agent: an "agent: <name>" label first, because agents are not GitHub accounts; else the first
// assignee's login. Empty when nobody holds it.
export function agentOf(issue) {
  const label = names(issue).find((n) => n.startsWith(LABEL.agent));
  if (label) return label.slice(LABEL.agent.length).trim();
  return (issue.assignees || [])[0] || "";
}

// A test case is a sub-issue labelled "test". Closed as completed = Passed, "test: failed" = Failed, else Not run.
export function testOutcome(test) {
  if (has(test, LABEL.failed)) return "Failed";
  if (!isOpen(test) && test.state_reason !== "not_planned") return "Passed";
  return "Not run";
}

// Tasks grouped under their story by parent_issue_url, so one list call covers every task.
export function tasksOf(story, tasks) {
  return tasks.filter((t) => t.parent_issue_url && t.parent_issue_url === story.url);
}

export function rollup(tasks) {
  const done = tasks.filter((t) => !isOpen(t)).length;
  return { done, total: tasks.length, open: tasks.length - done, pct: tasks.length ? Math.round((100 * done) / tasks.length) : 0 };
}

export function taskColumn(task) {
  if (!isOpen(task)) return "Done";
  return has(task, LABEL.doing) ? "Doing" : "To do";
}

// Where a story shows. A story closed with open tasks breaks the rule: it shows in Resolved, flagged, until the
// Action reopens it. A story whose tasks are all done shows in Closed only once GitHub has closed it.
export function storyColumn(story, tasks) {
  const r = rollup(tasks);
  if (!isOpen(story)) return r.open ? "Resolved" : "Closed";
  if (has(story, LABEL.resolved)) return "Resolved";
  if (has(story, LABEL.active) || r.done || tasks.some((t) => has(t, LABEL.doing))) return "Active";
  return "New";
}

export function flagOf(story, tasks) {
  const r = rollup(tasks);
  if (!isOpen(story) && r.open) return `closed with ${r.open} open task${r.open > 1 ? "s" : ""}: it will be reopened`;
  if (isOpen(story) && r.total && !r.open) return "every task is done: it closes next";
  return "";
}

// The page's own move check, before anything is written.
export function canMove(story, tasks, to) {
  if (!COLUMNS.some(([c]) => c === to)) return { ok: false, why: `"${to}" is not a column` };
  const r = rollup(tasks);
  if (to === "Closed" && r.open) return { ok: false, why: `${r.open} task${r.open > 1 ? "s are" : " is"} still open. A story closes only when every task is done.` };
  if (to === "Closed" && !r.total) return { ok: false, why: "a story needs at least one task before it can close" };
  return { ok: true, why: "" };
}

// What the Action does after an issue event. Azure DevOps automation rules: the first active child activates the
// parent, and the last closed child closes it. The reopen is the owner's rule.
export function decide(story, tasks) {
  const r = rollup(tasks);
  if (!isOpen(story) && r.open) return [{ act: "reopen", why: `${r.open} task${r.open > 1 ? "s are" : " is"} still open` }];
  if (isOpen(story) && r.total && !r.open) return [{ act: "close", why: "every task is done" }];
  const started = r.done || tasks.some((t) => has(t, LABEL.doing));
  if (isOpen(story) && started && !has(story, LABEL.active) && !has(story, LABEL.resolved)) return [{ act: "label", label: LABEL.active, why: "a task has started" }];
  return [];
}

// When a story became active: its "state: active" label, a task's "doing" label, or its first closed task.
export function activatedAt(story, tasks, events) {
  const ids = new Set([story.number, ...tasks.map((t) => t.number)]);
  const times = events
    .filter((e) => e.event === "labeled" && ids.has(e.issue) && (e.label === LABEL.active || e.label === LABEL.doing))
    .map((e) => e.at)
    .concat(tasks.filter((t) => t.closed_at).map((t) => t.closed_at));
  return times.sort()[0] || null;
}

const DAY = 86400000;
const days = (from, to) => (from && to ? Math.max(0, Math.round((Date.parse(to) - Date.parse(from)) / DAY * 10) / 10) : null);

// Lead time: created to closed. Cycle time: first active to closed.
export function timing(story, tasks, events) {
  const start = activatedAt(story, tasks, events);
  const closed = !isOpen(story) && !rollup(tasks).open ? story.closed_at : null;
  return { created: story.created_at, started: start, closed, lead: days(story.created_at, closed), cycle: days(start, closed) };
}

// Day-by-day counts for the cumulative flow chart, from timestamps only.
export function flow(stories, tasks, events, { from, to }) {
  const out = [];
  for (let t = Date.parse(from); t <= Date.parse(to); t += DAY) {
    const end = new Date(t + DAY - 1).toISOString();
    const count = { day: new Date(t).toISOString().slice(0, 10), New: 0, Active: 0, Resolved: 0, Closed: 0 };
    for (const s of stories) {
      if (s.created_at > end) continue;
      const mine = tasksOf(s, tasks);
      const resolved = events.some((e) => e.event === "labeled" && e.issue === s.number && e.label === LABEL.resolved && e.at <= end);
      const closed = s.closed_at && s.closed_at <= end && !mine.some((x) => !x.closed_at || x.closed_at > end);
      const started = (activatedAt(s, mine, events) || "~") <= end;
      count[closed ? "Closed" : resolved ? "Resolved" : started ? "Active" : "New"] += 1;
    }
    out.push(count);
  }
  return out;
}

// Open tasks at the end of each day of the sprint.
export function burndown(tasks, { from, to }) {
  const out = [];
  for (let t = Date.parse(from); t <= Date.parse(to); t += DAY) {
    const end = new Date(t + DAY - 1).toISOString();
    out.push({ day: new Date(t).toISOString().slice(0, 10), open: tasks.filter((x) => x.created_at <= end && (!x.closed_at || x.closed_at > end)).length });
  }
  return out;
}
