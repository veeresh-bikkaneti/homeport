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

    def test_pick_model_passes_live_ps_info_to_menu(self):
        seen = {}
        ports = types.SimpleNamespace(
            _load_env=lambda: None,
            get_hardware_profile=lambda: {"ram_gb": 128.0, "vram_gb": 16.0, "gpu_name": "GPU"},
            get_free_resources=lambda: {"free_vram_gb": 5.0, "gpu_known": True, "free_ram_gb": 90.0,
                                        "free_disk_gb": 100.0, "disk_total_gb": 500.0},
            get_installed_ollama_models=lambda url: ["qwen2.5:14b"],
            get_installed_details=lambda url: {"qwen2.5:14b": {"caps": ["tools"], "size_gb": 9.0, "modified_at": ""}},
            get_installed_info=lambda url: {"qwen2.5:14b": {"size_gb": 9.0, "digest": "abc"}},
            get_ledger_entries=lambda: [],
            environ_get=lambda key: "qwen2.5:14b" if key == "LOCAL_LLM_MODEL" else None,
            ollama_models=types.SimpleNamespace(lookup=lambda d, n: d.get(n)),
            ledger=types.SimpleNamespace(status=lambda n, e: "pass"),
            capabilities=types.SimpleNamespace(
                ollama_badges=lambda c: ("tools",),
                confirm_tools=lambda b: b,
                kind_from_ollama=lambda c: "chat",
                format_badges=lambda b: "tools",
            ),
            ranking=types.SimpleNamespace(
                best_for_agent=lambda pool: pool[0] if pool else None,
                agent_candidates=lambda pool: pool,
            ),
            model_wizard=types.SimpleNamespace(fit_label=lambda *a, **k: "gpu", FIT_HEADROOM=1.2, _norm=menu._norm),
            offer_upgrade=lambda *a, **k: None,
            update_env_model=lambda m: None,
            get_model_capability_score=lambda m: 80.0,
            capability_rank_key=lambda m: 80.0,
            _ledger_warning=lambda *a, **k: None,
            ollama=types.SimpleNamespace(show=lambda tag, url: {}),
            http=types.SimpleNamespace(
                get_json=lambda url, timeout=3: {
                    "models": [{"name": "qwen2.5:14b", "size": 10_290_085_231, "size_vram": 10_290_085_231}]
                } if url.endswith("/api/ps") else {}
            ),
            pick_menu=types.SimpleNamespace(
                ask_which_model=lambda *a, installed_info=None, **k: seen.update(installed_info=installed_info) or None
            ),
            stage=lambda *a, **k: None,
            sys=types.SimpleNamespace(exit=lambda code: (_ for _ in ()).throw(SystemExit(code))),
        )
        args = types.SimpleNamespace(model=None, scan_library=False)
        chosen = pick.pick_model(args, "http://127.0.0.1:11434/v1", "http://127.0.0.1:11434", "ollama", True,
                                 ports=ports, out=lambda *a, **k: None)
        self.assertEqual(chosen, "qwen2.5:14b")
        rows = menu.build_menu(["qwen2.5:14b"], 5.0, 90.0, catalog=(), installed_info=seen["installed_info"])
        row = next(r for r in rows if r.get("installed"))
        self.assertEqual(row["speed"], "Fast")
        self.assertEqual(menu.fit_word(row["speed"]), "fits GPU")

    def test_run_main_routes_ollama_through_pick_model(self):
        import run
        from unittest import mock
        called = {}
        fake_args = types.SimpleNamespace(
            plain=True, agent="shell", doctor=False, copy_user_settings=False, resume_from=None,
            continue_local=False, monitor=False, no_monitor=False, model=None, scan_library=False,
            check_install_dir=False, uninstall=False, coding_apps=False, setup_doctor=False, probe=None,
            check_upgrades=False, sync_memory=False, serve=False, host=None, port=None, answers=None,
            script=None, transcript=None,
        )
        fake_ports = types.SimpleNamespace(
            PROJECT_DIR=".",
            print_header=lambda: None,
            agent_sdk=lambda: object(),  # a healthy library: the second-start gate passes
        )
        with mock.patch.object(run, "parse_args", return_value=fake_args), \
             mock.patch.object(run, "build_ports", return_value=fake_ports), \
             mock.patch.object(run, "_dispatch_simple", return_value=False), \
             mock.patch.object(run.bootstrap, "check_safe_install_dir"), \
             mock.patch.object(run.bootstrap, "is_in_venv", return_value=True), \
             mock.patch.object(run, "_run_serve", return_value=False), \
             mock.patch.object(run.server, "setup_backend", return_value=("http://127.0.0.1:11434/v1", "http://127.0.0.1:11434", "ollama", True)), \
             mock.patch.object(run, "_monitor", return_value=False), \
             mock.patch.object(run.pick, "pick_model", side_effect=lambda *a, **k: called.update(ok=True) or "qwen2.5:14b"), \
             mock.patch.object(run.agent, "handle_agent"), \
             mock.patch.object(run.probe_app, "check_or_update_memory"), \
             mock.patch.object(run, "_run_shell"):
            run._main([])
        self.assertTrue(called.get("ok"), "run._main must call pick.pick_model so live /api/ps placement reaches the menu")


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
