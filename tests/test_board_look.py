"""The live board (site/board.html) wears the site's own theme (owner decision, Dec 23, 2026; it replaces the light
Dec 20 mockup skin and keeps that mockup's structure).

Checks the shared header and footer, tokens, bundled fonts, the tabs, the single-grid lane layout, read-only
"Open #N" links, and agent and test lines. No network.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = (ROOT / "site" / "scripts").as_uri()
NODE = shutil.which("node")

PROBE = r"""
const V = await import("%(s)s/board-view.mjs");
const { render } = await import("%(s)s/build-live-board.mjs");
const url = (n) => "https://api.github.com/repos/o/r/issues/" + n;
const story = (n, over = {}) => ({ number: n, title: "Story " + n, state: "open", url: url(n), html_url: "https://github.com/o/r/issues/" + n, labels: ["story", "lane: Product"], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: null, milestone: { title: "Sprint 2", due_on: "2026-12-31T23:59:59Z", created_at: "2026-12-18T01:00:00Z" }, ...over });
const kid = (n, parent, label, over = {}) => ({ number: n, title: label + " " + n, state: "open", url: url(n), html_url: "https://github.com/o/r/issues/" + n, labels: [label], assignees: [], created_at: "2026-12-18T01:00:00Z", closed_at: null, parent_issue_url: url(parent), milestone: null, ...over });
const shut = (i) => ({ ...i, state: "closed", closed_at: "2026-12-19T00:00:00Z", state_reason: "completed" });

const snap = {
  at: "2026-12-20T10:00:00Z",
  stories: [
    story(1, { labels: ["story", "lane: Product", "agent: claude"] }),
    story(2, { labels: ["story", "lane: Quality"] }),
  ],
  tasks: [
    kid(11, 1, "task", { labels: ["task", "agent: claude"] }),
    kid(12, 1, "task", { labels: ["task", "agent: opencode"] }),
  ],
  tests: [
    shut(kid(21, 1, "test")),
    kid(22, 1, "test", { labels: ["test", "test: failed"] }),
  ],
  events: [],
};
const page = render({ snapshot: snap, now: new Date("2026-12-20T12:00:00Z") });
const board = V.boardHtml(snap);
console.log(JSON.stringify({ page, board }));
""" % {"s": SCRIPTS}


@real_tool
@unittest.skipUnless(NODE, "node is not installed")
class BoardLook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([NODE, "--input-type=module", "-e", PROBE], capture_output=True, text=True, timeout=90)
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.out = json.loads(run.stdout)
        cls.css = (ROOT / "site" / "src" / "board-page.css").read_text(encoding="utf-8")
        cls.entry = (ROOT / "site" / "src" / "board-page.js").read_text(encoding="utf-8")

    def test_uses_the_site_theme_and_no_colors_of_its_own(self):
        self.assertIn('import "./styles.css";', self.entry)
        self.assertLess(self.entry.index("./styles.css"), self.entry.index("./board-page.css"))
        self.assertIn('<meta name="color-scheme" content="dark">', self.out["page"])
        self.assertNotIn("light-dark(", self.css)
        self.assertNotRegex(self.css, r":root|--(?:bg|ink|teal|card|text|panel|edge|holo)\s*:")  # tokens live in styles.css
        for tok in ("var(--panel)", "var(--edge)", "var(--holo)", "var(--muted)", "var(--display)"):
            self.assertIn(tok, self.css)

    def test_bundles_the_site_fonts_and_nothing_else(self):
        self.assertEqual(set(re.findall(r"@fontsource/([a-z-]+)", self.entry)),
                         {"big-shoulders-display", "atkinson-hyperlegible-next", "ibm-plex-mono"})
        for old in ("Caslon", "Inter"):
            self.assertNotIn(old, self.css)
        self.assertNotIn("fonts.googleapis.com", self.out["page"])

    def test_has_the_site_header_and_footer(self):
        page = self.out["page"]
        self.assertIn('src="src/board-page.js"', page)
        self.assertIn('<a href="board.html" class="on" aria-current="page">Board</a>', page)
        for href in ("index.html#guide", "game/", "docs/", "product.html"):
            self.assertIn(f'<a href="{href}">', page)
        self.assertEqual(page.count("<footer>"), 1)

    def test_has_the_view_switch_three_tabs_and_the_live_note(self):
        page = self.out["page"]
        for label in ("Product", "Tech", "Board", "Backlog", "Pull requests"):
            self.assertIn(f">{label}</button>", page)
        self.assertIn("Move work there; this page follows within 10 minutes.", page)

    def test_four_flat_columns_and_no_lane_grid(self):
        self.assertIn('class="columns"', self.out["board"])
        self.assertIn("grid-template-columns: repeat(4, minmax(0, 1fr))", self.css)
        self.assertNotIn('class="swim"', self.out["board"])

    def test_the_view_switch_keeps_one_place_in_both_views(self):
        # The two titles differ in length; a wrapping flex row moved the switch from right to left on Tech.
        self.assertIn(".board-page main .bhero { display: grid; grid-template-columns: minmax(0, 1fr) auto;", self.css)
        self.assertIn(".board-page main .bhero .controls { grid-column: 2; grid-row: 1;", self.css)
        self.assertNotIn(".bhero { display: flex; flex-wrap: wrap;", self.css)

    def test_open_issue_links_and_no_move_menu_or_drag(self):
        board = self.out["board"]
        self.assertIn(">Open #1</a>", board)
        self.assertIn(">Open #2</a>", board)
        self.assertNotIn("<select", board)
        self.assertNotIn("draggable=", board)

    def test_agent_and_tests_lines_and_task_agent_dedup(self):
        board = self.out["board"]
        self.assertIn("1/2 tests passed", board)
        self.assertIn("1 failed", board)
        self.assertIn("Unassigned", board)
        # Task 11 shares story 1's agent (claude), so it is not repeated on the task row.
        self.assertIn('title="Assigned to opencode"', board)
        row = board.split("task 11")[1].split("</li>")[0]
        self.assertNotIn("claude", row)
        self.assertIn('title="Assigned to opencode"', board.split("task 12")[1].split("</li>")[0])


if __name__ == "__main__":
    unittest.main()
