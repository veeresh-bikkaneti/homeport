"""Tests for agl/ui/banner.py (Phase 5c)."""
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import agl.ui.banner as banner

MOCKUP = Path(__file__).resolve().parents[1] / "docs" / "mockups" / "wizard-2026-11-28.md"


def _mockup_fence(heading):
    """The first fenced block under a heading in the approved wizard mockup."""
    lines = MOCKUP.read_text(encoding="utf-8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(heading))
    fence = next(i for i in range(start, len(lines)) if lines[i].strip() == "```")
    body = []
    for line in lines[fence + 1:]:
        if line.strip() == "```":
            break
        body.append(line)
    return body


def _sample_ports(source, log_path):
    return SimpleNamespace(
        model_wizard=SimpleNamespace(CATALOG=[("qwen2.5:14b", 9.0, "fits")]),
        _FACTS={"source": source},
        PROJECT_DIR="/proj",
        path_join=lambda *parts: "/".join(parts),
        runlog=SimpleNamespace(log_path=lambda logs_dir: log_path),
        environ_get=lambda *_args, **_kwargs: None,
    )


class TestBanner(unittest.TestCase):
    def setUp(self):
        banner.set_plain(False)
        self.addCleanup(banner.set_plain, False)
        self._saved_color = os.environ.pop("NO_COLOR", None)
        if self._saved_color is not None:
            self.addCleanup(os.environ.__setitem__, "NO_COLOR", self._saved_color)

    def test_is_plain(self):
        self.assertTrue(banner.is_plain(True))
        ports = mock.Mock()
        ports.environ_get.return_value = "1"
        self.assertTrue(banner.is_plain(False, ports=ports))
        ports.environ_get.return_value = None
        self.assertFalse(banner.is_plain(False, ports=ports))
        banner.set_plain(True)
        self.assertTrue(banner.is_plain(False, ports=ports))

    def test_safe_print_normal(self):
        lines = []
        banner.safe_print("hello world", out=lines.append)
        self.assertEqual(lines, ["hello world"])

    def test_safe_print_unicode_encode_error(self):
        calls = []

        def faulty_out(text, **kwargs):
            if "█" in text and len(calls) == 0:
                calls.append("raised")
                raise UnicodeEncodeError("ascii", text, 0, 1, "ordinal not in range")
            calls.append(text)

        with mock.patch("sys.stdout", mock.Mock(encoding="ascii")):
            banner.safe_print("bar: █", out=faulty_out)
        self.assertIn("raised", calls)
        self.assertTrue(any("bar: ?" in c for c in calls if isinstance(c, str)))

    def test_stage_banner_formatting(self):
        lines = []
        banner.stage(2, 4, "SERVER", "checking service", plain=True, out=lines.append)
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], "")
        self.assertIn("step 2 of 4", lines[1])
        self.assertIn("checking service", lines[4])
        self.assertIn("[>]", lines[3])
        self.assertNotIn("█", lines[3])

    def test_stage_banner_rich(self):
        lines = []
        banner.stage(1, 4, "TEST", "rich test", plain=False, out=lines.append)
        self.assertEqual(len(lines), 5)
        self.assertIn("step 1 of 4", lines[1])
        self.assertIn("\u25cf", lines[3])

    def test_level_clear(self):
        ports = mock.Mock()
        ports.model_wizard.CATALOG = [("test-model", 4.5, "fast")]
        ports._FACTS = {"source": "test-source"}
        ports.PROJECT_DIR = "/fake/project"
        ports.path_join = lambda *p: "/".join(p)
        ports.runlog.log_path.return_value = "/fake/project/logs/test.log"
        ports.environ_get.return_value = "ollama"
        ports.coding_apps.lines.return_value = ["App Line 1", "App Line 2"]
        ports.config.llm_base_url.return_value = "http://localhost:11434"

        lines = []
        banner.level_clear("test-model", "test-agent", ready="Ready line", ports=ports, out=lines.append)
        combined = "\n".join(lines)
        self.assertIn("LEVEL CLEAR", combined)
        self.assertIn("test-model", combined)
        self.assertIn("4.5 GB", combined)
        self.assertIn("test-agent", combined)
        self.assertIn("Ready line", combined)
        self.assertIn("logs/test.log", combined)

    def test_context_check_skips_when_no_agent_setup(self):
        ports = mock.Mock()
        ports.agent_setup = None
        lines = []
        banner.context_check(True, ports=ports, out=lines.append)
        self.assertEqual(lines, [])

    def test_context_check_prints_the_mockup_lines(self):
        ports = mock.Mock()
        ports.environ_copy.return_value = {"OLLAMA_CONTEXT_LENGTH": "2048"}
        ports.agent_setup.live_window.return_value = (2048, "env")
        ports.agent_setup.window_target.return_value = (16384, 131072)
        ports.agent_setup.offer_window_copy.return_value = None
        ports.sys.platform = "linux"

        lines = []
        result = banner.context_check(True, model="qwen2.5:14b", ports=ports, out=lines.append)
        self.assertEqual(result, (2048, "env"))
        ports.agent_setup.offer_window_copy.assert_called_once_with("qwen2.5:14b", 16384, out=lines.append)
        self.assertEqual(lines, [
            "  qwen2.5:14b runs with a 2,048 token window.",
            "  Coding agents want about 16,384 on this GPU.",
        ])
        ports.agent_setup.window_target.assert_called_once_with("qwen2.5:14b", "", {"OLLAMA_CONTEXT_LENGTH": "2048"})

    def _offer_ports(self, made):
        ports = mock.Mock()
        ports.environ_copy.return_value = {}
        ports.agent_setup.live_window.return_value = (4096, "default")
        ports.agent_setup.window_target.return_value = (16384, 131072)
        ports.agent_setup.offer_window_copy.return_value = made
        return ports

    def test_context_check_returns_the_copy_and_tells_the_new_window_last(self):
        ports, lines = self._offer_ports("qwen2.5:14b-ctx16k"), []
        ports.agent_setup.live_window.side_effect = lambda m, *_: (16384, "model") if "-ctx" in m else (4096, "default")
        result = banner.context_check(True, model="qwen2.5:14b", told=True, ports=ports, out=lines.append)
        self.assertEqual(result, (16384, "model", "qwen2.5:14b-ctx16k"))
        self.assertEqual(lines, [
            "  qwen2.5:14b runs with Ollama's default 4,096 tokens.",
            "  Coding agents want about 16,384 on this GPU.",
            "  The coding app we set up is told: 16,384.",
        ])

    def test_context_check_told_after_a_no_keeps_the_old_window(self):
        ports, lines = self._offer_ports(None), []
        result = banner.context_check(True, model="qwen2.5:14b", told=True, ports=ports, out=lines.append)
        self.assertEqual(result, (4096, "default"))
        self.assertEqual(lines[-1], "  The coding app we set up is told: 4,096.")

    def test_context_check_not_interactive_never_offers(self):
        ports, lines = self._offer_ports("x"), []
        result = banner.context_check(False, model="qwen2.5:14b", ports=ports, out=lines.append)
        self.assertEqual(result, (4096, "default"))
        ports.agent_setup.offer_window_copy.assert_not_called()

    def test_context_check_covered_window_never_offers(self):
        ports, lines = self._offer_ports("x"), []
        ports.agent_setup.live_window.return_value = (32768, "model")
        banner.context_check(True, model="qwen2.5:14b-omb-32k", ports=ports, out=lines.append)
        ports.agent_setup.offer_window_copy.assert_not_called()
        self.assertEqual(lines[-1], "  That covers the 16,384 this GPU can give. No copy needed.")

    def test_print_header_flag_check(self):
        ports = mock.Mock()
        ports.environ_get.return_value = "1"
        lines = []
        banner.print_header(ports=ports, out=lines.append)
        self.assertEqual(lines, [])

        ports.environ_get.return_value = None
        banner.print_header(ports=ports, out=lines.append)
        self.assertEqual(len(lines), 0)
        self.assertNotIn("Google Antigravity Local", "\n".join(lines))

    def test_stage_step_2_title_and_strip_match_the_mockup(self):
        body = _mockup_fence("### Step 1 and 2")
        lines = []
        banner.stage(2, 5, "SERVER", "Ollama is answering on this PC", plain=False, out=lines.append)
        shown = [line for line in lines if line]
        self.assertEqual(shown[0], body[0])
        self.assertEqual(shown[1], body[1])
        self.assertEqual(shown[2], body[2])
        self.assertEqual(len(shown[0]), 72)
        self.assertEqual(len(shown[1]), 75)
        self.assertGreater(len(shown), 3)
        self.assertIn("Ollama is answering on this PC", shown[-1])

    def test_level_clear_matches_the_mockup_step_5(self):
        body = _mockup_fence("### Step 5:")
        ready = body[-1][len("  ") + 10:]
        ports = _sample_ports("installed", "/proj/logs/run-2026-11-28.log")
        lines = []
        banner.level_clear(
            "qwen2.5:14b",
            "Claude Code",
            ready=ready,
            ports=ports,
            out=lines.append,
            window=(65536, "model"),
        )
        self.assertEqual(lines[0].split(), body[0].split())
        self.assertEqual(len(lines[0]), 72)
        self.assertEqual(len(lines[1]), 75)
        self.assertEqual(lines[1:], body[1:])
        self.assertNotIn("unknown", "\n".join(lines))
        self.assertNotIn("catalog", "\n".join(lines))

    def test_plain_frames_are_ascii_and_at_most_78(self):
        banner.set_plain(True)
        self.addCleanup(banner.set_plain, False)
        ports = _sample_ports("installed", "/proj/logs/run-2026-11-28.log")
        lines = []
        banner.print_header(ports=ports, out=lines.append, n=2, total=5)
        banner.stage(3, 5, "MODEL", "pick the model", plain=True, out=lines.append)
        banner.level_clear(
            "qwen2.5:14b",
            "Claude Code",
            ready="run  claude  in this folder",
            ports=ports,
            out=lines.append,
            window=(65536, "model"),
        )
        self.assertGreaterEqual(len(lines), 3)
        for line in lines:
            self.assertTrue(all(ord(ch) < 128 for ch in line), line)
            self.assertLessEqual(len(line), 78, line)
        titles = [line for line in lines if "Homeport setup" in line]
        rules = [line for line in lines if line.strip("-") == "" or set(line.strip()) == {"-"}]
        rules = [line for line in rules if line]
        self.assertTrue(titles)
        self.assertTrue(all(len(line) == 72 for line in titles), titles)
        self.assertTrue(rules)
        self.assertTrue(all(len(line) == 75 for line in rules), rules)


if __name__ == "__main__":
    unittest.main()
