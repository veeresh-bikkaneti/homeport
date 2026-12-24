"""The live scrum board (site/board.html): its rules, its GitHub adapter, the Action's enforcer and the views.

Runs the real modules under Node with fixed issues and a fake fetch, so no test touches the network.
Skipped where Node is missing.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = (ROOT / "site" / "scripts").as_uri()
NODE = shutil.which("node")

PROBE = r"""
const R = await import("%(s)s/board-rules.mjs");
const V = await import("%(s)s/board-view.mjs");
const { client } = await import("%(s)s/board-github.mjs");
const { enforce } = await import("%(s)s/board-enforce.mjs");
const { render } = await import("%(s)s/build-live-board.mjs");
const out = {};
const url = (n) => "https://api.github.com/repos/o/r/issues/" + n;
const story = (n, over = {}) => ({ number: n, title: "Story " + n, state: "open", url: url(n), html_url: "h" + n, labels: ["story", "lane: Product"], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: null, milestone: { title: "Sprint 2", due_on: "2026-12-31T23:59:59Z", created_at: "2026-12-18T01:00:00Z" }, ...over });
const task = (n, parent, over = {}) => ({ number: n, title: "Task " + n, state: "open", url: url(n), html_url: "h" + n, labels: ["task"], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: url(parent), milestone: null, ...over });
const done = (t, at = "2026-12-19T10:00:00Z") => ({ ...t, state: "closed", closed_at: at });

// columns
const s1 = story(1), t1 = task(11, 1), t2 = task(12, 1);
out.col = {
  fresh: R.storyColumn(s1, [t1, t2]),
  labelled: R.storyColumn(story(1, { labels: ["story", "state: active"] }), [t1]),
  doing: R.storyColumn(s1, [task(11, 1, { labels: ["task", "doing"] }), t2]),
  oneDone: R.storyColumn(s1, [done(t1), t2]),
  resolved: R.storyColumn(story(1, { labels: ["story", "state: resolved"] }), [t1]),
  closedEarly: R.storyColumn(story(1, { state: "closed", closed_at: "2026-12-19T00:00:00Z" }), [t1, done(t2)]),
  closed: R.storyColumn(story(1, { state: "closed", closed_at: "2026-12-19T00:00:00Z" }), [done(t1), done(t2)]),
  lane: R.laneOf(story(2, { labels: ["story"] })),
};
out.flag = R.flagOf(story(1, { state: "closed" }), [t1, t2]);
out.rollup = R.rollup([done(t1), t2, task(13, 1)]);
out.task = [R.taskColumn(t1), R.taskColumn(task(9, 1, { labels: ["task", "doing"] })), R.taskColumn(done(t1))];
out.move = { open: R.canMove(s1, [t1, done(t2)], "Closed"), allDone: R.canMove(s1, [done(t1)], "Closed"), none: R.canMove(s1, [], "Closed"), bad: R.canMove(s1, [], "Done") };
out.decide = {
  reopen: R.decide(story(1, { state: "closed" }), [t1]),
  close: R.decide(s1, [done(t1), done(t2)]),
  activate: R.decide(s1, [done(t1), t2]),
  already: R.decide(story(1, { labels: ["story", "state: active"] }), [done(t1), t2]),
  idle: R.decide(s1, [t1]),
  noTasks: R.decide(s1, []),
};
out.tasksOf = R.tasksOf(s1, [t1, task(21, 2), t2]).map((t) => t.number);

// flow and burndown on fixed timestamps
const fs1 = story(1, { created_at: "2026-12-18T01:00:00Z" });
const ftasks = [done(task(11, 1), "2026-12-19T12:00:00Z"), done(task(12, 1), "2026-12-20T12:00:00Z")];
const fs2 = story(2, { created_at: "2026-12-19T01:00:00Z" });
const closedS1 = { ...fs1, state: "closed", closed_at: "2026-12-20T13:00:00Z" };
out.flow = R.flow([closedS1, fs2], ftasks, [], { from: "2026-12-18", to: "2026-12-20" });
out.burn = R.burndown(ftasks, { from: "2026-12-18", to: "2026-12-20" }).map((b) => b.open);
out.timing = R.timing(closedS1, ftasks, [{ event: "labeled", label: "state: active", issue: 1, at: "2026-12-18T12:00:00Z" }]);

