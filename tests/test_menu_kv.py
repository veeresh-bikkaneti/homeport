"""RC-10: the menu's fit words count the KV cache of the window the model runs with (docs/TECH_DEBT.md).

Shape used throughout: qwen2.5:14b, 9.0 GB on disk, KV 196608 bytes a token (the mockup shape in test_window_fit),
so 8K = 1.5 GiB, 16K = 3 GiB, 32K = 6 GiB on top of the 10.8 GB (9.0 x 1.2) the weights need.
"""
import unittest
from types import SimpleNamespace

from agl.app import pick
from agl.core import menu, window_fit
from agl.ui import model_menu

GIB = 2 ** 30
QWEN = {"general.architecture": "qwen2", "qwen2.block_count": 48, "qwen2.attention.head_count": 40,
        "qwen2.attention.head_count_kv": 8, "qwen2.embedding_length": 5120, "qwen2.context_length": 131072}
PER_TOKEN = 196608


def kv(tokens):
    return tokens * PER_TOKEN / GIB


def speed(vram, ram=32, window=None, size=9.0):
    info = {"qwen2.5:14b": {"size_gb": size, "digest": "a"}}
    if window:
        info["qwen2.5:14b"]["kv_gb"] = kv(window)
    return menu.build_menu(["qwen2.5:14b"], vram, ram, installed_info=info)[0]["speed"]


class SpeedLabelKv(unittest.TestCase):
    def test_spec_scenario_8gb_card_14b_at_16k_is_not_fully_on_gpu(self):
        # Already true on main (10.8 GB of weights alone is over 8 GB); kept as a regression guard, not the proof of RC-10.
        self.assertNotEqual(speed(8, 32, 16384), "Fast")
        self.assertNotEqual(speed(8, 32), "Fast")

    def test_window_decides_the_word_on_a_13gb_card(self):
        self.assertEqual(speed(13), "Fast")               # weights alone: 10.8 <= 13 (today's answer)
        self.assertEqual(speed(13, window=8192), "Fast")  # 10.8 + 1.5 = 12.3 <= 13
        self.assertEqual(speed(13, window=16384), "Moderate")  # 10.8 + 3 = 13.8 > 13: this is the RC-10 flip
        self.assertEqual(speed(13, window=32768), "Moderate")  # 10.8 + 6 = 16.8 > 13, but 13 >= half of it

    def test_same_model_on_24gb_still_fits_at_16k_and_32k(self):
        self.assertEqual(speed(24, window=16384), "Fast")
        self.assertEqual(speed(24, window=32768), "Fast")  # 16.8 <= 24

    def test_no_kv_shape_behaves_as_before(self):
        for vram in (8, 13, 16, 24):
            self.assertEqual(speed(vram), menu.speed_label(9.0, vram, 32), vram)

    def test_junk_kv_is_ignored_not_trusted(self):
        for junk in (None, "3", -1.0, float("nan"), float("inf"), True):
            info = {"qwen2.5:14b": {"size_gb": 9.0, "digest": "a", "kv_gb": junk}}
            self.assertEqual(menu.build_menu(["qwen2.5:14b"], 13, 32, installed_info=info)[0]["speed"], "Fast", junk)

    def test_moderate_slow_line_counts_the_cache_too(self):
        self.assertEqual(menu.speed_label(9.0, 6.5, 32), "Moderate")             # 6.5 >= 10.8 / 2
        self.assertEqual(menu.speed_label(9.0, 6.5, 32, kv_gb=kv(16384)), "Slow")  # 6.5 < 13.8 / 2

    def test_fit_label_counts_the_cache(self):
        self.assertEqual(menu.fit_label(9.0, 13, 0, headroom=menu.FIT_HEADROOM), "gpu")
        self.assertEqual(menu.fit_label(9.0, 13, 0, headroom=menu.FIT_HEADROOM, kv_gb=3.0), "too big")
        self.assertEqual(menu.fit_label(9.0, 13, 32, headroom=menu.FIT_HEADROOM, kv_gb=3.0), "split")

    def test_the_menu_row_says_part_on_cpu(self):
        info = {"qwen2.5:14b": {"size_gb": 9.0, "digest": "a", "kv_gb": kv(16384)}}
        rows = menu.build_menu(["qwen2.5:14b"], 13, 32, installed_info=info, badges={"qwen2.5:14b": ("tools",)})
        line = next(l for l in model_menu.render(rows, "qwen2.5:14b") if "qwen2.5:14b" in l)
        self.assertIn("part on CPU", line)
        self.assertNotIn("fits GPU", line)

    def test_download_rows_have_no_shape_and_keep_their_word(self):
        # Catalog, recommended, upgrade and library rows have no /api/show, so nothing about them may change.
        rows = [r for r in menu.build_menu([], 16, 100) if r.get("size_gb")]
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(r["fit"], menu.fit_label(r["size_gb"], 16, 100, headroom=menu.FIT_HEADROOM))


