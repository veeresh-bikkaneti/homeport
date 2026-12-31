"""Unit tests for Build Prompt C: CPU switch, hidden embedding models, Origin on GET, and offline installers."""
import json
import os
import unittest
from unittest.mock import patch

from agl.app import agent_install, pick
from agl.core import flags, menu
from agl.core.agent_config import AgentSetupError
from agl.platform import agent_proc, homeport_server
from agl.ui import cli_help, model_menu


def _loopback(host):
    return (host or "").split(":")[0] in ("127.0.0.1", "localhost")


class TestCpuSwitch(unittest.TestCase):
    def test_cpu_only_flag_and_apply_cpu_option(self):
        self.assertFalse(flags.cpu_only({}))
        self.assertFalse(flags.cpu_only({"HOMEPORT_CPU_ONLY": "0"}))
        for val in ("1", "true", "yes", "on", "TRUE"):
            self.assertTrue(flags.cpu_only({"HOMEPORT_CPU_ONLY": val}))

        body = {"model": "tiny", "prompt": "hi", "options": {"temperature": 0.2}}
        self.assertIs(flags.apply_cpu_option(body, {}), body)
        updated = flags.apply_cpu_option(body, {"HOMEPORT_CPU_ONLY": "1"})
        self.assertEqual(updated["options"], {"temperature": 0.2, "num_gpu": 0})
        self.assertNotIn("num_gpu", body["options"])

    def test_apply_cpu_option_without_existing_options(self):
        body = {"model": "tiny", "messages": []}
        updated = flags.apply_cpu_option(body, {"HOMEPORT_CPU_ONLY": "1"})
        self.assertEqual(updated["options"], {"num_gpu": 0})

    def test_fit_word_cpu_only(self):
        self.assertEqual(menu.fit_word("Fast", cpu_only=False), "fits GPU")
        self.assertEqual(menu.fit_word("Fast", cpu_only=True), "CPU only")
        self.assertEqual(menu.fit_word("Slow", cpu_only=True), "CPU only")
        self.assertEqual(menu.fit_word(None, cpu_only=True), "")

    def test_free_for_fit_uses_zero_vram_when_cpu_only(self):
        hw = {"ram_gb": 32.0, "vram_gb": 16.0}
        res = {"free_vram_gb": 14.0, "gpu_known": True, "free_ram_gb": 24.0}
        with patch.dict(os.environ, {"HOMEPORT_CPU_ONLY": "1"}):
            self.assertEqual(pick._free_for_fit(hw, res), (0.0, 24.0))
        with patch.dict(os.environ, {"HOMEPORT_CPU_ONLY": "0"}):
            self.assertEqual(pick._free_for_fit(hw, res), (14.0, 24.0))

    def test_model_menu_render_shows_cpu_only(self):
        rows = menu.build_menu(
            ["qwen2.5:14b"],
            0.0,
            64.0,
            catalog=(),
            badges={"qwen2.5:14b": ("tools",)},
            installed_info={"qwen2.5:14b": {"size_gb": 9.0, "digest": "abc"}},
        )
        with patch.dict(os.environ, {"HOMEPORT_CPU_ONLY": "1"}):
            text = "\n".join(model_menu.render(rows, "qwen2.5:14b", hardware=(16.0, 64.0)))
        self.assertIn("CPU only (--cpu)", text)
        self.assertIn("CPU only", text)

    def test_cli_cpu_flag_sets_env(self):
        import argparse
        parser = argparse.ArgumentParser()
        for names, kwargs in cli_help.FLAGS:
            parser.add_argument(*names, **kwargs)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HOMEPORT_CPU_ONLY", None)
            args = parser.parse_args(["--cpu"])
            self.assertTrue(args.cpu)
            self.assertEqual(os.environ.get("HOMEPORT_CPU_ONLY"), "1")


