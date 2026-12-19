"""--script FILE / --transcript FILE: the chat takes its lines from a file, and input() is always put back. Fakes only."""
import asyncio
import builtins
import contextlib
import io
import os
import re
import sys
import tempfile
import types
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agl.app.agent  # noqa: E402
from agl.app import scripted_input  # noqa: E402
from agl.app import server as agl_server  # noqa: E402
from agl.ui.cli_help import FLAGS  # noqa: E402

REAL_INPUT = builtins.input
STAMP = re.compile(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] ")


def say(*args, **kwargs):
    print(*args, **kwargs)  # looked up at call time, like banner.out: it lands on whatever sys.stdout is now


class FakeAgent:
    prompts = []

    def __init__(self, config=None):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        FakeAgent.prompts.append(prompt)

        async def reply():
            yield "the reply to " + prompt
        return reply()


class BrokenAgent(FakeAgent):
    async def chat(self, prompt):
        FakeAgent.prompts.append(prompt)
        raise RuntimeError("backend is down")


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name
        FakeAgent.prompts = []
        term = mock.patch.object(scripted_input, "_has_terminal", return_value=True)
        term.start()
        self.addCleanup(term.stop)

    def tearDown(self):
        self.assertIs(builtins.input, REAL_INPUT, "builtins.input must be the real one after every test")
        self.assertIs(scripted_input.chat_input(), builtins.input, "no script reader may outlive a run")

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8", "newline": ""})) as handle:
            handle.write(data)
        return path

    def args(self, **kw):
        base = {"script": None, "transcript": None, "answers": None, "yes": False}
        return types.SimpleNamespace(**{**base, **kw})

    def run_chat(self, lines, agent_cls=FakeAgent, *, open_session=True, transcript=True):
        """The whole path run.py takes, minus the real process: guard, apply, then the chat shell. Returns (exit code, transcript text)."""
        script = self.write("chat.txt", "".join(line + "\n" for line in lines))
        log = os.path.join(self.dir, "t.log") if transcript else None
        args = self.args(script=script, transcript=log)
        sdk = SimpleNamespace(Agent=agent_cls)
        ports = SimpleNamespace(MAX_SHELL_FAILURES=3)
        patches = [mock.patch.object(agl.app.agent, "_get_sdk", return_value=sdk),
                   mock.patch.object(agl.app.agent, "_resume", mock.AsyncMock())]
        if not open_session:
            patches.append(mock.patch.object(agl.app.agent, "_open_shell_session", mock.AsyncMock(return_value=None)))
        code = 0
        with contextlib.ExitStack() as stack, contextlib.redirect_stdout(io.StringIO()):
            for patch in patches:
                stack.enter_context(patch)
            try:
                with scripted_input.guard():
                    scripted_input.apply(args, say)
                    asyncio.run(agl.app.agent._run_shell(
                        "m", object(), {"left": False}, ports=ports, out=say,
                        input_fn=scripted_input.chat_input(), workspace=self.dir, window=(4096, "default")))
            except SystemExit as stop:
                code = stop.code
        text = ""
        if log and os.path.exists(log):
            with open(log, encoding="utf-8") as handle:
                text = handle.read()
        return code, text


