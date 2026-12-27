"""On a 16 GB card (16376 MiB) the measured model, gpt-oss:20b, is the suggestion."""
import unittest

from agl.core import ranking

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


if __name__ == "__main__":
    unittest.main()
