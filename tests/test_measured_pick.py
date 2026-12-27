"""On a 16 GB card (16376 MiB) the measured model, gpt-oss:20b, is the suggestion."""
import unittest
from types import SimpleNamespace

from agl.app import pick
from agl.core import menu, ranking

CARD_GB = 16376 / 1024


def pool(vram_gb, ledger=None):
    big = {"tag": "gpt-oss:20b", "fit": "split", "badges": ["tools"], "size_gb": 13.8, "ledger": ledger,
           "installed": True, "measured": ranking.is_measured_pick("gpt-oss:20b", vram_gb, ledger)}
    small = {"tag": "qwen2.5:14b", "fit": "gpu", "badges": ["tools"], "size_gb": 9.0, "installed": True}
    return [small, big]


class MeasuredPickTests(unittest.TestCase):
    def test_installed_on_16gb_wins_and_smaller_cards_keep_the_old_choice(self):
        self.assertEqual(ranking.best_for_agent(pool(CARD_GB))["tag"], "gpt-oss:20b")
        self.assertEqual(ranking.best_for_agent(pool(12.0))["tag"], "qwen2.5:14b")

    def test_a_failed_model_is_not_pushed(self):
        self.assertEqual(ranking.best_for_agent(pool(CARD_GB, "fail"))["tag"], "qwen2.5:14b")

    def test_nothing_installed(self):
        self.assertEqual(ranking.hardware_tier_model(CARD_GB, 128.0), "gpt-oss:20b")
        self.assertEqual(ranking.hardware_tier_model(12.0, 64.0), "qwen2.5-coder:14b")


class TierNoteTests(unittest.TestCase):
    """A tier pick that was not shown to work says so, in the menu row and on the console."""

    def test_menu_row_says_what_was_measured(self):
        for vram, ram, words in ((12.0, 64.0, "no tool call in 30 of 30"), (8.0, 16.0, "not measured here")):
            tag = ranking.hardware_tier_model(vram, ram)
            row = menu.build_menu([], vram, ram, recommended=tag, media=lambda: [])[0]
            self.assertEqual(row["tag"], tag)
            self.assertIn(words, row["note"])

    def test_the_measured_pick_carries_no_warning(self):
        self.assertEqual(ranking.tier_note("gpt-oss:20b"), "")

    def test_console_pick_repeats_the_warning(self):
        ports = SimpleNamespace(hardware_tier_model=ranking.hardware_tier_model)
        for vram, ram in ((12.0, 64.0), (8.0, 16.0)):
            said = []
            tag = pick._tier_pick([], vram, ram, ports=ports, out=said.append)
            self.assertIn(ranking.tier_note(tag), "\n".join(said))
            self.assertNotIn("flagship", "\n".join(said))


if __name__ == "__main__":
    unittest.main()