class ScriptRuns(Base):
    def test_three_lines_run_in_order_and_the_run_exits_0(self):
        code, _ = self.run_chat(["one", "two", "three"])
        self.assertEqual(code, 0)
        self.assertEqual(FakeAgent.prompts, ["one", "two", "three"])

    def test_the_transcript_has_a_timestamp_on_every_line_with_each_prompt_and_reply(self):
        _, text = self.run_chat(["one", "two"])
        lines = text.splitlines()
        self.assertTrue(lines)
        for line in lines:
            self.assertRegex(line, STAMP)
        self.assertIn("You > one", text)
        self.assertIn("You > two", text)
        self.assertIn("the reply to one", text)
        self.assertIn("the reply to two", text)

    def test_an_exit_line_ends_early_with_0_even_with_lines_left_unread(self):
        code, _ = self.run_chat(["one", "exit", "never sent"])
        self.assertEqual(code, 0)
        self.assertEqual(FakeAgent.prompts, ["one"])

    def test_quit_and_q_also_end_early(self):
        for word in ("quit", "q"):
            FakeAgent.prompts = []
            code, _ = self.run_chat(["one", word, "never sent"])
            self.assertEqual((code, FakeAgent.prompts), (0, ["one"]), word)

    def test_a_backend_that_raises_makes_the_exit_non_zero(self):
        code, _ = self.run_chat(["one"], BrokenAgent)
        self.assertNotEqual(code, 0)
        self.assertIsNotNone(code)

    def test_lines_left_unread_without_exit_make_the_exit_non_zero_when_the_session_never_opened(self):
        code, _ = self.run_chat(["one", "two"], open_session=False)
        self.assertNotEqual(code, 0)
        self.assertEqual(FakeAgent.prompts, [])

    def test_stopping_after_too_many_errors_leaves_lines_unread_and_is_non_zero(self):
        code, _ = self.run_chat(["a", "b", "c", "d", "e"], BrokenAgent)
        self.assertNotEqual(code, 0)
        self.assertEqual(FakeAgent.prompts, ["a", "b", "c"])

    def test_a_run_with_no_transcript_flag_writes_no_file(self):
        self.run_chat(["one"], transcript=False)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "t.log")))

    def test_the_transcript_masks_token_lines_but_the_chat_still_gets_them(self):
        _, text = self.run_chat(["HF_TOKEN=hf_abc123secret", "Bearer xyz789tok"])
        self.assertNotIn("hf_abc123secret", text)
        self.assertNotIn("xyz789tok", text)
        self.assertEqual(FakeAgent.prompts, ["HF_TOKEN=hf_abc123secret", "Bearer xyz789tok"])

    def test_a_reply_line_holding_a_token_is_masked_too(self):
        _, text = self.run_chat(["Authorization: Bearer abc.def.ghi"])
        self.assertNotIn("abc.def.ghi", text)


class Refusals(Base):
    def assertRefused(self, args, expect=None):
        err = io.StringIO()
        with self.assertRaises(SystemExit) as refused, mock.patch.object(sys, "stderr", err):
            with scripted_input.guard():
                scripted_input.apply(args, say)
                self.fail("no line may be read from a refused run")
        self.assertEqual(refused.exception.code, 2)
        if expect:
            self.assertIn(expect, err.getvalue())
        return err.getvalue()

    def test_a_missing_script_is_refused(self):
        self.assertRefused(self.args(script=os.path.join(self.dir, "nope.txt")), "--script: there is no file at")

    def test_a_binary_script_is_refused(self):
        self.assertRefused(self.args(script=self.write("b.dat", b"hi\x00\x01\n")), "binary")

    def test_an_oversize_script_is_refused(self):
        self.assertRefused(self.args(script=self.write("big.txt", b"hi\n" * 400_000)), "--script")

    def test_a_script_with_over_2000_lines_is_refused(self):
        self.assertRefused(self.args(script=self.write("long.txt", "hi\n" * 2001)), "2,000")

    def test_a_refused_script_does_not_open_a_transcript(self):
        log = os.path.join(self.dir, "t.log")
        self.assertRefused(self.args(script=os.path.join(self.dir, "nope.txt"), transcript=log))
        self.assertFalse(os.path.exists(log))

    def test_script_with_yes_is_refused(self):
        self.assertRefused(self.args(script=self.write("s.txt", "hi\n"), yes=True), "--yes")

    def test_script_with_no_answers_and_no_terminal_is_refused(self):
        with mock.patch.object(scripted_input, "_has_terminal", return_value=False):
            self.assertRefused(self.args(script=self.write("s.txt", "hi\n")), "terminal")

    def test_script_with_answers_and_no_terminal_is_fine(self):
        with mock.patch.object(scripted_input, "_has_terminal", return_value=False):
            with scripted_input.guard():
                scripted_input.apply(self.args(script=self.write("s.txt", ""), answers=self.write("a.txt", "")), say)
                self.assertIsNot(scripted_input.chat_input(), builtins.input)

    def test_transcript_without_script_is_refused(self):
        self.assertRefused(self.args(transcript=os.path.join(self.dir, "t.log")), "--transcript needs --script")

    def test_yes_with_answers_prints_the_exact_message_and_exits_2(self):
        err = self.assertRefused(self.args(answers=self.write("a.txt", "y\n"), yes=True))
        self.assertEqual(err, scripted_input.YES_CONFLICT + "\n")
        self.assertEqual(scripted_input.YES_CONFLICT,
                         "--yes and --answers do opposite things: --yes skips the questions, "
                         "--answers answers them. Pick one.")


