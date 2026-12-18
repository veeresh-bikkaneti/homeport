"""The live board laid out like Azure Boards: swim lanes, WIP limits, Definition of Done, the assigned agent,
and test cases as children of a story. Runs the real modules under Node with fixed issues; no network.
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
const out = {};
const url = (n) => "https://api.github.com/repos/o/r/issues/" + n;
const story = (n, over = {}) => ({ number: n, title: "Story " + n, state: "open", url: url(n), html_url: "h" + n, labels: ["story", "lane: Product"], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: null, milestone: { title: "Sprint 2", due_on: null, created_at: "2026-12-18T01:00:00Z" }, ...over });
const kid = (n, parent, label, over = {}) => ({ number: n, title: label + " " + n, state: "open", url: url(n), html_url: "h" + n, labels: [label], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: url(parent), milestone: null, ...over });
const shut = (i, reason = "completed") => ({ ...i, state: "closed", closed_at: "2026-12-19T00:00:00Z", state_reason: reason });

out.agent = [R.agentOf(story(1, { labels: ["story", "agent: opencode"], assignees: ["someone"] })), R.agentOf(story(1, { assignees: ["veeresh"] })), R.agentOf(story(1))];
out.outcome = [R.testOutcome(shut(kid(5, 1, "test"))), R.testOutcome(kid(5, 1, "test", { labels: ["test", "test: failed"] })), R.testOutcome(kid(5, 1, "test")), R.testOutcome(shut(kid(5, 1, "test"), "not_planned"))];
out.swim = [R.swimlaneOf(story(1, { labels: ["story", "lane: Debt", "P0"] })), R.swimlaneOf(story(1))];

// a story whose tasks are done but a test is still open is not Closed
const t1 = shut(kid(11, 1, "task")), x1 = kid(12, 1, "test");
const data = { stories: [story(1, { state: "closed", closed_at: "2026-12-19T00:00:00Z" })], tasks: [t1], tests: [x1], events: [] };
const board = V.boardHtml(data);
out.openTestBlocksClosed = board.includes('data-col="Resolved"') && !/class="cell" data-col="Closed"><h4 class="sr">Product, Closed<\/h4><ul/.test(board);
out.testsShown = board.includes("0/1 tests passed");

// lanes, WIP, Definition of Done, agent on the card and on each child row
const many = Array.from({ length: 5 }, (_, i) => story(20 + i, { labels: ["story", "lane: Quality", "state: active", "agent: claude"] }));
const busy = { stories: [...many, story(30, { labels: ["story", "lane: Debt", "P0"] })], tasks: [kid(40, 20, "task", { labels: ["task", "agent: opencode"] })], tests: [], events: [] };
const b2 = V.boardHtml(busy);
out.lanes = [...b2.matchAll(/class="swim" data-lane="([^"]+)"/g)].map((m) => m[1]);
out.wipOver = /class="wip over"[^>]*>5\/4</.test(b2);
out.noWipOnEnds = !/data-col="New"><span>New<\/span> <b class="wip"[^>]*title=/.test(b2) && !/data-col="Closed"><span>Closed<\/span> <b class="wip"[^>]*title=/.test(b2);
out.dod = (b2.match(/class="dod"/g) || []).length;
out.agentOnCard = b2.includes('title="Assigned to claude"');
out.agentOnTask = b2.includes('title="Assigned to opencode"');
out.unassigned = b2.includes("Unassigned");
out.escaped = !V.boardHtml({ stories: [story(9, { labels: ["story", "agent: <b>x"] })], tasks: [], tests: [], events: [] }).includes("<b>x");
out.taskboardAgent = V.taskboardHtml(busy).includes('title="Assigned to opencode"');
console.log(JSON.stringify(out));
""" % {"s": SCRIPTS}


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class AzureBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROBE], capture_output=True, text=True, timeout=90)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)

    def test_agent_comes_from_the_agent_label_then_the_assignee(self):
        self.assertEqual(self.out["agent"], ["opencode", "veeresh", ""])

    def test_test_case_outcomes(self):
        self.assertEqual(self.out["outcome"], ["Passed", "Failed", "Not run", "Not run"])

    def test_p0_goes_to_the_expedite_lane(self):
        self.assertEqual(self.out["swim"], ["Expedite", "Product"])
        self.assertEqual(self.out["lanes"][0], "Expedite")
        self.assertIn("Quality", self.out["lanes"])

    def test_an_open_test_keeps_the_story_out_of_closed(self):
        self.assertTrue(self.out["openTestBlocksClosed"])
        self.assertTrue(self.out["testsShown"])

    def test_wip_limits_are_soft_and_skip_the_end_columns(self):
        self.assertTrue(self.out["wipOver"])
        self.assertTrue(self.out["noWipOnEnds"])

    def test_every_column_has_a_definition_of_done(self):
        self.assertEqual(self.out["dod"], 4)

    def test_the_assigned_agent_shows_on_cards_and_child_rows(self):
        self.assertTrue(self.out["agentOnCard"])
        self.assertTrue(self.out["agentOnTask"])
        self.assertTrue(self.out["unassigned"])
        self.assertTrue(self.out["taskboardAgent"])
        self.assertTrue(self.out["escaped"])


if __name__ == "__main__":
    unittest.main()
