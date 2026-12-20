"""Tests for missing-checkpoint guidance (#283) and --continue-local inside the venv (#284)."""
import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import handoff
import run
from agl.app import agent, agent_session, bootstrap, server


class MissingCheckpointMessageTests(unittest.TestCase):
    def test_from_checkpoint_explains_how_to_create_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(handoff.HandoffError) as ctx:
                handoff.write_from_checkpoint(Path(tmp))
            msg = str(ctx.exception)
            self.assertIn(".agl", msg)
            self.assertIn("checkpoint.md", msg)
            self.assertIn("/steps", msg)
            self.assertIn("--agent claude --workspace", msg)
            self.assertIn("--transcript", msg)

    def test_continue_local_without_handoff_explains_how_to_make_one(self):
        lines = []
        got = agent_session._handoff_prompt(
            Path(r"C:\work\demo"), lambda _ws: None, lambda p: f"read {p}", lines.append)
        self.assertIsNone(got)
        text = "\n".join(lines)
        self.assertIn("no HANDOFF.md found", text)
        self.assertIn(".agl/checkpoint.md", text)
        self.assertIn("/steps", text)
        self.assertIn("handoff --from-checkpoint", text)


class ContinueLocalFromVenvTests(unittest.TestCase):
    def test_continue_local_skips_bootstrap_in_venv_and_passes_handoff_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = os.path.join(tmp, "ws")
            os.makedirs(ws, exist_ok=True)
            handoff_file = os.path.join(ws, "HANDOFF.md")
            with open(handoff_file, "w", encoding="utf-8") as handle:
                handle.write("# Hand-off\n")
            captured = {}

            def fake_launch(name, model, workspace, **kwargs):
                captured["name"] = name
                captured["prompt"] = kwargs.get("prompt")
                return 0

            with mock.patch.object(bootstrap, "is_in_venv", return_value=True), \
                 mock.patch.object(bootstrap, "bootstrap_venv", side_effect=AssertionError("must skip bootstrap in venv")), \
                 mock.patch.object(server, "setup_backend", return_value=("http://127.0.0.1:11434/v1", "127.0.0.1:11434", "ollama", False)), \
                 mock.patch.object(run.pick, "pick_model", return_value="qwen2.5:14b"), \
                 mock.patch.object(run.probe_app, "check_or_update_memory"), \
                 mock.patch.object(run, "_run_shell"), \
                 mock.patch.object(agent, "handle_agent") as handle_spy:
                run._main(["--agent", "pi", "--workspace", ws, "--continue-local"])
                self.assertTrue(handle_spy.called)
                args_passed = handle_spy.call_args[0][0]
                self.assertTrue(args_passed.continue_local)
                self.assertEqual(args_passed.workspace, ws)

            lines = []
            rc = agent_session.setup_run(
                "pi", "qwen2.5:14b", "http://127.0.0.1:11434/v1", Path(ws),
                continue_local=True,
                out=lines.append,
                validate=lambda _m: None,
                ensure_agent=lambda *a, **k: None,
                write_config=lambda *a, **k: types.SimpleNamespace(files=[], backup=None, command="pi", notes=[]),
                launch=fake_launch,
                endpoint_of=lambda u: u,
                hint=lambda: "",
                continue_prompt=lambda p: f"Continue from {p}",
                find_handoff=lambda _w: Path(handoff_file),
                environ={},
            )
            self.assertEqual(rc, 0)
            self.assertEqual(captured["name"], "pi")
            self.assertIn(handoff_file, captured["prompt"])
