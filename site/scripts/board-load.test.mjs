// Regression tests for the live board data: every page is read, bugs without the story label appear, the
// sprint survives all its stories closing, a closed story without tasks never reads 0%, squash merges count,
// refreshes keep the same numbers, and the anonymous request budget holds. A fake fetch stands in for GitHub.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, rmSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";
import { client } from "./board-github.mjs";
import { sprintOf, storyCard, boardHtml, backlogOf } from "./board-view.mjs";
import { progressRowHtml, factsHtml } from "./board-tech.mjs";
import { gitMerges } from "./board-charts.mjs";
import { readBoard, mergeEvents } from "./board-load.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const REPO = "veeresh-bikkaneti/homeport";
const API = `https://api.github.com/repos/${REPO}`;
const NOW = new Date("2026-12-23T12:00:00Z");

const item = ({ number, labels = [], state = "open", parent = null, milestone = null, closed_at = null, created_at = "2026-12-01T00:00:00Z", title = `Item ${number}` }) => ({
  number, id: 100000 + number, title, state, url: `${API}/issues/${number}`, html_url: `https://github.com/${REPO}/issues/${number}`,
  labels: labels.map((name) => ({ name })), assignees: [], state_reason: state === "closed" ? "completed" : null,
  created_at, closed_at, parent_issue_url: parent, milestone,
});

// stories: count of story issues, each with tasksEach sub-issues (the first is closed). extra: more raw issues.
function fakeGithub({ stories = 36, tasksEach = 3, extra = [], events = [], failSub = false } = {}) {
  const issues = [];
  let n = 1;
  for (let s = 0; s < stories; s += 1) {
    const no = n++;
    issues.push(item({ number: no, labels: ["story", "lane: Product"] }));
    for (let t = 0; t < tasksEach; t += 1) {
      issues.push(item({ number: n++, labels: ["task"], parent: `${API}/issues/${no}`, state: t === 0 ? "closed" : "open", closed_at: t === 0 ? "2026-12-10T00:00:00Z" : null }));
    }
  }
  issues.push(...extra);
  const calls = [];
  const page = (list, url) => {
    const p = Number(url.searchParams.get("page") || 1), per = Number(url.searchParams.get("per_page") || 30);
    return list.slice((p - 1) * per, p * per);
  };
  const fetch = async (href) => {
    const url = new URL(href);
    calls.push(url.pathname + url.search);
    let body;
    if (url.pathname === `/repos/${REPO}/issues/events`) body = page(events, url);
    else if (/\/sub_issues$/.test(url.pathname)) body = [];
    else if (url.pathname === `/repos/${REPO}/issues`) body = page(issues.map((i) => (i.pull_request ? i : i)), url);
    else body = { message: "not found" };
    const status = body && body.message ? 404 : 200;
    return { ok: status === 200, status, headers: { get: () => null }, json: async () => body };
  };
  return { fetch, calls, issues, failSub };
}

const withPr = (no) => ({ ...item({ number: no, labels: ["story"] }), pull_request: { url: "x" } });

test("reads every page of issues, not just the first 100", async () => {
  const gh = fakeGithub({ stories: 120, tasksEach: 0 });
  const data = await client({ repo: REPO, fetch: gh.fetch }).load();
  assert.equal(data.stories.length, 120);
});

test("open bugs without the story label still appear, as work items", async () => {
  const bug = item({ number: 312, labels: ["bug", "lane: Quality"] });
  const gh = fakeGithub({ stories: 1, tasksEach: 0, extra: [bug, withPr(999)] });
  const data = await client({ repo: REPO, fetch: gh.fetch }).load();
  const found = data.stories.find((s) => s.number === 312);
  assert.ok(found, "bug #312 is on the board");
  assert.equal(found.kind, "bug");
  assert.equal(data.stories.some((s) => s.number === 999), false, "pull requests are not work items");
});

test("the live read stays inside the anonymous budget at 36 stories, and never calls sub_issues", async () => {
  const gh = fakeGithub({ stories: 36, tasksEach: 3, events: [] });
  const cache = new Map();
  const storage = { getItem: (k) => cache.get(k) ?? null, setItem: (k, v) => cache.set(k, v) };
  await readBoard({ fetch: gh.fetch, repo: REPO, storage, now: () => NOW.getTime() });
  assert.ok(gh.calls.length <= 8, `one read made ${gh.calls.length} calls`);
  assert.equal(gh.calls.filter((c) => c.includes("sub_issues")).length, 0);
  assert.ok(gh.calls.length * 7 <= 60, "seven reads an hour stay under 60");
});