// adapter with a fake fetch
const calls = [];
const raw = (n, labels, extra = {}) => ({ number: n, title: "T" + n, state: "open", url: url(n), html_url: "h", labels: labels.map((name) => ({ name })), created_at: "2026-12-18T00:00:00Z", closed_at: null, ...extra });
const fake = (status = 200) => async (u, init) => {
  calls.push([u, init?.method || "GET", init?.headers?.Authorization || ""]);
  // one list of every issue (all states, every page); children arrive with parent_issue_url, not a second query
  const body = u.includes("/issues?state=all") ? [raw(1, ["story"]), raw(5, ["story"], { pull_request: {} }), raw(11, ["task"], { parent_issue_url: url(1) })]
    : u.includes("/issues/events") ? [{ event: "labeled", label: { name: "doing" }, issue: { number: 11 }, created_at: "2026-12-18T02:00:00Z" }, { event: "closed", issue: { number: 3 }, created_at: "x" }]
    : [];
  return { ok: status < 400, status, headers: { get: (h) => (h === "x-ratelimit-reset" ? "1797560000" : null) }, json: async () => body };
};
const loaded = await client({ repo: "o/r", fetch: fake() }).load();
out.load = { stories: loaded.stories.map((s) => s.number), labels: loaded.stories[0].labels, parent: loaded.tasks[0].parent_issue_url, events: loaded.events, anon: calls.every((c) => c[2] === "") };
try { await client({ repo: "o/r", fetch: fake(403) }).load(); out.limit = null; } catch (e) { out.limit = e.message; }
calls.length = 0;
await client({ repo: "o/r", fetch: fake(), token: "tkn" }).close(7);
out.write = calls[0];

// enforcer with a fake GitHub
const fakeGh = (issues, subs) => { const did = []; return { did, issue: async (n) => issues[n], subIssues: async (n) => subs[n] || [], reopen: async (n) => did.push(["reopen", n]), close: async (n) => did.push(["close", n]), label: async (n, l) => did.push(["label", n, l]), comment: async (n, b) => did.push(["comment", n, b]) }; };
const quiet = () => {};
let gh = fakeGh({ 1: story(1, { state: "closed" }) }, { 1: [t1, done(t2)] });
await enforce({ gh, number: 1, log: quiet }); out.enforceReopen = gh.did;
gh = fakeGh({ 1: s1, 12: done(t2) }, { 1: [done(t1), done(t2)] });
await enforce({ gh, number: 12, log: quiet }); out.enforceClose = gh.did;
gh = fakeGh({ 4: { ...task(4, 99), parent_issue_url: null } }, {});
await enforce({ gh, number: 4, log: quiet }); out.enforceOrphan = gh.did;

