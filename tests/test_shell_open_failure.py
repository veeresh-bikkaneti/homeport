"""Shell session open: a second open that fails (Kenny's step 11) must explain itself in plain
words and end the run, never raise a traceback out of the shell. The demo failing must not take
the shell down with it (G3)."""

import asyncio
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import run  # noqa: E402
import agl.app.agent  # noqa: E402
from agl.ui import banner  # noqa: E402

os.environ["ANTIGRAVITY_NO_RUN_LOG"] = "1"

TOOL_ERROR = ValueError("Failed to parse the parameter claims of function verify_claims")


def make_sdk(fail_open_from=None, demo_error=None):
    """Fake SDK. fail_open_from: the Agent open number (1-based) that raises TOOL_ERROR.
    demo_error: raised by the first chat call (the demo) only."""
    state = {"opened": 0, "chats": 0}

    class FakeAgent:
        def __init__(self, config):
            self.config = config

        async def __aenter__(self):
            state["opened"] += 1
            if fail_open_from is not None and state["opened"] >= fail_open_from:
                raise TOOL_ERROR
            return self

        async def __aexit__(self, *exc_info):
            return False

        async def chat(self, prompt):
            state["chats"] += 1
            if demo_error is not None and state["chats"] == 1:
                raise demo_error

            async def chunks():
                if False:
                    yield ""
            return chunks()

    class FakeConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    pkg = types.ModuleType("google.antigravity")
    pkg.Agent = FakeAgent
    pkg.LocalOpenAIAgentConfig = FakeConfig
    types_mod = types.ModuleType("google.antigravity.types")
    types_mod.CapabilitiesConfig = lambda **kw: None
    hooks_mod = types.ModuleType("google.antigravity.hooks")
    hooks_mod.policy = types.SimpleNamespace(allow_all=lambda: None, confirm_run_command=lambda handler=None: ["confirm"])
    modules = {"google": types.ModuleType("google"), "google.antigravity": pkg,
               "google.antigravity.types": types_mod, "google.antigravity.hooks": hooks_mod}
    return modules, state


def run_it(inputs, **sdk_kwargs):
    modules, state = make_sdk(**sdk_kwargs)
    answers = iter(inputs)

    def fake_input(prompt=""):
        return next(answers)

    out, err = io.StringIO(), None
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, modules), \
            mock.patch.object(run, "PROJECT_DIR", tmp), mock.patch.object(run, "_SETUP_ONLY", False), \
            mock.patch.object(banner, "stage"), mock.patch.object(banner, "context_check", return_value=(32768, "ollama")), \
            mock.patch.object(banner, "level_clear"), mock.patch("builtins.input", side_effect=fake_input), \
            contextlib.redirect_stdout(out):
        try:
            asyncio.run(agl.app.agent.run_agent("m", "http://localhost:11434/v1",
                                                ports=run.build_ports(), out=banner.out, input_fn=input))
        except BaseException as exc:
            err = exc
    return out.getvalue(), err, state


class ShellOpenFailure(unittest.TestCase):
    def test_second_open_failure_explains_and_ends_without_traceback(self):
        out, err, state = run_it(["exit"], fail_open_from=2)
        self.assertIsNone(err)
        self.assertEqual(state["opened"], 2)
        self.assertIn("could not start", out)
        self.assertIn("Next step:", out)
        self.assertNotIn("Traceback", out)

    def test_demo_failure_still_reaches_the_shell(self):
        out, err, state = run_it(["exit"], demo_error=ValueError("demo blew up"))
        self.assertIsNone(err)
        self.assertIn("Demo notice", out)
        self.assertIn("Interactive Local Agent Shell", out)
        self.assertIn("Goodbye", out)


if __name__ == "__main__":
    unittest.main()
