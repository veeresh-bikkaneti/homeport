"""RC-10b: the deck's fit word counts the KV cache like the model menu, and the coding-app banner matches README.

Shape: qwen2.5:14b, 9.0 GB on disk, 196608 KV bytes a token (same as test_menu_kv), on a 13 GB card.
Ports are fakes. No sockets, no processes.
"""
import unittest
from types import SimpleNamespace

from agl.app import homeport_facts
from agl.core import agent_config, homeport_commands, menu, window_fit

GIB = 2 ** 30
QWEN = {"general.architecture": "qwen2", "qwen2.block_count": 48, "qwen2.attention.head_count": 40,
        "qwen2.attention.head_count_kv": 8, "qwen2.embedding_length": 5120}
PER_TOKEN = 196608


def kv(tokens):
    return tokens * PER_TOKEN / GIB


def _ports(shown, rows=None):
    calls = []

    def show(name):
        calls.append(name)
        if isinstance(shown, Exception):
            raise shown
        return shown

    rows = rows or {"a": {"name": "qwen2.5:14b", "size_gb": 9.0}}
    ollama = SimpleNamespace(installed_details=lambda: rows)
    if shown is not None:
        ollama.show = show
    return SimpleNamespace(ollama=ollama), calls


class FitOfCountsTheCache(unittest.TestCase):
    def test_same_word_as_the_model_menu_on_a_13gb_card(self):
        for tokens, word in ((8192, "gpu"), (16384, "split")):
            with self.subTest(tokens=tokens):
                self.assertEqual(homeport_commands.fit_of(9.0, 13, 32, kv_gb=kv(tokens)), word)
                self.assertEqual(menu.fit_label(9.0, 13, 32, headroom=menu.FIT_HEADROOM, kv_gb=kv(tokens)), word)

    def test_no_cache_reading_keeps_todays_word(self):
        self.assertEqual(homeport_commands.fit_of(9.0, 13, 32), "gpu")
        self.assertEqual(homeport_commands.fit_of(9.0, 13), "gpu")

    def test_unknown_ram_and_a_cache_that_tips_it_over_is_unknown_not_flattered(self):
        self.assertIsNone(homeport_commands.fit_of(9.0, 13, kv_gb=kv(16384)))


class DeckInstalled(unittest.TestCase):
    def setUp(self):
        homeport_facts._KV_SEEN.clear()

    def test_a_16k_window_tips_a_13gb_card_out_of_gpu(self):
        for window, want in ((8192, "gpu"), (16384, None)):
            with self.subTest(window=window):
                homeport_facts._KV_SEEN.clear()
                ports, _ = _ports({"model_info": QWEN, "parameters": f"num_ctx {window}"})
                self.assertEqual(homeport_facts.installed(ports, 13.0)[0]["fit"], want)

    def test_ports_without_show_or_a_failed_show_keep_todays_word(self):
        for shown in (None, OSError("refused"), {"model_info": {}}):
            with self.subTest(shown=shown):
                homeport_facts._KV_SEEN.clear()
                ports, _ = _ports(shown)
                self.assertEqual(homeport_facts.installed(ports, 13.0)[0]["fit"], "gpu")

    def test_each_model_is_shown_once_across_refreshes(self):
        ports, calls = _ports({"model_info": QWEN})
        homeport_facts.installed(ports, 13.0)
        homeport_facts.installed(ports, 13.0)
        self.assertEqual(len(calls), 1)

    def test_show_reads_are_capped(self):
        rows = {str(i): {"name": f"m{i}:1b", "size_gb": 1.0} for i in range(window_fit.MAX_KV_SHOWS + 5)}
        ports, calls = _ports({"model_info": QWEN}, rows)
        homeport_facts.installed(ports, 13.0)
        self.assertEqual(len(calls), window_fit.MAX_KV_SHOWS)


class Banner(unittest.TestCase):
    def test_hint_says_64k_without_calling_it_wanted(self):
        hint = agent_config.context_hint()
        self.assertIn("64k", hint)
        self.assertNotIn("want", hint)
        self.assertIn("/steps", hint)


if __name__ == "__main__":
    unittest.main()
