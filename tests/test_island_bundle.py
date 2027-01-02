"""The page loads island-view.js, built from play.js: both must park the drawing while the page is hidden."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class HiddenPage(unittest.TestCase):
    def test_source_and_bundle_agree(self):
        for rel in ("assets/island/play.js", "agl/ui/homeport_web/scene/island-view.js"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            with self.subTest(rel):
                self.assertIn("document.hidden", text)
                self.assertIn("visibilitychange", text)


if __name__ == "__main__":
    unittest.main()