class Restore(Base):
    def test_input_is_the_real_one_after_a_normal_end(self):
        with scripted_input.guard():
            scripted_input.apply(self.args(answers=self.write("a.txt", "y\n")), say)
            self.assertIsNot(builtins.input, REAL_INPUT)

    def test_input_is_the_real_one_after_the_answers_file_runs_out(self):
        with self.assertRaises(SystemExit) as stop, contextlib.redirect_stdout(io.StringIO()):
            with scripted_input.guard():
                scripted_input.apply(self.args(answers=self.write("a.txt", "")), say)
                builtins.input("Question: ")
        self.assertEqual(stop.exception.code, 3)

    def test_input_is_the_real_one_after_an_exception(self):
        with self.assertRaises(RuntimeError):
            with scripted_input.guard():
                scripted_input.apply(self.args(answers=self.write("a.txt", "y\n")), say)
                raise RuntimeError("boom")

    def test_no_atexit_hook_is_registered(self):
        self.assertFalse(hasattr(scripted_input, "atexit"))

    def test_no_flags_changes_nothing_and_exits_normally(self):
        before_input, before_out = builtins.input, sys.stdout
        with scripted_input.guard():
            scripted_input.apply(self.args(), say)
            self.assertIs(builtins.input, before_input)
            self.assertIs(sys.stdout, before_out)
            self.assertIs(scripted_input.chat_input(), before_input)

    def test_stdout_is_put_back_after_a_transcript_run(self):
        with contextlib.redirect_stdout(io.StringIO()) as fake:
            with scripted_input.guard():
                scripted_input.apply(self.args(script=self.write("s.txt", ""), transcript=os.path.join(self.dir, "t.log")), say)
                self.assertIsNot(sys.stdout, fake)
            self.assertIs(sys.stdout, fake)


class Wiring(unittest.TestCase):
    def test_the_two_flags_are_in_the_help_with_a_sentence_each(self):
        flags = {names[0]: kwargs for names, kwargs in FLAGS}
        for name in ("--script", "--transcript"):
            self.assertEqual(flags[name]["metavar"], "FILE")
            self.assertGreater(len(flags[name]["help"]), 20)

    def test_setup_backend_is_interactive_with_a_script_and_no_terminal(self):
        ports = SimpleNamespace(
            config=SimpleNamespace(llm_base_url=lambda: "http://127.0.0.1:11434/v1"),
            sys=SimpleNamespace(stdin=None, stdout=None), _SETUP_ONLY=False,
            os=SimpleNamespace(environ={}), stage=lambda *a: None)
        args = SimpleNamespace(yes=False, answers=None, script="s.txt")
        with mock.patch.object(agl_server, "detect_backend", return_value="ollama"), \
                mock.patch.object(agl_server, "check_ollama_service", return_value=True), \
                mock.patch.object(agl_server.homeport_life, "after_step_2"):
            agl_server.setup_backend(args, ports=ports, out=lambda line: None)
        self.assertFalse(ports._SETUP_ONLY)


if __name__ == "__main__":
    unittest.main()
