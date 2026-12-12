"""Item 6 (RC-12): `/steps <task>` in the coding shell runs the same step mode as the run.py shell.

Fakes only: the chat agent, the SDK and the checkpoint port. The root wiring is checked by a @real_tool
subprocess that never reaches Ollama (LOCAL_LLM_BACKEND=openai skips the window read).
"""
import asyncio
import io
import os
import subprocess
import sys
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agl.app import agent_code  # noqa: E402
from agl.core import checkpoint, steps  # noqa: E402
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT  # noqa: E402
from agl.ui import agent_print  # noqa: E402
from real_tool import real_tool  # noqa: E402

BLANK = checkpoint.render(checkpoint.TEMPLATE, "T")
OPEN_TWO = steps.with_plan(BLANK, ["a", "b"], "T")


class FakeIO:
    """In-memory stand-in for agl/platform/step_io.py."""

    def __init__(self, text=BLANK):
        self.texts = [text]

    def checkpoint_path(self, workspace):
        return Path("<repo>") / ".agl" / "checkpoint.md"

    def read_checkpoint(self, workspace):
        return self.texts[-1]

    def write_checkpoint(self, workspace, text):
        self.texts.append(text)

    def leaves_project(self, workspace):
        return False

    def is_tracked(self, workspace):
        return False

    def run_test(self, cmd, workspace):
        return (0, [])


class FakeAgent:
    """Plan prompts get three steps, checks say yes, anything else is a chat reply."""

    prompts = []
    configs = []

    def __init__(self, config=None):
        FakeAgent.configs.append(config)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        FakeAgent.prompts.append(prompt)
        if prompt.startswith("Split"):
            reply = "1. a\n2. b\n3. c"
        elif prompt.startswith("Answer yes"):
            reply = "yes"
        else:
            reply = "ok"

        async def chunks():
            yield reply
        return chunks()


def answers(*values, asked=None):
    pending = list(values)

    def ask(prompt):
        if asked is not None:
            asked.append(prompt)
        if not pending:
            raise EOFError
        return pending.pop(0)
    return ask


def fake_sdk():
    """An SDK stand-in whose config is the kwargs dict, so a test can read what the shell configured."""
    return types.SimpleNamespace(Agent=FakeAgent, LocalOpenAIAgentConfig=lambda **kw: kw,
                                 policy=types.SimpleNamespace(allow_all=lambda: "allow", confirm_run_command=lambda handler=None: ["confirm"]),
                                 CapabilitiesConfig=lambda **kw: None)


def steps_kw(io, inputs, lines, window_of=None, ports=True):
    out = lambda text="", end="\n", flush=False: lines.append(text + end)  # noqa: E731
    ports_obj = types.SimpleNamespace(step_io=io, task_report=types.SimpleNamespace(snapshot=lambda ws: {})) \
        if ports else None
    return {"new_agent": FakeAgent, "workspace": "ws", "ports": ports_obj, "out": out, "input_fn": inputs,
            "window_of": window_of or (lambda: (16384, "model"))}


class StepsInChatLoop(unittest.TestCase):
    def setUp(self):
        FakeAgent.prompts = []
        FakeAgent.configs = []

    def run_chat(self, *typed, io=None, lines=None, window_of=None, ports=True):
        """One chat session. The chat and the step runner share one input source, as the real shell does."""
        inputs = answers(*typed)
        io = io or FakeIO()
        view = mock.Mock()
        kw = steps_kw(io, inputs, lines if lines is not None else [], window_of=window_of, ports=ports)
        asyncio.run(agent_code.chat_loop(FakeAgent(), "ws", False, input_fn=inputs, memory_search=None,
                                         wiki_dir=None, view=view, steps=kw))
        return view, io

    def test_steps_runs_step_mode_and_never_reaches_the_chat(self):
        lines = []
        view, io = self.run_chat("/steps build it", "y", "", "exit", lines=lines)
        self.assertIn("Step mode. Window: 16384 tokens. Each step is a fresh chat.\n", lines)
        self.assertEqual(steps.done_steps(io.texts[-1]), ["a", "b", "c"])
        self.assertTrue(any(p.startswith("Split") for p in FakeAgent.prompts))
        self.assertNotIn("/steps build it", FakeAgent.prompts)
        view.answer_prompt.assert_not_called()

    def test_the_window_is_read_when_the_command_runs(self):
        window_of = mock.Mock(return_value=(16384, "model"))
        lines = []
        self.run_chat("/steps build it", "y", "", "exit", lines=lines, window_of=window_of)
        window_of.assert_called_once_with()
        self.assertIn("Step mode. Window: 16384 tokens. Each step is a fresh chat.\n", lines)

    def test_bare_steps_prints_usage_and_runs_nothing(self):
        lines = []
        self.run_chat("/steps", "exit", lines=lines)
        self.assertIn("Usage: /steps <task>\n", lines)
        self.assertEqual(FakeAgent.prompts, [])

    def test_steps_without_a_workspace_port_says_so(self):
        lines = []
        self.run_chat("/steps build it", "exit", lines=lines, ports=False)
        self.assertIn("Step mode needs the workspace folder, so it can't run here.\n", lines)
        self.assertEqual(FakeAgent.prompts, [])

    def test_a_plain_task_still_goes_to_the_chat(self):
        view, _ = self.run_chat("hello", "exit")
        self.assertEqual(len(FakeAgent.prompts), 1)
        self.assertTrue(FakeAgent.prompts[0].startswith("hello"))
        view.answer_prompt.assert_called_once_with()


