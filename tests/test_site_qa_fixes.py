"""One check per live-site defect from the Dec 13 report-only QA walk.

Static reads, plus the Node link tests run for real (skipped where Node is missing).
"""
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from real_tool import real_tool

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


GAME = read("site/public/game/index.html")


class Links(unittest.TestCase):
    @real_tool
    @unittest.skipUnless(NODE and (ROOT / "site" / "node_modules" / "marked").is_dir(), "needs Node and the site deps")
    def test_the_node_link_tests_pass(self):
        run = subprocess.run([NODE, "--test", "scripts/build-docs.test.mjs"], cwd=ROOT / "site",
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


class Phone(unittest.TestCase):
    def test_guide_pages_keep_their_links_on_a_phone(self):
        # styles.css hides every nav under 900px; the home page has a Menu button, the guides do not.
        css = read("site/src/docs.css")
        narrow = css[css.index("@media (max-width: 900px)"):]
        self.assertRegex(narrow, r"\.docs-page \.bar nav \{[^}]*display: flex")


class Game(unittest.TestCase):
    def test_every_station_has_a_place_to_aim_at(self):
        offsets = re.search(r"var ENEMY_X=\[([0-9, ]+)\]", GAME).group(1).split(",")
        self.assertEqual(len(offsets), len(re.findall(r"\{short:'", GAME)))

    def test_the_arrow_keys_work_without_clicking_the_stage_first(self):
        handler = GAME[GAME.index("document.addEventListener('keydown',function(e){"):]
        handler = handler[:handler.index("\n});")]
        self.assertIn("ArrowRight", handler)
        self.assertIn("ArrowLeft", handler)
        self.assertIn(".gscreen.open", handler)  # not while a title or pause screen covers the level
        self.assertIn("e.altKey", handler)  # Alt+Left stays the browser's Back

    def test_a_link_to_the_site_does_not_say_github(self):
        self.assertNotRegex(GAME, r'href="\.\./docs/[^"]*"[^>]*>[^<]*GitHub')


class Words(unittest.TestCase):
    def test_the_home_page_states_the_whole_14b_rule(self):
        # agl/core/ranking.py hardware_tier_model: 15 GB VRAM, or 8 GB VRAM with 32 GB RAM.
        self.assertIn("8 GB of VRAM plus 32 GB of RAM", read("site/index.html"))


if __name__ == "__main__":
    unittest.main()
