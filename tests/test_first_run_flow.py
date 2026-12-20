"""Regression tests for story #258: sample QA answers order, declined download loop, F-60 license wording, and O-2b offline deck get.

Uses fakes only: no real processes, sockets, urllib, or subprocess.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from agl.app import app_choice, homeport_cli, pick, scripted_input  # noqa: E402
from agl.core import flags, menu, pull_gate  # noqa: E402
from agl.ui import homeport_deck  # noqa: E402
from test_homeport_command_wiring import _ports as _deck_ports  # noqa: E402


class _FakeModelWizard:
    CATALOG = [("qwen2.5-coder:14b", 9.0, "catalog pick")]
    FIT_HEADROOM = 1.2
    FIT_TEXT = {"gpu": "fits GPU", "mixed": "part on CPU", "cpu": "mostly CPU", "too big": "too big"}
    _STATE = {"offline": False}
    TAG_RE = menu.TAG_RE

    @staticmethod
    def _norm(tag):
        return (tag or "").strip().lower()

    @staticmethod
    def is_hf_tag(tag):
        return (tag or "").startswith("hf.co/")

    @staticmethod
    def fit_label(size, vram, ram, headroom=1.2):
        return "gpu"


class _FakeRanking:
    @staticmethod
    def best_for_agent(pool):
        return pool[0] if pool else None

    @staticmethod
    def agent_candidates(pool):
        return list(pool)


class _FakePickPorts:
    """Minimal ports for select_and_pull_model tests."""

    def __init__(self, installed=(), pull_decisions=("no",)):
        self.installed = list(installed)
        self._decisions = iter(pull_decisions)
        self._FACTS = {"source": "installed"}
        self.env_updates = []
        self.model_wizard = _FakeModelWizard
        self.ranking = _FakeRanking
        self.pull_gate = self
        self.download_size = self
        self.ledger = self
        self.capabilities = self
        self.ollama_models = self
        self.state = self

    def _load_env(self):
        pass

    def environ_get(self, key, default=None):
        return default

    def get_hardware_profile(self):
        return {"ram_gb": 64.0, "vram_gb": 16.0, "gpu_name": "FakeGPU"}

    def get_free_resources(self):
        return {"gpu_known": True, "free_vram_gb": 16.0, "free_ram_gb": 64.0, "free_disk_gb": 500.0, "disk_total_gb": 1000.0}

    def get_installed_ollama_models(self, _base_url):
        return list(self.installed)

    def get_installed_details(self, _base_url):
        return {}

    def get_ledger_entries(self):
        return []

    def lookup(self, _details, _name):
        return None

    def status(self, _name, _entries):
        return "unproven"

    def ollama_badges(self, _caps):
        return ()

    def confirm_tools(self, badges):
        return badges

    def kind_from_ollama(self, _caps):
        return "chat"

    def format_badges(self, _badges):
        return ""

    def get_model_capability_score(self, _name):
        return 50.0

    def hardware_tier_model(self, _vram, _ram):
        return "qwen2.5-coder:14b"

    def _ledger_warning(self, _name, _entries):
        pass

    def _refuse_non_chat(self, _name, _pool):
        return False

    def _hf_tag_ok(self, _tag):
        return True

    def update_env_model(self, tag):
        self.env_updates.append(tag)

    def read_upgrade_state(self, _path):
        return {}

    def resolve(self, _tag, _list_gb=None):
        return {"gb": 9.0, "source": "list"}

    def ask_pull(self, plan, interactive):
        if not interactive:
            return "non_interactive"
        return next(self._decisions, "no")


class SampleAnswersOrder(unittest.TestCase):
    """docs/examples/qa-answers.txt must match setup's real question order: model menu, then coding app, then y/N offers."""

    def test_sample_answers_walk_real_setup_order(self):
        path = ROOT / "docs" / "examples" / "qa-answers.txt"
        lines = scripted_input.load_lines(str(path), "--answers")
        self.assertGreaterEqual(len(lines), 3)

        out = []
        reader = scripted_input.LineReader(lines, out.append, on_empty=scripted_input._ran_out(out.append))

        # Step 3: model menu runs FIRST (expects a row number or tag, not 'shell')
        model_answer = reader("  > ")
        self.assertTrue(model_answer.isdigit(), f"first answer must be a model row number, got {model_answer!r}")

        # Coding app choice runs SECOND (expects 1-5 or a valid app name such as 'shell')
        app = app_choice.chosen_app(None, None, True, input_fn=reader, out=out.append)
        self.assertEqual(app, "shell")
        self.assertFalse(any("is not on the list" in line for line in out), out)

        # Remaining answers decline any optional download / context / VS Code [y/N] question
        for _ in range(len(lines) - 2):
            self.assertEqual(reader("  Offer? [y/N] ").strip().lower(), "n")


