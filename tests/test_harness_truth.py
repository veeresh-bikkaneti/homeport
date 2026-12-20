"""Unit tests for #259: one fit answer, consistent badges/words, and plain --probe failure reasons.

No real processes, no subprocess, no urllib.
"""
import io
import json
import types
import unittest

from agl.app import pick, probe
from agl.core import menu, probe_rules, usage
from agl.ui import model_menu


class _FakeHttpError(Exception):
    """Mimics urllib.error.HTTPError's .read() without importing urllib."""

    def __init__(self, code, body):
        super().__init__(f"HTTP Error {code}")
        self.code = code
        self._body = body.encode("utf-8") if isinstance(body, str) else body

    def read(self, n=-1):
        return io.BytesIO(self._body).read(n)


class TestOneFitAnswer(unittest.TestCase):
    def test_placement_speed_uses_vram_split(self):
        # 100% GPU -> Fast (fits GPU)
        self.assertEqual(menu.placement_speed(10_000_000_000, 10_000_000_000), "Fast")
        self.assertEqual(menu.fit_word(menu.placement_speed(10_000_000_000, 10_000_000_000)), "fits GPU")
        # 93% GPU (F-74: qwen2.5:14b-omb-32k 15 GB 7%/93% CPU/GPU) -> Moderate (part on CPU)
        self.assertEqual(menu.placement_speed(15_000_000_000, 13_950_000_000), "Moderate")
        self.assertEqual(menu.fit_word(menu.placement_speed(15_000_000_000, 13_950_000_000)), "part on CPU")
        self.assertTrue(usage.vram_split(15_000_000_000, 13_950_000_000)["spills"])
        # Under 50% GPU -> Slow (mostly CPU)
        self.assertEqual(menu.placement_speed(15_000_000_000, 5_000_000_000), "Slow")
        self.assertEqual(menu.fit_word(menu.placement_speed(15_000_000_000, 5_000_000_000)), "mostly CPU")

    def test_live_ps_placement_overrides_estimate_in_menu(self):
        # F-74: estimate alone would say fits GPU (9.0 GB on 16 GB VRAM), but live /api/ps says 93% GPU -> part on CPU.
        info = {
            "qwen2.5:14b-omb-32k": {
                "size_gb": 9.0,
                "digest": "aaa",
                "ps_size": 15_000_000_000,
                "ps_vram": 13_950_000_000,
            },
            # F-75: kv_gb estimate would say part on CPU, but live /api/ps says 100% GPU -> fits GPU.
            "qwen2.5:14b-ctx16k": {
                "size_gb": 9.0,
                "digest": "bbb",
                "kv_gb": 6.0,
                "ps_size": 12_000_000_000,
                "ps_vram": 12_000_000_000,
            },
        }
        rows = menu.build_menu(
            ["qwen2.5:14b-omb-32k", "qwen2.5:14b-ctx16k"],
            vram_gb=16.0, ram_gb=64.0, catalog=(), installed_info=info,
        )
        by_tag = {r["tag"]: r for r in rows if r.get("installed")}
        self.assertEqual(by_tag["qwen2.5:14b-omb-32k"]["speed"], "Moderate")
        self.assertEqual(by_tag["qwen2.5:14b-ctx16k"]["speed"], "Fast")

    def test_installed_info_with_kv_reads_api_ps(self):
        ports = types.SimpleNamespace(
            ollama=types.SimpleNamespace(show=lambda tag, url: {}),
            environ_get=lambda key: None,
            http=types.SimpleNamespace(
                get_json=lambda url, timeout=3: {
                    "models": [{"name": "qwen2.5:14b-ctx16k", "size": 12_000_000_000, "size_vram": 12_000_000_000}]
                } if url.endswith("/api/ps") else {}
            ),
        )
        out = pick.installed_info_with_kv(
            {"qwen2.5:14b-ctx16k": {"size_gb": 9.0, "digest": "x"}},
            "http://127.0.0.1:11434",
            ports=ports,
        )
        row = out["qwen2.5:14b-ctx16k"]
        self.assertEqual(row["ps_size"], 12_000_000_000)
        self.assertEqual(row["ps_vram"], 12_000_000_000)


class TestCapabilityWordsNeverBlank(unittest.TestCase):
    def test_cap_text_returns_word_for_every_row(self):
        self.assertEqual(model_menu._cap_text({"installed": True, "badges": ("tools",)}), "edits files")
        self.assertEqual(model_menu._cap_text({"installed": True, "badges": ()}), "chat only")
        self.assertEqual(model_menu._cap_text({"installed": False, "badges": ("tools?",)}), "unknown")
        self.assertEqual(model_menu._cap_text({"installed": False, "badges": ()}), "unknown")


class TestProbeNoToolsReason(unittest.TestCase):
    def test_error_reason_parses_ollama_no_tools_body(self):
        body = json.dumps({"error": "registry.ollama.ai/library/gemma2:27b does not support tools"})
        self.assertEqual(
            probe_rules.error_reason("HTTPError", body, "gemma2:27b"),
            "gemma2:27b does not support tool calls, so the probe can't run",
        )
        self.assertEqual(probe_rules.error_reason("HTTPError", '{"error":"boom"}', "gemma2:27b"), "")

    def test_run_probe_reports_no_tools_in_plain_words(self):
        body = json.dumps({"error": "registry.ollama.ai/library/gemma2:27b does not support tools"})

        def failing_chat(url, payload, seconds):
            raise _FakeHttpError(400, body)

        files = types.SimpleNamespace(
            make_folder=lambda: "/fake",
            remove_folder=lambda d: None,
            write_seed=lambda d, m: None,
            read_output=lambda d: None,
            run_tool=lambda d, n, a: ("", False),
        )
        result = probe.run_probe(
            "http://127.0.0.1:11434", "gemma2:27b",
            chat=failing_chat, files=files, clock=lambda: 0.0,
        )
        self.assertEqual(result["verdict"], "fail")
        self.assertEqual(result["reason"], "gemma2:27b does not support tool calls, so the probe can't run")


if __name__ == "__main__":
    unittest.main()
