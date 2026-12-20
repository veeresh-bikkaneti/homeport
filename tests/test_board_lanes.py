"""One source of truth for the board, and swim lanes that say something.

The live board (site/board.html, GitHub Issues) is the only current board. Its lane headers carry open stories,
task progress, flags and the agents holding the work; a lane with nothing open starts folded and a lane with no
stories is left out. The iteration page is an archive, and the product page reads the sprint from the same snapshot.

Runs the real modules under Node with fixed issues, so no test touches the network. Skipped where Node is missing.
"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = (ROOT / "site" / "scripts").as_uri()
DOCS = (ROOT / "docs").as_uri()
NODE = shutil.which("node")

PROBE = r"""
const V = await import("%(s)s/board-view.mjs");
const C = await import("%(s)s/board-charts.mjs");
const { render: product, sprintWindow } = await import("%(s)s/build-product.mjs");
const { render: iteration } = await import("%(s)s/build-board.mjs");
const { render: live } = await import("%(s)s/build-live-board.mjs");
const { readFileSync } = await import("node:fs");
const read = (f) => readFileSync(new URL("%(d)s/" + f), "utf8");
const out = {};
const url = (n) => "https://api.github.com/repos/o/r/issues/" + n;
const story = (n, over = {}) => ({ number: n, title: "Story " + n, state: "open", url: url(n), html_url: "h" + n, labels: ["story", "lane: Product"], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: null, milestone: { title: "Sprint 2", due_on: "2026-12-31T23:59:59Z", created_at: "2026-12-18T01:00:00Z" }, ...over });
const kid = (n, parent, label, over = {}) => ({ number: n, title: label + " " + n, state: "open", url: url(n), html_url: "h" + n, labels: [label], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: url(parent), milestone: null, ...over });
const shut = (i) => ({ ...i, state: "closed", closed_at: "2026-12-19T00:00:00Z", state_reason: "completed" });
const lanes = (html) => [...html.matchAll(/<details class="swim" data-lane="([^"]+)" data-open="(\d+)"( open)?>/g)].map((m) => ({ lane: m[1], open: Number(m[2]), unfolded: Boolean(m[3]) }));

// Product has one story with a task done, Quality holds an agent, Debt is all closed, Platform and Docs are empty.
const data = {
  stories: [
    story(1, { labels: ["story", "lane: Product", "state: active"] }),
    story(2, { labels: ["story", "lane: Quality", "agent: claude"] }),
    story(3, { labels: ["story", "lane: Debt"], state: "closed", closed_at: "2026-12-19T00:00:00Z" }),
    story(4, { labels: ["story", "lane: Docs"], state: "closed", closed_at: "2026-12-19T00:00:00Z" }),
  ],
  tasks: [shut(kid(11, 1, "task")), kid(12, 1, "task"), kid(21, 2, "task"), shut(kid(31, 3, "task")), kid(41, 4, "task")],
  tests: [], events: [], at: "2026-12-20T10:00:00Z",
};
const board = V.boardHtml(data);
out.lanes = lanes(board);
out.note = (board.match(/class="lanenote">([^<]*)</) || [])[1] || "";
out.productHeader = (board.match(/data-lane="Product"[^>]*><summary>(.*?)<\/summary>/) || [])[1] || "";
out.qualityHeader = (board.match(/data-lane="Quality"[^>]*><summary>(.*?)<\/summary>/) || [])[1] || "";
out.debtHeader = (board.match(/data-lane="Debt"[^>]*><summary>(.*?)<\/summary>/) || [])[1] || "";
out.docsHeader = (board.match(/data-lane="Docs"[^>]*><summary>(.*?)<\/summary>/) || [])[1] || "";

const mineOf = (s, tasks) => ({ s, tasks, tests: [], col: "New" });
out.stats = V.laneStats([mineOf(story(1), [shut(kid(11, 1, "task")), kid(12, 1, "task")]), mineOf(story(2, { labels: ["story", "agent: claude"] }), [])]);
out.escaped = !V.boardHtml({ stories: [story(9, { labels: ["story", "lane: Product", "agent: <i>x"] })], tasks: [], tests: [], events: [] }).includes("<i>x");

// sprint numbers, shared with the product page
out.brief = V.sprintBrief(data);
out.window = [sprintWindow(null, new Date("2026-12-20T00:00:00Z")), sprintWindow(data, new Date("2026-12-20T00:00:00Z"))];

// the delivery chart outlines a window only when it is given one
const dates = ["2026-12-18", "2026-12-19", "2026-12-19"];
const plain = C.tideTable({ merges: { dates }, now: new Date("2026-12-20T00:00:00Z") });
const outlined = C.tideTable({ merges: { dates }, now: new Date("2026-12-20T00:00:00Z"), iteration: { start: "2026-12-18", end: "2026-12-19", label: "Sprint 2" } });
out.tide = { plainOutline: plain.includes("data-iter"), plainWords: plain.includes("iteration"), outlined: (outlined.match(/data-iter/g) || []).length, words: outlined.includes("3 in Sprint 2") };