class HelpAndResume(unittest.TestCase):
    def setUp(self):
        FakeAgent.prompts = []
        FakeAgent.configs = []

    def test_help_lists_steps(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            agent_print.help()
        self.assertIn("/steps <task>", buf.getvalue())

    def test_session_offers_open_steps_before_the_first_prompt(self):
        io_port = FakeIO(OPEN_TWO)
        lines, asked = [], []
        inputs = answers("y", "", "exit", asked=asked)
        with mock.patch("agl.app.agent_code.os.makedirs"):
            asyncio.run(agent_code.run_interactive_session(
                "http://h:11434/v1", "m1", "ws", False, sdk=fake_sdk(), input_fn=inputs, memory_search=None,
                wiki_dir=None, view=mock.Mock(), steps=steps_kw(io_port, None, lines)))
        self.assertTrue(asked[0].startswith("Resume at step 1 of 2?"), asked)
        self.assertEqual(steps.done_steps(io_port.texts[-1]), ["a", "b"])
        self.assertFalse(any(p.startswith("Split") for p in FakeAgent.prompts))  # resumed, not re-planned

    def test_no_open_steps_asks_nothing_at_start(self):
        asked = []
        with mock.patch("agl.app.agent_code.os.makedirs"):
            asyncio.run(agent_code.run_interactive_session(
                "http://h:11434/v1", "m1", "ws", False, sdk=fake_sdk(), input_fn=answers("exit", asked=asked),
                memory_search=None, wiki_dir=None, view=mock.Mock(), steps=steps_kw(FakeIO(), None, [])))
        self.assertEqual(asked, ["CodeAgent [You] > "])

    def test_step_agent_gets_the_run_py_system_prompt_and_the_chat_does_not(self):
        with mock.patch("agl.app.agent_code.os.makedirs"):
            asyncio.run(agent_code.run_interactive_session(
                "http://h:11434/v1", "m1", "ws", False, sdk=fake_sdk(), input_fn=answers("exit"),
                memory_search=None, wiki_dir=None, view=mock.Mock(), steps=steps_kw(FakeIO(), None, [])))
        chat = FakeAgent.configs[0]
        self.assertNotIn("system_instructions", chat)
        step = agent_code.agent_config(fake_sdk(), "http://h:11434/v1", "m1", "ws", system=MAIN_SYSTEM_PROMPT)
        self.assertEqual(step["system_instructions"], MAIN_SYSTEM_PROMPT)


@real_tool
class RootShellWiring(unittest.TestCase):
    def test_steps_in_the_root_shell_prints_usage(self):
        code = """
import sys, types, asyncio, builtins
class A:
    def __init__(s, c): pass
    async def __aenter__(s): return s
    async def __aexit__(s, *a): pass
names = ['google', 'google.antigravity', 'google.antigravity.hooks', 'google.antigravity.types']
m = {k: types.ModuleType(k) for k in names}
m['google.antigravity'].Agent = A
m['google.antigravity'].LocalOpenAIAgentConfig = lambda **k: None
m['google.antigravity.hooks'].policy = types.SimpleNamespace(allow_all=lambda: None, confirm_run_command=lambda handler=None: ["confirm"])
m['google.antigravity.types'].CapabilitiesConfig = lambda **k: None
sys.modules.update(m)
import code_agent
it = iter(['/steps', 'exit'])
builtins.input = lambda p='': next(it)
asyncio.run(code_agent.run_interactive_session('u', 'm', 'ws'))
"""
        env = dict(os.environ, LOCAL_LLM_BACKEND="openai")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env)
        self.assertIn("Usage: /steps <task>", r.stdout, r.stderr)


if __name__ == "__main__":
    unittest.main()
