"""Docs sentences that two reviewers caught saying more, or less, than the code does (#330, #331)."""
import unittest
from pathlib import Path

from agl.core import home_chat

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class DocsClaimTests(unittest.TestCase):
    def test_home_chat_says_how_much_the_page_keeps(self):
        self.assertIn(f"newest {home_chat.STORED_HISTORY} messages", read("docs/HOMEPORT.md"))

    def test_the_menu_extras_include_the_r_key(self):
        for name in ("README.md", "docs/FLOWS.md"):
            with self.subTest(name=name):
                self.assertIn("r (remove old models)", read(name))

    def test_the_readme_names_every_time_the_lookup_is_skipped(self):
        for words in ("--offline", "--model", "no models installed"):
            self.assertIn(words, read("README.md"))


if __name__ == "__main__":
    unittest.main()
