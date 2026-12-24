"""The product is called Homeport, wears the approved logo, and the pages agree with run.py.

Static reads only: no Node, no browser, no processes. Google's own product names (the Antigravity SDK,
the app, the IDE, the harness) are theirs and stay as they are."""
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
WEB = ROOT / "agl" / "ui" / "homeport_web"
BRAND = SITE / "public" / "brand"
LOGO_SHA = {
    "homeport-logo.svg": "922552303c86fdb7ecc4a57f0a77af8486224408cbb08c82368d3434203fad9c",
    "homeport-mark.svg": "6208ac343fda5d441eb8f90ef73e6b684a11d192edf15619bdb4d4d3cb528a9a",
}
NAMED = (
    "README.md", "ZERO_TO_CODING.md", "docs/ARCHITECTURE.md", "docs/FLOWS.md", "docs/PRODUCT_SPEC.md",
    "docs/CONSENSUS_MANIFEST.md", "docs/MEMORY_SPEC.md", "docs/coding-apps.md", "docs/HOMEPORT.md",
    "docs/diagrams/system-topology.html", "docs/diagrams/system-topology.architecture.json",
    "site/index.html", "site/public/game/index.html", "site/scripts/build-docs.mjs",
    "site/scripts/og-image.mjs", "site/src/steps.js", "site/src/styles.css", "site/package.json",
    "run.py", "memory.py", "serve.py", "code_agent.py", "agent_with_workspace.py", "test_local.py",
    "run.ps1", "setup.bat", "setup.sh", "scripts/docker-test-drive.sh",
)
OLD_NAME = re.compile(
    r"local (google )?antigravity\b(?! sdk)|antigravity local\b(?![- ]models)|google antigravity - "
    r"|antigravity embedded|bootstrap for antigravity|antigravity agent</|\"ANTIGRAVITY AGENT\"",
    re.IGNORECASE,
)


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class Name(unittest.TestCase):
    def test_no_file_people_read_still_uses_the_old_project_name(self):
        hits = [f"{rel}: {m.group(0)}" for rel in NAMED for m in OLD_NAME.finditer(read(rel))]
        self.assertEqual(hits, [])

    def test_the_pages_are_titled_homeport(self):
        self.assertIn("<title>Homeport:", read("site/index.html"))
        self.assertIn("<title>Homeport", read("site/public/game/index.html"))
        self.assertIn('"Homeport"', read("site/scripts/og-image.mjs"))
        self.assertIn("Google Antigravity SDK", read("site/index.html"))


class Logo(unittest.TestCase):
    def test_both_files_are_byte_for_byte_the_approved_ones(self):
        for name, want in LOGO_SHA.items():
            self.assertEqual(hashlib.sha256((BRAND / name).read_bytes()).hexdigest(), want, name)

    def test_the_two_mark_copies_are_identical(self):
        self.assertEqual((WEB / "brand" / "homeport-mark.svg").read_bytes(),
                         (BRAND / "homeport-mark.svg").read_bytes())

    def test_logo_files_link_to_nothing(self):
        for path in (BRAND / "homeport-logo.svg", BRAND / "homeport-mark.svg"):
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"href|url\(", path.name)

    def test_git_never_rewrites_their_line_endings(self):
        attrs = read(".gitattributes")
        self.assertIn("site/public/brand/*.svg -text", attrs)
        self.assertIn("agl/ui/homeport_web/brand/*.svg -text", attrs)

    def test_header_favicon_seal_and_page_header_show_the_mark(self):
        home, game = read("site/index.html"), read("site/public/game/index.html")
        self.assertIn('<link rel="icon" href="brand/homeport-mark.svg"', home)
        self.assertRegex(home, r'class="mark" href="#top"><img[^>]*src="brand/homeport-mark\.svg"')
        self.assertRegex(game, r'<img class="tb-seal" src="\.\./brand/homeport-mark\.svg"')
        self.assertRegex(game, r'<link rel="icon" href="\.\./brand/homeport-mark\.svg"')
        # The guides take their header, mark included, from the home page (site-chrome.test.mjs checks the result).
        docs = read("site/scripts/build-docs.mjs")
        self.assertIn('siteChrome({ base: "../", active: "docs/" })', docs)
        self.assertIn('<link rel="icon" href="../brand/homeport-mark.svg"', docs)
        self.assertRegex(read("agl/ui/homeport_web/index.html"), r'<h1><img[^>]*src="brand/homeport-mark\.svg"')

    def test_every_local_asset_the_pages_name_exists(self):
        for page, base in ((SITE / "index.html", SITE / "public"),
                           (SITE / "public" / "game" / "index.html", SITE / "public" / "game"),
                           (WEB / "index.html", WEB)):
            for ref in re.findall(r'(?:src|href|poster)="((?:\.\./)?(?:brand|media|styles|shell)/[^"]+)"',
                                  page.read_text(encoding="utf-8")):
                self.assertTrue((base / ref).resolve().is_file(), f"{page.name}: {ref}")

    def test_the_command_center_loads_nothing_from_outside(self):
        for path in WEB.rglob("*"):
            if path.suffix in (".html", ".css", ".js"):
                # The xhtml string is the other XML namespace id: three.js ships it, a browser
                # never fetches it. Anything else external still fails the regex below.
                text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
                text = text.replace("http://www.w3.org/1999/xhtml", "")
                self.assertNotRegex(text, r"https?://|(?:src|href)=\"//|url\(\s*['\"]?//", path.name)


class PagesAgreeWithRunPy(unittest.TestCase):
    def test_the_model_step_uses_the_words_the_picker_prints(self):
        from agl.ui import model_menu
        home = read("site/index.html")
        step = home[home.index('id="step-6"'):home.index('id="step-7"')]
        for word in model_menu._SPEED_FIT.values():
            self.assertIn(word, step)

    def test_every_run_py_flag_the_pages_name_is_a_real_one(self):
        known = set(re.findall(r"--[a-z][a-z-]+", read("tests/golden/run_help.txt")))
        for rel in ("README.md", "ZERO_TO_CODING.md", "docs/HOMEPORT.md", "docs/coding-apps.md",
                    "site/index.html", "site/public/game/index.html"):
            for tail in re.findall(r"run\.py((?: +[^\s`<|#)]+)+)", read(rel)):
                if tail.split()[0] == "handoff":  # its own parser, in handoff.py
                    known = known | set(re.findall(r'"(--[a-z][a-z-]+)"', read("handoff.py")))
                for flag in re.findall(r"(?<!\S)--[a-z][a-z-]+", tail.split("  ")[0]):
                    self.assertIn(flag, known, f"{rel}: run.py{tail}")

    def test_pages_publishes_the_homeport_guide_and_links_it(self):
        self.assertIn('src: "docs/HOMEPORT.md", out: "homeport.html"', read("site/scripts/build-docs.mjs"))
        self.assertIn("docs/homeport.html", read("site/vite.config.js"))
        self.assertIn('href="docs/homeport.html"', read("site/index.html"))

    def test_the_game_says_what_starts_after_step_2(self):
        game = read("site/public/game/index.html")
        for word in ("Homeport", "--no-monitor", "../docs/homeport.html"):
            self.assertIn(word, game)


if __name__ == "__main__":
    unittest.main()