class DeclinedDownloadReturnsToMenu(unittest.TestCase):
    def test_declined_download_prints_pull_command_and_reshows_menu(self):
        lines = []
        ports = _FakePickPorts(installed=["installed:7b"], pull_decisions=("no",))
        menu_picks = iter(["missing:14b", "installed:7b"])
        asks = []

        def fake_ask(*_args, **_kwargs):
            asks.append(1)
            return next(menu_picks)

        result = pick.select_and_pull_model(
            "http://127.0.0.1:11434",
            interactive=True,
            ports=ports,
            out=lines.append,
            ask=fake_ask,
            stage=lambda *_a: None,
        )
        text = "\n".join(lines)
        self.assertEqual(result, "installed:7b")
        self.assertEqual(len(asks), 2)
        self.assertIn("Nothing downloaded.", text)
        self.assertIn("ollama pull missing:14b", text)

    def test_non_interactive_never_loops_on_missing_model(self):
        lines = []
        ports = _FakePickPorts(installed=())
        asks = []

        def fake_ask(*_args, **_kwargs):
            asks.append(1)
            return "missing:14b"

        result = pick.select_and_pull_model(
            "http://127.0.0.1:11434",
            interactive=False,
            ports=ports,
            out=lines.append,
            ask=fake_ask,
            stage=lambda *_a: None,
        )
        text = "\n".join(lines)
        self.assertIsNone(result)
        self.assertEqual(asks, [])
        self.assertIn("cannot ask you", text)
        self.assertIn("ollama pull qwen2.5-coder:14b", text)

    def test_answers_file_running_out_after_decline_exits_3(self):
        lines = []
        ports = _FakePickPorts(installed=(), pull_decisions=("no",))
        reader = scripted_input.LineReader(["missing:14b"], lines.append, on_empty=scripted_input._ran_out(lines.append))

        def fake_ask(*_args, **_kwargs):
            return reader("  > ")

        with self.assertRaises(SystemExit) as caught:
            pick.select_and_pull_model(
                "http://127.0.0.1:11434",
                interactive=True,
                ports=ports,
                out=lines.append,
                ask=fake_ask,
                stage=lambda *_a: None,
            )
        self.assertEqual(caught.exception.code, scripted_input.RAN_OUT_EXIT)
        self.assertIn("answers file ran out at: >", "\n".join(lines))

    def test_eof_at_pull_gate_prints_pull_command_and_does_not_repeat_menu(self):
        lines = []
        ports = _FakePickPorts(installed=["installed:7b"], pull_decisions=("eof",))
        asks = []

        def fake_ask(*_args, **_kwargs):
            asks.append(1)
            return "missing:14b"

        result = pick.select_and_pull_model(
            "http://127.0.0.1:11434",
            interactive=True,
            ports=ports,
            out=lines.append,
            ask=fake_ask,
            stage=lambda *_a: None,
        )
        text = "\n".join(lines)
        self.assertIsNone(result)
        self.assertEqual(len(asks), 1)
        self.assertIn("Nothing downloaded.", text)
        self.assertIn("ollama pull missing:14b", text)

    def test_ask_pull_returns_eof_on_eof_error(self):
        lines = []
        plan = {
            "tag": "gpt-oss:20b", "quant": "Q4_K_M", "size_gb": 14.0, "size_source": "registry",
            "license": "apache-2.0", "gated": False, "free_disk_gb": 200.0, "disk_total_gb": 1000.0,
        }

        def raise_eof(_prompt):
            raise EOFError()

        decision = pull_gate.ask_pull(plan, True, input_fn=raise_eof, out=lines.append)
        self.assertEqual(decision, "eof")


class LicenseLineWording(unittest.TestCase):
    def test_missing_license_says_not_listed_check_model_page(self):
        lines = []
        plan = {
            "tag": "gpt-oss:20b", "quant": "Q4_K_M", "size_gb": 14.0, "size_source": "registry",
            "license": None, "gated": False, "free_disk_gb": 200.0, "disk_total_gb": 1000.0,
        }
        decision = pull_gate.ask_pull(plan, True, input_fn=lambda _p: "n", out=lines.append)
        self.assertEqual(decision, "no")
        text = "\n".join(lines)
        self.assertIn("license: not listed, check the model page", text)
        self.assertNotIn("license: unknown", text)


class OfflineDeckGet(unittest.TestCase):
    def test_get_offline_then_stop_prints_offline_message_and_pull_line_before_stopped(self):
        out = []
        cmds = iter([["get not-installed:1b", "stop"]])
        host = mock.Mock()
        host.state.return_value = {}
        host.stop_trace = lambda *_a, **_k: None
        host.life.stop_running = lambda *_a, **_k: None
        args = mock.Mock(project=None, drawer=0, plain=True)
        fake_ports = _deck_ports()

        orig_action_ports = homeport_cli.homeport_ops.action_ports
        holder = {}

        def capture_actions(*a, **k):
            holder["control"] = a[3]
            return orig_action_ports(*a, **k)

        with mock.patch.dict(os.environ, {flags.OFFLINE_FLAG: "1"}), \
                mock.patch.object(homeport_cli.homeport_ops, "action_ports", side_effect=capture_actions), \
                mock.patch.object(homeport_cli.serve_app, "stop_steps", return_value=[]), \
                mock.patch.object(homeport_cli.life_app, "stop"), \
                mock.patch.object(homeport_cli.homeport_actions, "run") as run_action:
            replies = [
                {"msg": flags.offline_pull_line("not-installed:1b")},
                {"run": "stop", "msg": "Stopping."},
            ]
            calls = {"n": 0}

            def dispatch(line, confirm, ports):
                idx = calls["n"]
                calls["n"] += 1
                if idx == 1:
                    holder["control"].stopping.set()
                return replies[idx]

            run_action.side_effect = dispatch
            code = homeport_cli.deck(
                fake_ports, host, args, out.append, lambda _s: None, True, lambda: next(cmds, []), homeport_deck.render
            )

        self.assertEqual(code, 0)
        joined = "\n".join(out)
        self.assertIn("Offline: nothing was downloaded", joined)
        self.assertIn("ollama pull not-installed:1b", joined)
        self.assertIn("Homeport stopped.", joined)
        self.assertLess(joined.index("Offline: nothing was downloaded"), joined.index("Homeport stopped."))


if __name__ == "__main__":
    unittest.main()
