"""The two dashboards (Product page, Iteration board), run for real under Node with fixed data.

Skipped where Node is missing. CI installs the site deps first (see the unit job in docker.yml).
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = (ROOT / "site" / "scripts").as_uri()  # a file:// URL, which Node needs for imports on Windows
NODE = shutil.which("node")

PROBE = r"""
import { parseIteration, tideTable, goalChannels } from "%(s)s/board-charts.mjs";
import { parseCards, parseGoals, render as boardRender, STATUSES } from "%(s)s/build-board.mjs";
import { render as productRender } from "%(s)s/build-product.mjs";
import { readFileSync } from "node:fs";
const out = {};
const inline = (x) => x;
const read = (rel) => readFileSync("%(r)s/" + rel, "utf8");
const kanban = read("docs/KANBAN.md"), roadmap = read("docs/ROADMAP.md"), ledger = read("docs/TECH_DEBT.md");
const bad = (fn) => { try { fn(); return null; } catch (e) { return e.message; } };

// charts, on fixed data
out.iter = [parseIteration("Dec 9 to Dec 10, 2026"), parseIteration("Dec 28 to Jan 3, 2027"), parseIteration("Dec 9 to 10, 2026")];
const iteration = { start: "2026-12-09", end: "2026-12-10" };
const now = new Date("2026-12-10T12:00:00Z");
// 3 merges on Dec 9, 1 on Dec 10, 1 on Nov 14, and one outside the 42-day window (Oct 1).
const dates = ["2026-12-09", "2026-12-09", "2026-12-09", "2026-12-10", "2026-11-14", "2026-10-01"];
out.tide = tideTable({ merges: { dates }, now, iteration });
out.shallow = tideTable({ merges: { dates: null, why: "this checkout is shallow" }, now, iteration });
const goals = [{ id: "G1", name: "One", when: "Next", note: "n", hue: 10 }, { id: "G2", name: "Two", when: "Next", note: "n", hue: 20 }, { id: "G3", name: "Three", when: "Next", note: "n", hue: 30 }];
const card = (id, goal, status, lane = "Product") => ({ id, goal, status, lane });
const cards = [card("A-1", "G1", "Done"), card("A-2", "G1", "Done"), card("A-3", "G2", "Done"), card("A-4", "G2", "Backlog"), card("A-5", "G3", "Backlog")];
out.goals = goalChannels({ goals, cards, statuses: STATUSES, inline });

// parser errors
const cell = (over = {}) => { const r = { id: "A-1", iter: "1", lane: "Product", phase: "Build", status: "Done", size: "S", type: "Bug", goal: "-", text: "t", proof: "p", ...over }; return [r.id, r.iter, r.lane, r.phase, r.status, r.size, r.type, r.goal, r.text, r.proof]; };
out.errors = {
  iteration: bad(() => parseIteration("someday")),
  when: bad(() => parseGoals({ bullets: ["G1: A | Sometime | x"] })),
  type: bad(() => parseCards({ rows: [cell({ type: "Epic" })] }, goals)),
  goal: bad(() => parseCards({ rows: [cell({ goal: "G9" })] }, goals)),
  iter: bad(() => parseCards({ rows: [cell({ iter: "soon" })] }, goals)),
  nineCells: bad(() => parseCards({ rows: [cell().slice(1)] }, goals)),
};

// hand-edit mistakes on the real markdown
const args = (k = kanban, r = roadmap) => ({ kanban: k, roadmap: r, ledger, merges: { dates }, now });
const row = (k, id) => k.split("\n").find((l) => l.startsWith("| " + id + " |"));
out.hostile = {
  pipe: bad(() => boardRender(args(kanban.replace(row(kanban, "D-04"), row(kanban, "D-04").replace("Home Chat page says", "Home Chat | page says"))))),
  noColon: bad(() => boardRender(args(kanban.replace("- Unit tests: 2,000+", "- Unit tests 2,000+")))),
  noReview: bad(() => boardRender(args(kanban.replace("## Review", "## Notes")))),
  badStatus: bad(() => boardRender(args(kanban.replace("- Status: Closed", "- Status: Finished")))),
  noGoalsSection: bad(() => boardRender(args(kanban, roadmap.replace("## Goals", "## Bets")))),
  deliveredNotDone: bad(() => productRender(args(kanban.replace(row(kanban, "D-06"), row(kanban, "D-06").replace("| Done |", "| Testing |"))))),
  openCardInArchive: bad(() => productRender(args(kanban.replace(row(kanban, "D-09"), row(kanban, "D-09").replace("| Done |", "| Ready |"))))),
  blankMeasure: bad(() => productRender(args(kanban, roadmap.replace("- Measure: OPEN |", "- Measure: |")))),
  badPillar: bad(() => productRender(args(kanban, roadmap.replace("- One command setup: Tested |", "- One command setup: Probably |")))),
  noDecisions: bad(() => productRender(args(kanban, roadmap.replace("## Decisions", "## Notes")))),
};
const evilBoard = boardRender(args(kanban.replace("**Tester prompts**", "<img src=x onerror=alert(1)> **Tester prompts**")));
const evilProduct = productRender(args(kanban.replace("**Run the blackbox end-to-end prompt.**", "<img src=x onerror=alert(1)> **Run it.**")));
// The product page takes its backlog from Issues, so a hostile issue title is fed through a fake snapshot.
const issue = (number, title, state, labels) => ({ number, title, state, labels, url: "u/" + number, html_url: "https://example.test/issues/" + number, milestone: null });
const snap = { at: "2026-12-23T00:00:00Z", tasks: [], events: [], stories: [issue(900, "<img src=x onerror=alert(1)> hostile", "open", ["story"]), issue(901, "A plain bug", "open", ["story", "bug"]), issue(902, "Already done", "closed", ["story"])] };
const snapProduct = productRender({ ...args(), snap });
out.escaped = { raw: evilBoard.includes("<img src=x") || evilProduct.includes("<img src=x") || snapProduct.includes("<img src=x"), shown: evilBoard.includes("&lt;img src=x") && snapProduct.includes("&lt;img src=x") };
out.snapRows = (snapProduct.match(/<tr data-type=/g) || []).length;

