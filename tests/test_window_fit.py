"""C1b PR A: the window this GPU can hold, the /api/show read, and stage 4's target (docs/mockups/real-window.md)."""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import agent_setup as ags  # noqa: E402

from agl.core import window_fit as fit  # noqa: E402
from agl.platform import ollama  # noqa: E402

GIB = 2 ** 30
QWEN = {"general.architecture": "qwen2", "qwen2.block_count": 48, "qwen2.attention.head_count": 40,
        "qwen2.attention.head_count_kv": 8, "qwen2.embedding_length": 5120, "qwen2.context_length": 131072}


class KvBytesTests(unittest.TestCase):
    def test_qwen_shape_from_the_mockup(self):
        self.assertEqual(fit.kv_bytes_per_token(QWEN), 196608)  # 48 x 8 x (128 + 128) x 2

    def test_gemma_two_check_from_llama_cpp(self):
        info = {"general.architecture": "gemma2", "gemma2.block_count": 42, "gemma2.attention.head_count_kv": 8,
                "gemma2.attention.key_length": 256, "gemma2.attention.value_length": 256}
        self.assertEqual(fit.kv_bytes_per_token(info) * 3072, 1008 * 2 ** 20)  # 1008 MiB at 3072 tokens

    def test_per_layer_heads_are_summed(self):
        info = dict(QWEN, **{"qwen2.block_count": 2, "qwen2.attention.head_count_kv": [8, 4]})
        self.assertEqual(fit.kv_bytes_per_token(info), 12 * 256 * 2)

    def test_cache_type(self):
        self.assertEqual(fit.kv_bytes_per_token(QWEN, "q8_0"), 196608 * 1.0625 / 2)
        self.assertEqual(fit.kv_bytes_per_token(QWEN, "Q4_0 "), 196608 * 0.5625 / 2)
        self.assertIsNone(fit.kv_bytes_per_token(QWEN, "f8"))

    def test_missing_shape(self):
        for info in (None, {}, {"general.architecture": "qwen2"},
                     dict(QWEN, **{"qwen2.block_count": True}), dict(QWEN, **{"qwen2.attention.head_count_kv": [8, "x"]})):
            self.assertIsNone(fit.kv_bytes_per_token(info), repr(info))


class TargetTests(unittest.TestCase):
    def target(self, card_gib, weights_gib=9.0, loaded=0):
        room = fit.room_gib(card_gib, weights_gib * GIB, loaded)
        return fit.target_window(room, fit.kv_bytes_per_token(QWEN), 131072)

    def test_the_mockup_table(self):
        self.assertEqual(self.target(8), 0)
        self.assertEqual(self.target(12), 8192)  # 12 - 9.0 - 0.63 = 2.37 >= 1.5
        self.assertEqual(self.target(16), 32768)  # 16 - 9.0 - 0.63 = 6.37 >= 6.0
        self.assertEqual(self.target(24), 64000)  # 65536 fits, then the 64000 cap

    def test_decimal_gb_fork(self):
        self.assertEqual(self.target(12, weights_gib=9e9 / GIB), 8192)  # the inferred fork in section 4

    def test_loaded_model_is_not_counted_twice(self):
        self.assertEqual(self.target(7.0, loaded=9 * GIB), self.target(16))  # 7 free + 9 already in use = 16

    def test_trained_max_caps_the_rung(self):
        room = fit.room_gib(24, 9 * GIB)
        self.assertEqual(fit.target_window(room, fit.kv_bytes_per_token(QWEN), 32768), 32768)
        self.assertEqual(fit.target_window(room, fit.kv_bytes_per_token(QWEN), 4096), 0)

    def test_missing_readings(self):
        self.assertIsNone(fit.room_gib(None, GIB))
        self.assertIsNone(fit.room_gib(16, None))
        self.assertIsNone(fit.room_gib(True, GIB))
        self.assertIsNone(fit.target_window(None, 100))
        self.assertIsNone(fit.target_window(5.0, None))

    def test_copy_name(self):
        for tokens, name in ((8192, "m-ctx8k"), (16384, "m-ctx16k"), (32768, "m-ctx32k"), (64000, "m-ctx64k")):
            self.assertEqual(fit.copy_name("m", tokens), name)


class ShowTests(unittest.TestCase):
    def test_returns_the_dict(self):
        with mock.patch.object(ollama.http, "get_json", return_value={"parameters": "num_ctx 8192"}) as get:
            self.assertEqual(ollama.show("demo:1b", "http://x/"), {"parameters": "num_ctx 8192"})
        self.assertEqual(get.call_args.args[0], "http://x/api/show")

    def test_none_on_error_or_junk(self):
        with mock.patch.object(ollama.http, "get_json", side_effect=OSError("refused")):
            self.assertIsNone(ollama.show("demo:1b"))
        with mock.patch.object(ollama.http, "get_json", return_value=["not", "a", "dict"]):
            self.assertIsNone(ollama.show("demo:1b"))