test("a cached read is reused for 10 minutes and the timer starts at the read's start", async () => {
  const gh = fakeGithub({ stories: 3, tasksEach: 1 });
  const cache = new Map();
  const storage = { getItem: (k) => cache.get(k) ?? null, setItem: (k, v) => cache.set(k, v) };
  let clock = NOW.getTime();
  const now = () => clock;
  await readBoard({ fetch: gh.fetch, repo: REPO, storage, now });
  const first = gh.calls.length;
  clock += 5 * 60 * 1000;
  await readBoard({ fetch: gh.fetch, repo: REPO, storage, now });
  assert.equal(gh.calls.length, first, "5 minutes later: served from the cache");
  // a slow read: the fetch itself takes 9.5 minutes, so the entry must be stamped at the start
  const slow = async (...a) => { clock += 9.5 * 60 * 1000; return gh.fetch(...a); };
  clock = NOW.getTime() + 20 * 60 * 1000;
  await readBoard({ fetch: slow, repo: REPO, storage, now });
  const before = gh.calls.length;
  clock += 60 * 1000 + 9.5 * 60 * 1000; // one minute after the slow read ended, 10.5 minutes after it started
  await readBoard({ fetch: gh.fetch, repo: REPO, storage, now });
  assert.ok(gh.calls.length > before, "stamped at the start, so it has expired and refetches");
});

test("the same numbers before and after a refresh (events from the snapshot are kept)", async () => {
  const events = [];
  for (let i = 0; i < 250; i += 1) {
    events.push({ event: "labeled", label: { name: "state: active" }, issue: { number: 1 + (i % 30) }, created_at: new Date(Date.UTC(2026, 11, 1) + i * 3600000).toISOString() });
  }
  const gh = fakeGithub({ stories: 30, tasksEach: 2, events });
  const snap = await client({ repo: REPO, fetch: gh.fetch }).load({ eventPages: 3 });
  const live = await readBoard({ fetch: gh.fetch, repo: REPO, storage: null, now: () => NOW.getTime(), snapshot: snap });
  assert.equal(mergeEvents(snap.events, live.events).length, snap.events.length);
  for (const view of [boardHtml, progressRowHtml, (d) => factsHtml(d, NOW)]) assert.equal(view(live), view(snap));
});

test("a closed story without tasks reads 'Closed, no child tasks', never 0%", () => {
  const story = item({ number: 7, labels: ["story"], state: "closed", closed_at: "2026-12-10T00:00:00Z" });
  const html = storyCard(story, [], []);
  assert.match(html, /Closed, no child tasks/);
  assert.doesNotMatch(html, />0%</);
});

test("the sprint is found from an open milestone when every story in it is closed", () => {
  const ms = { title: "Sprint 2", due_on: "2026-12-31T00:00:00Z", created_at: "2026-12-01T00:00:00Z", state: "open" };
  const stories = [item({ number: 1, state: "closed", milestone: ms, closed_at: "2026-12-20T00:00:00Z" })];
  assert.equal(sprintOf({ stories }, NOW)?.title, "Sprint 2");
});

test("squash merges count, PR numbers are deduplicated, and merge commits still count", () => {
  const dir = join(here, "..", `.test-git-${process.pid}`);
  mkdirSync(dir);
  try {
    const git = (...a) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.com", ...a], { cwd: dir, stdio: "ignore" });
    git("init", "-q");
    for (const subject of ["init", "Merge pull request #12 from x/feat", "feat(picker): pick a model (#13)", "fix: again (#13)", "feat: not a pull request", "feat: second (#14)"]) {
      git("commit", "-q", "--allow-empty", "-m", subject);
    }
    const merges = gitMerges(dir);
    assert.equal(merges.dates.length, 3, "PRs 12, 13 and 14");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("open work splits into the sprint and the backlog with nothing lost or doubled", () => {
  const ms = { title: "Sprint 2", due_on: "2026-12-31T00:00:00Z", created_at: "2026-12-01T00:00:00Z", state: "open" };
  const stories = [
    item({ number: 1, labels: ["story", "P0"], milestone: ms }),
    item({ number: 2, labels: ["story", "ready"] }),
    item({ number: 3, labels: ["bug"] }),
    item({ number: 4, labels: ["story"], state: "closed", closed_at: "2026-12-20T00:00:00Z" }),
  ];
  const data = { stories };
  const sprint = sprintOf(data, NOW);
  const inSprint = stories.filter((s) => s.state === "open" && s.milestone?.title === sprint.title);
  const backlog = backlogOf(data, sprint);
  assert.deepEqual(backlog.map((s) => s.number), [2, 3]);
  assert.equal(inSprint.length + backlog.length, stories.filter((s) => s.state === "open").length);
});

test("the live read asks for no label events, since no view reads them", async () => {
  const gh = fakeGithub({ stories: 3, tasksEach: 1 });
  await readBoard({ fetch: gh.fetch, repo: REPO, storage: null, now: () => NOW.getTime() });
  assert.equal(gh.calls.filter((c) => c.includes("/issues/events")).length, 0);
});

test("a copy saved by the old board (v2) is not reused", async () => {
  const gh = fakeGithub({ stories: 3, tasksEach: 1 });
  const cache = new Map([["homeport-board-v2", JSON.stringify({ v: 2, startedAt: NOW.getTime(), data: { stories: [], tasks: [] } })]]);
  const storage = { getItem: (k) => cache.get(k) ?? null, setItem: (k, v) => cache.set(k, v) };
  const data = await readBoard({ fetch: gh.fetch, repo: REPO, storage, now: () => NOW.getTime() });
  assert.equal(data.from, "live");
  assert.ok(gh.calls.length > 0);
});