// page
const evil = story(3, { title: '<img src=x onerror=alert(1)> Evil' });
const snap = { at: "2026-12-18T02:00:00Z", stories: [s1, evil, story(4, { state: "closed", closed_at: "2026-12-19T00:00:00Z", labels: ["story", "lane: Debt"] })], tasks: [t1, done(t2), done(task(41, 4))], events: [] };
const page = render({ snapshot: snap, now: new Date("2026-12-20T12:00:00Z") });
const data = page.match(/id="board-data">(.*?)<\/script>/s)[1];
out.page = {
  rawImg: page.includes("<img src=x"), shownImg: page.includes("&lt;img src=x"), jsonSafe: !data.includes("<img") && JSON.parse(data).stories.length === 3,
  storyCards: (V.boardHtml(snap).match(/class="story"/g) || []).length,
  columns: (V.boardHtml(snap).match(/class="colh" data-col=/g) || []).length,
  taskboardRows: (V.taskboardHtml(snap).match(/class="rowh"/g) || []).length,
  finding: V.dashboardHtml(snap, new Date("2026-12-20T12:00:00Z")).includes("2 of 3 stories are still open"),
  tabs: ["tab-board", "tab-tasks", "tab-dash", "tab-rules"].every((id) => page.includes('id="' + id + '"')),
  iterationLink: page.includes('href="iteration.html"'),
};
out.empty = render({ snapshot: null }).includes('id="board-data">null<');
console.log(JSON.stringify(out));
""" % {"s": SCRIPTS}


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class LiveBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROBE], capture_output=True, text=True, timeout=90)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)

    def test_story_column_follows_labels_and_tasks(self):
        c = self.out["col"]
        self.assertEqual(c["fresh"], "New")
        self.assertEqual(c["labelled"], "Active")
        self.assertEqual(c["doing"], "Active")
        self.assertEqual(c["oneDone"], "Active")
        self.assertEqual(c["resolved"], "Resolved")
        self.assertEqual(c["closed"], "Closed")
        self.assertEqual(c["lane"], "Unplanned")

    def test_a_story_closed_with_an_open_task_never_shows_as_closed(self):
        self.assertEqual(self.out["col"]["closedEarly"], "Resolved")
        self.assertIn("closed with 2 open tasks", self.out["flag"])

    def test_closed_is_refused_while_any_task_is_open(self):
        m = self.out["move"]
        self.assertFalse(m["open"]["ok"])
        self.assertIn("1 task is still open", m["open"]["why"])
        self.assertTrue(m["allDone"]["ok"])
        self.assertFalse(m["none"]["ok"])
        self.assertFalse(m["bad"]["ok"])

    def test_rollup_and_task_columns(self):
        self.assertEqual(self.out["rollup"], {"done": 1, "total": 3, "open": 2, "pct": 33})
        self.assertEqual(self.out["task"], ["To do", "Doing", "Done"])
        self.assertEqual(self.out["tasksOf"], [11, 12])

    def test_automation_reopens_closes_and_activates(self):
        d = self.out["decide"]
        self.assertEqual(d["reopen"][0]["act"], "reopen")
        self.assertEqual(d["close"][0]["act"], "close")
        self.assertEqual(d["activate"], [{"act": "label", "label": "state: active", "why": "a task has started"}])
        self.assertEqual(d["already"], [])
        self.assertEqual(d["idle"], [])
        self.assertEqual(d["noTasks"], [])

    def test_flow_burndown_and_timing_use_timestamps(self):
        f = self.out["flow"]
        self.assertEqual([(d["New"], d["Active"], d["Closed"]) for d in f], [(1, 0, 0), (1, 1, 0), (1, 0, 1)])
        self.assertEqual(self.out["burn"], [2, 1, 0])
        t = self.out["timing"]
        self.assertEqual(t["started"], "2026-12-18T12:00:00Z")
        self.assertEqual(t["lead"], 2.5)
        self.assertEqual(t["cycle"], 2.0)

    def test_adapter_reads_anonymously_and_drops_pull_requests(self):
        load = self.out["load"]
        self.assertEqual(load["stories"], [1])
        self.assertEqual(load["labels"], ["story"])
        self.assertTrue(load["parent"].endswith("/issues/1"))
        self.assertEqual(load["events"], [{"event": "labeled", "label": "doing", "issue": 11, "at": "2026-12-18T02:00:00Z"}])
        self.assertTrue(load["anon"])
        self.assertIn("hourly limit", self.out["limit"])
        url, method, auth = self.out["write"]
        self.assertTrue(url.endswith("/repos/o/r/issues/7"))
        self.assertEqual((method, auth), ("PATCH", "Bearer tkn"))

    def test_enforcer_applies_the_rules_on_the_story(self):
        reopen = self.out["enforceReopen"]
        self.assertEqual(reopen[0], ["reopen", 1])
        self.assertEqual(reopen[1][0:2], ["comment", 1])
        self.assertEqual(self.out["enforceClose"][0], ["close", 1])  # the event was on task 12; its story closed
        self.assertEqual(self.out["enforceOrphan"], [])

    def test_page_escapes_titles_and_shows_stories_only(self):
        p = self.out["page"]
        self.assertFalse(p["rawImg"])
        self.assertTrue(p["shownImg"])
        self.assertTrue(p["jsonSafe"])
        self.assertEqual(p["storyCards"], 3)
        self.assertEqual(p["columns"], 4)
        self.assertEqual(p["taskboardRows"], 2)
        self.assertTrue(p["finding"])
        self.assertTrue(p["tabs"])
        self.assertTrue(p["iterationLink"])
        self.assertTrue(self.out["empty"])


class BoardWorkflows(unittest.TestCase):
    def test_rules_workflow_writes_issues_only_in_its_job(self):
        wf = (ROOT / ".github" / "workflows" / "board-rules.yml").read_text(encoding="utf-8")
        self.assertIn("types: [closed, reopened, labeled, unlabeled]", wf)
        top = wf.split("jobs:")[0]
        self.assertNotIn("write", top)
        self.assertIn("issues: write", wf.split("jobs:")[1])
        self.assertIn("node site/scripts/board-enforce.mjs", wf)

    def test_pages_rebuilds_the_snapshot_when_issues_change(self):
        wf = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn("issues:\n    types:", wf)
        self.assertIn("schedule:", wf)
        self.assertIn("issues: read", wf)


REFRESH_PROBE = r"""
const calls = [];
const listeners = {};
const els = {};
const el = (id) => (els[id] ??= { id, textContent: "", innerHTML: "", value: "", hidden: false, dataset: {},
  querySelectorAll: () => [], focus() {}, setAttribute() {}, addEventListener(type, fn) { (listeners[id] ??= {})[type] = fn; } });