// pages built from the repo's own markdown
const kanban = read("KANBAN.md"), roadmap = read("ROADMAP.md"), ledger = read("TECH_DEBT.md");
const withSnap = product({ kanban, roadmap, ledger, snap: data });
const noSnap = product({ kanban, roadmap, ledger });
out.product = {
  strip: withSnap.includes("Sprint 2") && withSnap.includes('class="sprintstates"'),
  stripNumbers: /<b>1<\/b><span>Active/.test(withSnap) && /<b>2<small>\/5<\/small><\/b> tasks and tests done across 4 stories/.test(withSnap),
  fallback: noSnap.includes("could not be read") && !noSnap.includes('class="sprintstates"'),
  dated: noSnap.includes("last edited"),
  linksLive: noSnap.includes('href="board.html"'),
  linksArchive: noSnap.includes('href="iteration.html"'),
  oldWords: noSnap.includes("iteration board"),
};
const arch = iteration({ kanban, roadmap });
out.archive = {
  banner: arch.includes('class="archive"') && arch.includes("This is an archive"),
  liveLink: arch.includes('href="board.html"'),
  title: (arch.match(/<title>([^<]*)<\/title>/) || [])[1],
  columns: [...arch.matchAll(/<div class="lanehead".*?<\/div>/gs)].map((m) => (m[0].match(/data-status="/g) || []).length)[0],
  cols: arch.includes('style="--cols:'),
  navHighlightsBoard: /<a href="board.html" class="on"/.test(arch),
};
const liveHtml = live({ snapshot: data });
out.live = { archiveLink: liveHtml.includes('href="iteration.html">archive</a>'), onlyBoard: liveHtml.includes("only current board") };
console.log(JSON.stringify(out));
""" % {"s": SCRIPTS, "d": DOCS}


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class BoardLanes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROBE], capture_output=True, text=True, timeout=90)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)

    def test_a_lane_with_nothing_open_starts_folded_and_an_empty_lane_is_left_out(self):
        by = {x["lane"]: x for x in self.out["lanes"]}
        self.assertEqual(list(by), ["Product", "Quality", "Debt", "Docs"])  # Platform has no stories, so it is left out
        self.assertTrue(by["Product"]["unfolded"])
        self.assertTrue(by["Quality"]["unfolded"])
        self.assertFalse(by["Debt"]["unfolded"])  # its only story is closed
        self.assertEqual(by["Debt"]["open"], 0)
        self.assertTrue(by["Docs"]["unfolded"])  # closed with a task still open: it is flagged, so it stays in view
        self.assertIn("1 flagged", self.out["docsHeader"])
        self.assertEqual(self.out["note"], "No stories in Platform.")

    def test_a_lane_header_carries_open_stories_and_task_progress(self):
        self.assertIn("1 story, 1 open (1 active)", self.out["productHeader"])
        self.assertIn("1/2 tasks and tests done", self.out["productHeader"])
        self.assertIn('aria-label="1 of 2 done"', self.out["productHeader"])
        self.assertIn("1 story, all closed", self.out["debtHeader"])

    def test_a_lane_header_names_the_agents_that_hold_the_work_and_says_nothing_when_nobody_does(self):
        self.assertIn("held by claude", self.out["qualityHeader"])
        self.assertNotIn("held by", self.out["productHeader"])

    def test_lane_stats_count_flags_and_holders(self):
        st = self.out["stats"]
        self.assertEqual((st["stories"], st["open"], st["done"], st["total"], st["pct"]), (2, 2, 1, 2, 50))
        self.assertEqual(st["holders"], ["claude"])
        self.assertEqual(st["flagged"], 0)

    def test_an_agent_label_is_text_never_markup(self):
        self.assertTrue(self.out["escaped"])

    def test_sprint_numbers_come_from_the_snapshot(self):
        b = self.out["brief"]
        self.assertEqual(b["title"], "Sprint 2")
        self.assertEqual((b["stories"], b["done"], b["total"]), (4, 2, 5))
        self.assertEqual(b["by"], {"New": 1, "Active": 1, "Resolved": 1, "Closed": 1})

    def test_the_delivery_chart_outlines_the_sprint_or_nothing(self):
        none, win = self.out["window"]
        self.assertIsNone(none)
        self.assertEqual((win["start"], win["end"], win["label"]), ("2026-12-18", "2026-12-31", "Sprint 2"))
        t = self.out["tide"]
        self.assertFalse(t["plainOutline"])
        self.assertFalse(t["plainWords"])
        self.assertEqual(t["outlined"], 2)
        self.assertTrue(t["words"])

    def test_the_product_page_shows_the_sprint_and_still_builds_without_a_snapshot(self):
        p = self.out["product"]
        self.assertTrue(p["strip"])
        self.assertTrue(p["stripNumbers"])
        self.assertTrue(p["fallback"])
        self.assertTrue(p["dated"])  # the markdown roadmap and backlog say when they were last edited
        self.assertTrue(p["linksLive"])
        self.assertTrue(p["linksArchive"])
        self.assertFalse(p["oldWords"])  # nothing still calls the closed markdown page "the iteration board"

    def test_the_iteration_page_is_an_archive_that_points_at_the_live_board(self):
        a = self.out["archive"]
        self.assertTrue(a["banner"])
        self.assertTrue(a["liveLink"])
        self.assertIn("archive", a["title"])
        self.assertEqual(a["columns"], 1)  # every card ended in Done, so no row of "nothing here" columns
        self.assertTrue(a["cols"])
        self.assertFalse(a["navHighlightsBoard"])
        self.assertTrue(self.out["live"]["archiveLink"])
        self.assertTrue(self.out["live"]["onlyBoard"])


if __name__ == "__main__":
    unittest.main()