class TestHideEmbeddingModels(unittest.TestCase):
    def test_installed_embedding_model_is_hidden_from_on_this_pc(self):
        rows = menu.build_menu(
            ["qwen2.5:14b", "nomic-embed-text:latest", "mxbai-embed-large:latest"],
            16.0,
            64.0,
            catalog=(),
            badges={
                "qwen2.5:14b": ("tools",),
                "nomic-embed-text:latest": ("embedding",),
                "mxbai-embed-large:latest": ("embedding",),
            },
            installed_info={
                "qwen2.5:14b": {"size_gb": 9.0, "digest": "d1"},
                "nomic-embed-text:latest": {"size_gb": 0.3, "digest": "d2"},
                "mxbai-embed-large:latest": {"size_gb": 0.7, "digest": "d3"},
            },
        )
        picks = [r["tag"] for r in menu._visible(rows) if menu._is_pick(r)]
        self.assertEqual(picks, ["qwen2.5:14b"])
        rendered = "\n".join(model_menu.render(rows, "qwen2.5:14b"))
        on_pc_block = rendered.split("Can't chat (hidden):")[0]
        self.assertIn("qwen2.5:14b", on_pc_block)
        self.assertNotIn("nomic-embed-text:latest", on_pc_block)
        self.assertNotIn("mxbai-embed-large:latest", on_pc_block)
        self.assertIn("Can't chat (hidden): mxbai-embed-large:latest, nomic-embed-text:latest", rendered)
        self.assertIn("More downloads (0)", rendered)

    def test_unknown_badge_embedding_name_is_also_hidden(self):
        rows = menu.build_menu(
            ["nomic-embed-text:latest"],
            16.0,
            64.0,
            catalog=(),
            badges={},
            installed_info={},
        )
        picks = [r["tag"] for r in menu._visible(rows) if menu._is_pick(r)]
        self.assertEqual(picks, [])
        rendered = "\n".join(model_menu.render(rows, None))
        self.assertNotIn("ON THIS PC", rendered)
        self.assertIn("Can't chat (hidden): nomic-embed-text:latest", rendered)


class TestOriginOnGet(unittest.TestCase):
    def setUp(self):
        self.token = "tok-test-123"
        self.handlers = {
            "view": lambda: {"ok": True},
            "snapshot": lambda: {"requests": []},
            "chat": lambda method, path, headers, body: (200, {"personas": []}),
        }

    def _call(self, method, path, headers=None):
        return homeport_server.route(
            method, path, "127.0.0.1:8787", headers or {}, None,
            handlers=self.handlers, assets={}, token=self.token, loopback_host=_loopback,
        )

    def test_get_api_view_refuses_foreign_origin(self):
        status, _, _ = self._call("GET", "/api/view", {"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        status, _, _ = self._call("GET", "/api/snapshot", {"Origin": "https://evil.example"})
        self.assertEqual(status, 403)

    def test_get_api_view_refuses_cross_site_fetch(self):
        status, _, _ = self._call("GET", "/api/view", {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)

    def test_get_api_view_allows_same_origin_and_no_origin(self):
        held = {"X-Homeport-Token": self.token}
        status, _, body = self._call("GET", "/api/view", {"Origin": "http://127.0.0.1:8787", **held})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body.decode("utf-8")), {"ok": True})
        status, _, _ = self._call("GET", "/api/view", held)
        self.assertEqual(status, 200)

    def test_view_and_snapshot_refuse_without_the_run_token(self):
        for path in ("/api/view", "/api/snapshot"):
            for headers in ({}, {"X-Homeport-Token": "wrong"}):
                self.assertEqual(self._call("GET", path, headers)[0], 403, (path, headers))
            self.assertEqual(self._call("GET", path, {"X-Homeport-Token": self.token})[0], 200, path)

    def test_get_api_chat_refuses_foreign_origin_even_with_valid_token(self):
        status, _, _ = self._call(
            "GET", "/api/chat/personas",
            {"X-Homeport-Token": self.token, "Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)
        status, _, _ = self._call(
            "GET", "/api/chat/personas",
            {"X-Homeport-Token": self.token, "Origin": "http://127.0.0.1:8787"},
        )
        self.assertEqual(status, 200)


class TestOfflineInstallers(unittest.TestCase):
    def test_ensure_agent_skips_npm_install_when_offline(self):
        lines = []
        called = []

        class FakeProc:
            def which(self, _name):
                return None

            def call(self, cmd):
                called.append(cmd)
                return 0

            def node_version(self):
                return "v22.20.0"

        with patch.dict(os.environ, {"HOMEPORT_OFFLINE": "1"}):
            with self.assertRaises(AgentSetupError) as ctx:
                agent_install.ensure_agent("pi", proc=FakeProc(), input_fn=lambda _: "y", out=lines.append)
        self.assertIn("offline", str(ctx.exception).lower())
        self.assertEqual(called, [])
        joined = "\n".join(lines)
        self.assertIn("npm install -g @earendil-works/pi-coding-agent", joined)
        self.assertIn("Offline: nothing was installed.", joined)

    def test_ensure_claude_skips_script_when_offline(self):
        lines = []
        called = []
        with patch.dict(os.environ, {"HOMEPORT_OFFLINE": "1"}):
            with self.assertRaises(AgentSetupError) as ctx:
                agent_proc.ensure_claude(
                    lambda _name: None,
                    lambda _prompt: "y",
                    lambda cmd: called.append(cmd) or 0,
                    lines.append,
                    "win32",
                )
        self.assertIn("offline", str(ctx.exception).lower())
        self.assertEqual(called, [])
        joined = "\n".join(lines)
        self.assertIn("irm https://claude.ai/install.ps1 | iex", joined)
        self.assertIn("Offline: nothing was installed.", joined)


if __name__ == "__main__":
    unittest.main()
