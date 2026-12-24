"""The docs hub: README, Zero to coding and the coding-apps doc are rendered onto Pages at build time."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
HOME = (SITE / "index.html").read_text(encoding="utf-8")


class DocsHub(unittest.TestCase):
    def test_build_script_renders_the_three_guides_and_fails_loudly_when_one_is_missing(self):
        script = (SITE / "scripts" / "build-docs.mjs").read_text(encoding="utf-8")
        for src in ("README.md", "ZERO_TO_CODING.md", "docs/coding-apps.md"):
            self.assertIn(src, script)
            self.assertTrue((ROOT / src).is_file(), src)
        self.assertIn("throw new Error", script)

    def test_build_runs_the_docs_step_before_vite_and_vite_has_the_pages_as_inputs(self):
        pkg = (SITE / "package.json").read_text(encoding="utf-8")
        self.assertLess(pkg.index("build-docs.mjs", pkg.index('"build"')), pkg.index("vite build"))
        vite = (SITE / "vite.config.js").read_text(encoding="utf-8")
        for page in ("docs/index.html", "docs/zero-to-coding.html", "docs/coding-apps.html"):
            self.assertIn(page, vite)

    def test_product_and_iteration_pages_are_in_the_main_nav_and_built_from_the_markdown(self):
        for script_name, sources in (("build-board.mjs", ("docs/KANBAN.md", "docs/ROADMAP.md")),
                                     ("build-product.mjs", ("docs/KANBAN.md", "docs/ROADMAP.md", "docs/TECH_DEBT.md"))):
            script = (SITE / "scripts" / script_name).read_text(encoding="utf-8")
            for src in sources:
                self.assertIn(src, script, script_name)
                self.assertTrue((ROOT / src).is_file(), src)
        shared = (SITE / "scripts" / "board-data.mjs").read_text(encoding="utf-8")
        self.assertIn("throw new Error", shared)  # a bad card fails the build
        pkg = (SITE / "package.json").read_text(encoding="utf-8")
        for builder in ("build-board.mjs", "build-product.mjs"):
            self.assertLess(pkg.index(builder, pkg.index('"build"')), pkg.index("vite build"))
        vite = (SITE / "vite.config.js").read_text(encoding="utf-8")
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        docs = (SITE / "scripts" / "build-docs.mjs").read_text(encoding="utf-8")
        for page, label in (("board", "Board"), ("product", "Product")):
            self.assertIn(f'{page}: resolve(here, "{page}.html")', vite)
            self.assertEqual(HOME.count(f'<a href="{page}.html">{label}</a>'), 2)  # header nav and mobile menu
            self.assertIn(f"/site/{page}.html", gitignore)
        # The guides take the whole header from the home page, so both links come with it (site-chrome.test.mjs).
        self.assertIn('siteChrome({ base: "../", active: "docs/" })', docs)

    def test_board_cards_use_known_lanes_statuses_phases_and_unique_ids(self):
        script = (SITE / "scripts" / "board-data.mjs").read_text(encoding="utf-8")
        statuses = re.search(r"STATUSES = \[(.*?)\]", script).group(1)
        phases = re.search(r"PHASES = \[(.*?)\]", script).group(1)
        lanes = re.findall(r'name: "(\w+)"', script)
        allowed = lambda raw: set(re.findall(r'"([^"]+)"', raw))  # noqa: E731
        text = (ROOT / "docs" / "KANBAN.md").read_text(encoding="utf-8")
        cards = text[text.index("## Cards"):]
        cards = cards[:cards.index("\n## ", 5)]
        rows = [[c.strip() for c in line.split("|")[1:-1]] for line in cards.splitlines() if line.startswith("| ")]
        rows = [r for r in rows if r[0] not in ("ID",) and not set(r[0]) <= {"-"}]
        self.assertGreaterEqual(len(rows), 10)
        ids = [r[0] for r in rows]
        self.assertEqual(len(ids), len(set(ids)), "card ids must be unique")
        roadmap = (ROOT / "docs" / "ROADMAP.md").read_text(encoding="utf-8")
        goals = set(re.findall(r"^- (G\d+):", roadmap, flags=re.M))
        self.assertGreaterEqual(len(goals), 4)
        for card_id, iteration, lane, phase, status, size, kind, goal, *_ in rows:
            self.assertEqual(len(_), 2, card_id)  # card text and proof
            self.assertTrue(iteration == "-" or iteration.isdigit(), card_id)
            self.assertIn(kind, ("Story", "Bug", "Task", "Spike"), card_id)
            self.assertIn(goal, goals | {"-"}, card_id)
            self.assertIn(lane, lanes, card_id)
            self.assertIn(phase, allowed(phases), card_id)
            self.assertIn(status, allowed(statuses), card_id)
            self.assertIn(size, ("S", "M", "L"), card_id)
        self.assertIn("Done", {r[4] for r in rows})

    def test_pages_workflow_redeploys_when_a_guide_changes(self):
        wf = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        paths = re.findall(r"paths: \[(.*?)\]", wf)
        self.assertEqual(len(paths), 2)  # push and pull_request
        for p in paths:
            for needle in ("README.md", "ZERO_TO_CODING.md", "docs/*.md"):
                self.assertIn(needle, p)

    def test_home_page_has_no_readme_links_and_points_at_the_docs_hub(self):
        self.assertNotIn("antigravity-local#", HOME)
        self.assertNotIn("README", HOME)
        self.assertIn('href="docs/"', HOME)
        self.assertIn("docs/zero-to-coding.html", HOME)
        self.assertIn("docs/coding-apps.html", HOME)
        self.assertIn("docs/#common-gotchas--troubleshooting", HOME)
        self.assertIn("python run.py --agent claude", HOME)

    def test_game_page_links_the_pages_docs_not_github_markdown(self):
        game = (SITE / "public" / "game" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("blob/main/docs/coding-apps.md", game)
        self.assertIn("../docs/coding-apps.html", game)

    def test_readme_points_at_the_website_version(self):
        self.assertIn("Read this guide on the website: https://veeresh-bikkaneti.github.io/homeport/docs/",
                      (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_generated_pages_are_not_committed(self):
        self.assertIn("/site/docs/", (ROOT / ".gitignore").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