class WindowTargetTests(unittest.TestCase):
    def run_target(self, free, known=True, size=9 * GIB, rows=()):
        with mock.patch.object(ags.ollama, "show", return_value={"model_info": QWEN}), \
                mock.patch.object(ags.ollama, "installed_info", return_value={"qwen2.5:14b": {"size_gb": size / 1e9}}), \
                mock.patch.object(ags.ollama_live, "loaded_models", return_value=list(rows)), \
                mock.patch.object(ags.hardware, "get_free_vram_gb", return_value=(free, known)):
            return ags.window_target("qwen2.5:14b", "", {})

    def test_sixteen_gib_card(self):
        self.assertEqual(self.run_target(16.0), (32768, 131072))

    def test_unknown_gpu_gives_no_target(self):
        self.assertEqual(self.run_target(0.0, known=False), (None, 131072))

    def test_loaded_model_adds_its_share_back(self):
        rows = [{"name": "qwen2.5:14b", "size_vram": int(9 * GIB)}, {"name": "other:1b", "size_vram": int(4 * GIB)}]
        self.assertEqual(self.run_target(7.0, rows=rows), (32768, 131072))


class MeasuredCardTests(unittest.TestCase):
    """Pin Veeresh's measured 16 GB card (#382) and an 8 GB card."""

    IDLE_16G_FREE = 14134 / 1024  # 13.8027 GiB
    GPT_OSS_FILE = 13_793_441_566
    GPT_OSS_VRAM = 12_746_301_111
    GPT_OSS_PER_TOKEN = 49_152
    QWEN_FILE = 8_988_124_069
    QWEN_VRAM = 11_898_600_815
    QWEN_PER_TOKEN = 196_608

    def test_gpt_oss_loaded_gets_at_least_16k(self):
        room = fit.room_gib(1334 / 1024, self.GPT_OSS_VRAM, self.GPT_OSS_VRAM)
        self.assertEqual(fit.target_window(room, self.GPT_OSS_PER_TOKEN, 131072), 16384)
        # When free memory is tighter, it only offers what fits.
        tight = fit.room_gib(0.5, self.GPT_OSS_VRAM, self.GPT_OSS_VRAM)
        self.assertEqual(fit.target_window(tight, self.GPT_OSS_PER_TOKEN, 131072), 8192)
        # When weights exclude current 16K KV (homeport_facts path), 32K fits in 1.303 + 0.750 = 2.053 GiB.
        weights_only = self.GPT_OSS_VRAM - 16384 * self.GPT_OSS_PER_TOKEN
        facts_room = fit.room_gib(1334 / 1024, weights_only, self.GPT_OSS_VRAM)
        self.assertEqual(fit.largest_window(facts_room, self.GPT_OSS_PER_TOKEN, 131072), 32768)

    def test_qwen25_14b_gets_16k_and_not_32k(self):
        unloaded = fit.room_gib(self.IDLE_16G_FREE, self.QWEN_FILE, 0)
        self.assertEqual(fit.target_window(unloaded, self.QWEN_PER_TOKEN, 32768), 16384)
        weights_only = self.QWEN_VRAM - 16384 * self.QWEN_PER_TOKEN
        loaded = fit.room_gib(2532 / 1024, weights_only, self.QWEN_VRAM)
        self.assertEqual(fit.largest_window(loaded, self.QWEN_PER_TOKEN, 32768), 16384)

    def test_8gb_card_fits_nothing(self):
        self.assertEqual(fit.target_window(fit.room_gib(7.5, self.GPT_OSS_FILE, 0), self.GPT_OSS_PER_TOKEN, 131072), 0)
        self.assertEqual(fit.target_window(fit.room_gib(7.5, self.QWEN_FILE, 0), self.QWEN_PER_TOKEN, 32768), 0)


def _tensors(*rows):
    return {"tensors": [{"name": n, "type": t, "shape": s} for n, t, s in rows]}


class OffCardWeightTests(unittest.TestCase):
    """#382: before loading, the input embedding stays in system memory, so it takes no card room."""

    FREE = 13.803
    GPT_OSS = _tensors(("token_embd.weight", "BF16", [2880, 201088]), ("output.weight", "BF16", [2880, 201088]))
    QWEN = _tensors(("token_embd.weight", "Q4_K", [5120, 152064]), ("output.weight", "Q6_K", [5120, 152064]))

    def target(self, free, file_bytes, shown, per_token, trained):
        room = fit.room_gib(free, file_bytes - fit.off_card_bytes(shown))
        return fit.target_window(room, per_token, trained)

    def test_gpt_oss_unloaded_gets_16k_on_the_measured_card(self):
        self.assertEqual(self.target(self.FREE, 13_793_441_566, self.GPT_OSS, 49_152, 131072), 16384)

    def test_qwen_stays_at_16k(self):
        self.assertEqual(self.target(self.FREE, 8_988_124_069, self.QWEN, 196_608, 32768), 16384)

    def test_an_8gb_card_gets_nothing_that_does_not_fit(self):
        self.assertEqual(self.target(7.5, 13_793_441_566, self.GPT_OSS, 49_152, 131072), 0)
        self.assertEqual(self.target(7.5, 8_988_124_069, self.QWEN, 196_608, 32768), 0)

    def test_a_tied_embedding_or_an_unknown_type_takes_nothing_off(self):
        tied = _tensors(("token_embd.weight", "Q4_K", [5120, 152064]))
        odd = _tensors(("token_embd.weight", "NEW", [10, 10]), ("output.weight", "F16", [10, 10]))
        for shown in (tied, odd, {}, None):
            self.assertEqual(fit.off_card_bytes(shown), 0)


if __name__ == "__main__":
    unittest.main()