class MenuKvGib(unittest.TestCase):
    def test_sized_against_the_models_window(self):
        self.assertAlmostEqual(window_fit.menu_kv_gib(QWEN, 16384, "model"), 3.0)
        self.assertAlmostEqual(window_fit.menu_kv_gib(QWEN, 32768, "env"), 6.0)

    def test_default_source_is_sized_at_the_smallest_rung(self):
        self.assertAlmostEqual(window_fit.menu_kv_gib(QWEN, 4096, "default"), 1.5)  # 8K, never Ollama's 4K default

    def test_cache_type_counts(self):
        self.assertAlmostEqual(window_fit.menu_kv_gib(QWEN, 16384, "model", "q8_0"), 3.0 * 1.0625 / 2)

    def test_unknown_shape_is_none(self):
        self.assertIsNone(window_fit.menu_kv_gib({}, 16384, "model"))
        self.assertIsNone(window_fit.menu_kv_gib(None, 16384, "model"))


def fake_ports(shown, env=None):
    calls = []

    def show(tag, base):
        calls.append(tag)
        if isinstance(shown, Exception):
            raise shown
        return shown.get(tag)

    return SimpleNamespace(ollama=SimpleNamespace(show=show), environ_get=(env or {}).get), calls


class InstalledInfoWithKv(unittest.TestCase):
    def test_adds_kv_from_the_models_own_window(self):
        shown = {"qwen2.5:14b": {"model_info": QWEN, "parameters": "num_ctx 16384"}}
        ports, _ = fake_ports(shown)
        out = pick.installed_info_with_kv({"qwen2.5:14b": {"size_gb": 9.0, "digest": "a"}}, "http://x", ports=ports)
        self.assertAlmostEqual(out["qwen2.5:14b"]["kv_gb"], 3.0)
        self.assertEqual(out["qwen2.5:14b"]["size_gb"], 9.0)

    def test_env_window_when_the_model_has_none(self):
        ports, _ = fake_ports({"qwen2.5:14b": {"model_info": QWEN}}, {"OLLAMA_CONTEXT_LENGTH": "32768"})
        out = pick.installed_info_with_kv({"qwen2.5:14b": {"size_gb": 9.0}}, "http://x", ports=ports)
        self.assertAlmostEqual(out["qwen2.5:14b"]["kv_gb"], 6.0)

    def test_no_window_set_sizes_at_8k(self):
        ports, _ = fake_ports({"qwen2.5:14b": {"model_info": QWEN}})
        out = pick.installed_info_with_kv({"qwen2.5:14b": {"size_gb": 9.0}}, "http://x", ports=ports)
        self.assertAlmostEqual(out["qwen2.5:14b"]["kv_gb"], 1.5)

    def test_cache_type_from_env(self):
        ports, _ = fake_ports({"qwen2.5:14b": {"model_info": QWEN, "parameters": "num_ctx 16384"}},
                              {"OLLAMA_KV_CACHE_TYPE": "q8_0"})
        out = pick.installed_info_with_kv({"qwen2.5:14b": {"size_gb": 9.0}}, "http://x", ports=ports)
        self.assertAlmostEqual(out["qwen2.5:14b"]["kv_gb"], 3.0 * 1.0625 / 2)

    def test_unknown_shape_or_failed_show_leaves_the_row_alone(self):
        for shown in ({}, {"qwen2.5:14b": {"model_info": {}}}, OSError("refused")):
            ports, _ = fake_ports(shown)
            out = pick.installed_info_with_kv({"qwen2.5:14b": {"size_gb": 9.0, "digest": "a"}}, "http://x", ports=ports)
            self.assertNotIn("kv_gb", out["qwen2.5:14b"])

    def test_one_show_call_per_file_and_the_input_is_not_changed(self):
        row = {"size_gb": 2.4, "digest": "c"}
        info = {"hf.co/x/nano:q4_k_m": row, "nano:q4_k_m": row}  # installed_info lists one file under two names
        ports, calls = fake_ports({"hf.co/x/nano:q4_k_m": {"model_info": QWEN}})
        out = pick.installed_info_with_kv(info, "http://x", ports=ports)
        self.assertEqual(len(calls), 1)
        self.assertIsNotNone(out["nano:q4_k_m"].get("kv_gb"))
        self.assertEqual(out["nano:q4_k_m"].get("kv_gb"), out["hf.co/x/nano:q4_k_m"].get("kv_gb"))
        self.assertNotIn("kv_gb", row)

    def test_show_calls_are_capped(self):
        info = {f"m{i}:1b": {"size_gb": 1.0, "digest": str(i)} for i in range(pick.MAX_KV_SHOWS + 10)}
        ports, calls = fake_ports({})
        pick.installed_info_with_kv(info, "http://x", ports=ports)
        self.assertEqual(len(calls), pick.MAX_KV_SHOWS)

    def test_empty_info_makes_no_calls(self):
        ports, calls = fake_ports({})
        self.assertEqual(pick.installed_info_with_kv({}, "http://x", ports=ports), {})
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