// the real pages
const board = boardRender(args()), product = productRender(args());
const count = (html, re) => (html.match(re) || []).length;
const ids = (html) => [...html.matchAll(/id="card-([a-z0-9-]+)"/g)].map((m) => m[1]);
out.board = { cards: ids(board), tide: board.includes('class="tide"'), heading: board.includes('id="board-h"'), productLink: board.includes('href="product.html"'), merged: /<b>4<\/b><span>Merged this iteration/.test(board), planning: board.includes("N-01"), planLink: board.includes('href="product.html#backlog"'), noReady: board.includes("No Ready cards") };
out.product = {
  goalCount: count(product, /class="goal"/g), columns: count(product, /class="rcol"/g), pillars: count(product, /class="pillar"/g),
  openChips: count(product, /class="openchip"/g), backlogRows: count(product, /<tr data-type=/g), tide: product.includes('class="tide"'),
  boardLink: product.includes('href="board.html"'), cards: ids(product).length,
};
console.log(JSON.stringify(out));
""" % {"s": SCRIPTS, "r": ROOT.as_posix()}

KANBAN = (ROOT / "docs" / "KANBAN.md").read_text(encoding="utf-8")
ROADMAP = (ROOT / "docs" / "ROADMAP.md").read_text(encoding="utf-8")


def card_rows(text):
    section = text[text.index("## Cards"):]
    section = section[:section.index("\n## ", 5)]
    rows = [[c.strip() for c in line.split("|")[1:-1]] for line in section.splitlines() if line.startswith("| ")]
    return [r for r in rows if r[0] != "ID" and not set(r[0]) <= {"-"}]


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class DashboardRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROBE], capture_output=True, text=True, timeout=90)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)

    # charts
    def test_iteration_dates_parse_including_a_year_boundary(self):
        one, crossing, short = self.out["iter"]
        self.assertEqual(one, {"start": "2026-12-09", "end": "2026-12-10"})
        self.assertEqual(crossing, {"start": "2026-12-28", "end": "2027-01-03"})
        self.assertEqual(short, {"start": "2026-12-09", "end": "2026-12-10"})

    def test_tide_table_counts_real_merge_dates_in_the_window_only(self):
        tide = self.out["tide"]
        self.assertEqual(tide.count('class="day"'), 42)
        self.assertIn("Dec 9: 3 pull requests merged", tide)
        self.assertIn("Dec 10: 1 pull request merged", tide)
        self.assertIn("5 pull requests merged in 6 weeks", tide)  # Oct 1 is outside the window
        self.assertIn("busiest day 3 on Dec 9", tide)
        self.assertIn("4 in this iteration", tide)
        self.assertEqual(tide.count("data-iter"), 2)

    def test_tide_table_says_so_instead_of_drawing_when_history_is_missing(self):
        self.assertIn("full git history", self.out["shallow"])
        self.assertNotIn('class="day"', self.out["shallow"])

    def test_goal_channels_report_docked_under_way_and_moored(self):
        goals = self.out["goals"]
        for state in ("docked", "under-way", "moored"):
            self.assertIn(f'data-state="{state}"', goals)
        self.assertIn("G1 One: 2 of 2 cards done", goals)
        self.assertIn("G2 Two: 1 of 2 cards done", goals)

    # parsers and hand-edit mistakes fail the build instead of rendering wrong
    def test_bad_cells_fail_the_build_with_a_message_that_says_what_to_fix(self):
        e = self.out["errors"]
        self.assertIn("Dec 9 to Dec 10, 2026", e["iteration"])
        self.assertIn("Delivered, Now, Next, Later", e["when"])
        self.assertIn("type must be one of", e["type"])
        self.assertIn('unknown goal "G9"', e["goal"])
        self.assertIn('Iter must be an iteration number or "-"', e["iter"])
        self.assertIn("expected 10", e["nineCells"])

    def test_hand_edit_mistakes_fail_the_build_instead_of_rendering_wrong(self):
        h = self.out["hostile"]
        self.assertIn("expected 10", h["pipe"])  # a | in card text used to shift text into the Proof cell
        self.assertIn('needs a "Label: value" colon', h["noColon"])
        self.assertIn('missing the "## review" section', h["noReview"])
        self.assertIn("must be one of Planned, Active, Closed", h["badStatus"])
        self.assertIn('missing the "## goals" section', h["noGoalsSection"])
        self.assertIn("G5 is marked Delivered but D-06 is not Done", h["deliveredNotDone"])
        self.assertIn("holds only Done cards; move D-09 to GitHub Issues", h["openCardInArchive"])
        self.assertIn('non-empty "measure" line', h["blankMeasure"])
        self.assertIn('state "Probably" must be one of', h["badPillar"])
        self.assertIn('missing the "## decisions" section', h["noDecisions"])

    def test_raw_html_in_the_markdown_is_shown_as_text_never_rendered(self):
        self.assertFalse(self.out["escaped"]["raw"])
        self.assertTrue(self.out["escaped"]["shown"])

    # the two real pages keep their levels apart
    def test_iteration_board_shows_only_that_iterations_cards_and_leaves_product_things_off(self):
        board = self.out["board"]
        expected = sorted(r[0].lower() for r in card_rows(KANBAN) if r[1] == "1")
        self.assertEqual(sorted(board["cards"]), expected)
        self.assertGreaterEqual(len(expected), 5)
        self.assertFalse(board["tide"])  # delivery history is a product-level chart
        self.assertTrue(board["heading"])
        self.assertTrue(board["productLink"])
        self.assertTrue(board["merged"])  # 4 = the fixed merge dates that fall inside the iteration window
        self.assertFalse(board["planning"])  # the open cards moved to GitHub Issues, so the markdown has none to list
        self.assertTrue(board["planLink"])  # a closed iteration points at the live backlog
        self.assertFalse(board["noReady"])

    def test_product_dashboard_has_goal_pillars_roadmap_backlog_and_delivery(self):
        product = self.out["product"]
        # The backlog is read from GitHub Issues. This build has no snapshot, so it has no backlog rows; the Done
        # archive rows (iteration "-") are no longer counted as backlog.
        self.assertEqual(product["backlogRows"], 0)
        self.assertEqual(self.out["snapRows"], 2)  # the two open issues; the closed one is not backlog
        self.assertEqual(product["columns"], 4)  # Delivered, Now, Next, Later
        self.assertEqual(product["goalCount"], len(re.findall(r"^- G\d+:", ROADMAP, flags=re.M)))
        self.assertEqual(product["pillars"], len(re.findall(r"^- [^:]+: (?:Measured|Tested|Asserted|Not measured) \|", ROADMAP, flags=re.M)))
        self.assertTrue(product["tide"])
        self.assertTrue(product["boardLink"])
        self.assertEqual(product["cards"], 0)  # the backlog is a table, not swim-lane cards

    # the owner's open numbers stay visible and few
    def test_product_goal_numbers_are_open_markers_and_never_more_than_three(self):
        section = ROADMAP[ROADMAP.index("## Product goal"):ROADMAP.index("## Pillars")]
        open_lines = re.findall(r"^- [^:]+: OPEN\b", section, flags=re.M)
        self.assertLessEqual(len(open_lines), 3)  # the lean loop caps OPEN markers at three per artifact
        self.assertEqual(self.out["product"]["openChips"], len(open_lines))

    def test_decision_log_has_decision_why_and_revisit_trigger(self):
        section = ROADMAP[ROADMAP.index("## Decisions"):]
        self.assertGreaterEqual(len(re.findall(r"^- .+\|.+\|.+$", section, flags=re.M)), 3)

    # workflows
    def test_unit_job_installs_the_site_deps_so_this_test_can_import_marked(self):
        wf = (ROOT / ".github" / "workflows" / "docker.yml").read_text(encoding="utf-8")
        self.assertLess(wf.index("npm ci"), wf.index("python -m unittest discover"))

    def test_pages_workflow_checks_out_full_history_for_the_tide_table(self):
        wf = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        self.assertIn("fetch-depth: 0", wf)


if __name__ == "__main__":
    unittest.main()