const g = (k, v) => Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true });
g("document", { hidden: false, getElementById: el, querySelector: () => ({ addEventListener() {} }) });
el("board-data").textContent = "null";
// a fresh cache entry, written a moment ago: the page load should use it and make no network call
const store = new Map([["homeport-board-v2", JSON.stringify({ v: 2, startedAt: Date.now(), data: { stories: [], tasks: [], events: [], at: new Date().toISOString() } })]]);
g("localStorage", { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) });
g("fetch", async (u) => { calls.push(String(u)); throw new Error("offline stub"); });
g("addEventListener", () => {});
g("setInterval", () => 0);
g("location", { hash: "", search: "", pathname: "/" });
g("history", { replaceState() {} });
const settle = () => new Promise((r) => setTimeout(r, 30));
await import("%(page)s");
await settle();
const onLoad = calls.length;
listeners["board-refresh"].click({});
await settle();
console.log(JSON.stringify({ onLoad, onClick: calls.length - onLoad }));
"""


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class RefreshButton(unittest.TestCase):
    """Refresh reads GitHub past the 10-minute cache. The page load and the timer still use the cache."""

    @classmethod
    def setUpClass(cls):
        page = (ROOT / "site" / "src" / "board-live.js").as_uri()
        run = subprocess.run([NODE, "--input-type=module", "-e", REFRESH_PROBE % {"page": page}], capture_output=True, text=True, timeout=90)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout.strip().splitlines()[-1])

    def test_the_page_load_is_served_from_the_cache(self):
        self.assertEqual(self.out["onLoad"], 0)

    def test_the_refresh_button_bypasses_the_cache(self):
        self.assertGreater(self.out["onClick"], 0, "a click on Refresh must go to GitHub")


class BoardStyles(unittest.TestCase):
    def test_story_titles_are_not_hidden_by_the_cell_heading_rule(self):
        css = (ROOT / "site" / "src" / "board.css").read_text(encoding="utf-8")
        self.assertIn(".cell h4 { display: none;", css)  # the old per-cell heading stays hidden
        self.assertIn(".cell .story h4 { display: block;", css)


if __name__ == "__main__":
    unittest.main()
