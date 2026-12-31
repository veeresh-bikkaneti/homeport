"""Recovery from a tool call Ollama can't parse. No real Ollama in here."""
import asyncio
import pathlib
import tempfile
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import edit_eval_trial  # noqa: E402

import agl.app.agent as agent_shell  # noqa: E402
from agl.app import agent_code, recover, step_runner  # noqa: E402
from agl.core import capabilities  # noqa: E402
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT  # noqa: E402

PARSE = "error parsing tool call: invalid character 'W' looking for beginning of value (500)"
ON = {"AGL_TOOLCALL_RECOVER": "1"}


class Fleet:
    """Hands out fake agents. The first `fails` chats raise, and a failed agent stays dead, like the real one."""

    def __init__(self, fails, error=PARSE):
        self.fails, self.error, self.opened, self.prompts = fails, error, 0, []

    def __call__(self):
        fleet = self

        class Agent:
            dead = False

            async def __aenter__(self):
                fleet.opened += 1
                return self

            async def __aexit__(self, *exc):
                return False

            async def chat(self, prompt):
                fleet.prompts.append(prompt)
                dead, fails = self.dead, fleet.fails > 0

                async def stream():
                    if fails:  # raised while the reply is read, not only by chat()
                        fleet.fails -= 1
                        self.dead = True
                        raise RuntimeError(fleet.error)
                    if not dead:
                        yield "done"

                return stream()

        return Agent()


def talk(fleet, env, turns=1):
    said, replies = [], []

    async def turn(agent, message):
        return "".join([c async for c in await agent.chat(message)])

    async def main():
        async with recover.LiveAgent(fleet) as agent:
            for _ in range(turns):
                try:
                    replies.append(await recover.send(agent, "task", turn, environ=env,
                                                      say=lambda n, limit: said.append(recover.notice(n, limit))))
                except RuntimeError as exc:
                    replies.append(exc)

    asyncio.run(main())
    return replies, said


class BadToolCall(unittest.TestCase):
    """The harness words the same dead end another way. Messages copied from real runs (gate #315)."""

    REAL = (
        "model output error: invalid tool call error (invalid_args) argument Overwrite not found",
        "model output error: invalid tool call error (invalid_args) C:/w/test.txt does not exist",
        "model output error: invalid tool call error (unknown_tool) unknown tool name: `search_file`",
    )

    def test_each_real_message_gets_a_fresh_agent_and_a_retry(self):
        for error in self.REAL:
            with self.subTest(error=error):
                fleet = Fleet(1, error)
                replies, said = talk(fleet, ON)
                self.assertEqual(replies, ["done"])
                self.assertEqual((fleet.opened, len(said)), (2, 1))


class InteractiveShell(unittest.TestCase):
    """The shell run.py opens, not code_agent.py's. It had no recovery at all (#398)."""

    def test_a_bad_tool_call_is_retried_on_a_fresh_agent(self):
        fleet, typed, printed = Fleet(1, BadToolCall.REAL[0]), ["task", "exit"], []
        sdk = mock.Mock(Agent=lambda config: fleet())
        with mock.patch.dict("sys.modules", {"google.antigravity": sdk}), mock.patch.dict("os.environ", clear=False) as env:
            env.pop("AGL_TOOLCALL_RECOVER", None)
            asyncio.run(agent_shell._run_shell("m", object(), {"left": False}, ports=mock.Mock(MAX_SHELL_FAILURES=3), input_fn=lambda _: typed.pop(0),
                                               out=lambda text="", **_: printed.append(str(text))))
        screen = "\n".join(printed)
        self.assertIn(recover.notice(1, recover.LIMIT), screen)
        self.assertIn("done", screen)
        self.assertNotIn("Error during response", screen)
        self.assertEqual(fleet.opened, 2)


class Recover(unittest.TestCase):
    def test_one_bad_call_is_retried_on_a_fresh_agent(self):
        fleet = Fleet(1)
        replies, said = talk(fleet, ON)
        self.assertEqual(replies, ["done"])
        self.assertEqual(fleet.opened, 2)
        self.assertEqual(fleet.prompts, ["task", "task\n\n" + recover.NOTE])
        self.assertEqual(said, ["The model sent a tool call Ollama couldn't read. Trying again (1 of 2)."])

    def test_gives_up_after_two_and_leaves_a_live_agent(self):
        replies, said = talk(Fleet(3), ON, turns=2)
        self.assertEqual(str(replies[0]), PARSE)
        self.assertEqual(replies[1], "done")
        self.assertEqual(len(said), 2)

    def test_switch_off_shows_the_error_and_the_next_message_gets_a_fresh_agent(self):
        fleet = Fleet(1)
        replies, said = talk(fleet, {}, turns=2)
        self.assertEqual((str(replies[0]), replies[1], said), (PARSE, "done", []))
        self.assertEqual((fleet.opened, fleet.prompts), (2, ["task", "task"]))

    def test_other_errors_are_not_retried(self):
        fleet = Fleet(1, error="500 out of memory")
        replies, said = talk(fleet, ON)
        self.assertEqual((str(replies[0]), fleet.opened, said), ("500 out of memory", 1, []))

    def test_execute_task_recovers(self):
        fleet, view = Fleet(1), mock.MagicMock()

        async def main():
            async with recover.LiveAgent(fleet) as agent:
                return await agent_code.execute_task(agent, "task", ".", with_memory=False, memory_search=None,
                                                     view=view)

        with mock.patch.dict("os.environ", ON):
            self.assertEqual(asyncio.run(main()), "done")
        self.assertIn("Trying again (1 of 2)", view.step_out.call_args[0][0])

    def test_step_mode_recovers(self):
        with mock.patch.dict("os.environ", ON):
            out = mock.MagicMock()
            self.assertEqual(asyncio.run(step_runner._ask(Fleet(1), "step", notes=out)), "done")
        self.assertIn("Trying again", out.write.call_args[0][0])


class Defaults(unittest.TestCase):
    """Normal chat re-sends unless =0; /steps only with =1."""

    def sends(self, env, **kw):
        sent = []

        class Agent:
            async def renew(self):
                pass

        async def turn(agent, message):
            sent.append(message)
            raise RuntimeError(PARSE)

        with self.assertRaises(RuntimeError):
            asyncio.run(recover.send(Agent(), "task", turn, environ=env, say=lambda n, k: None, **kw))
        return len(sent)

    def default_of(self, call):
        seen = {}

        async def spy(*args, **kw):
            seen["on"] = kw.get("default_on", False)

        with mock.patch.object(recover, "send", spy):
            asyncio.run(call())
        return seen["on"]

    def test_default_on_retries_when_unset(self):
        self.assertEqual(self.sends({}, default_on=True), 3)

    def test_zero_turns_a_default_off(self):
        self.assertEqual(self.sends({"AGL_TOOLCALL_RECOVER": "0"}, default_on=True), 1)

    def test_normal_chat_is_on_by_default(self):
        self.assertTrue(self.default_of(
            lambda: agent_code.execute_task(object(), "t", ".", with_memory=False, memory_search=None,
                                            view=mock.MagicMock())))

    def test_steps_is_off_by_default(self):
        self.assertFalse(self.default_of(lambda: step_runner._ask(Fleet(0), "t")))
        self.assertEqual(self.sends({}), 1)
        self.assertEqual(self.sends(ON), 3)

    def test_a_failing_renew_still_shows_the_parse_error(self):
        class Agent:
            async def renew(self):
                raise OSError("renew broke")

        async def turn(agent, message):
            raise RuntimeError(PARSE)

        with self.assertRaisesRegex(RuntimeError, "parsing tool call") as caught:
            asyncio.run(recover.send(Agent(), "task", turn, environ={}, say=None))
        self.assertIsInstance(caught.exception.__cause__, OSError)


class Switches(unittest.TestCase):
    def test_the_eval_child_gets_the_switch_and_nothing_else_of_ours(self):
        env = {"AGL_TOOLCALL_RECOVER": "0", "AGL_OTHER": "1"}
        with mock.patch.dict("os.environ", env):
            child = edit_eval_trial._child_env(Path("trial"))
        self.assertEqual(child.get("AGL_TOOLCALL_RECOVER"), "0")
        self.assertNotIn("AGL_OTHER", child)



class KeepsProgress(unittest.TestCase):
    """PR 409's long refactor: each fresh agent redid finished files until the retries ran out."""

    SAVED = ('HTTP request failed with status 500: {"error":{"message":"error parsing tool call: '
             "invalid character 'W' looking for beginning of value" '","type":"api_error"}}')

    def run_task(self, writes):
        """One send where try N writes `writes[N]` (name, text), then fails; past the list it answers."""
        sent, said = [], []
        with tempfile.TemporaryDirectory() as folder:
            class Agent:
                async def renew(self):
                    pass

            async def turn(agent, message):
                sent.append(message)
                if len(sent) > len(writes):
                    return "done"
                if writes[len(sent) - 1]:
                    name, text = writes[len(sent) - 1]
                    pathlib.Path(folder, name).write_text(text, encoding="utf-8")
                raise RuntimeError(self.SAVED)

            try:
                reply = asyncio.run(recover.send(Agent(), "task", turn, environ=ON, progress=lambda: recover.snapshot(folder),
                                                 say=lambda n, limit: said.append((n, limit))))
            except RuntimeError as exc:
                reply = exc
        return reply, sent, said

    def test_the_fresh_agent_is_told_what_changed(self):
        _, sent, _ = self.run_task([("numbers_util.py", "a\nb\n"), ("text_util.py", "")])
        self.assertIn("numbers_util.py (2 lines)", sent[1])
        self.assertIn("text_util.py (empty)", sent[2])

    def test_progress_does_not_use_up_the_limit(self):
        reply, _, said = self.run_task([(f"f{n}.py", "x\n") for n in range(4)])
        self.assertEqual(reply, "done")
        self.assertEqual(said[-1], (4, recover.CEILING))

    def test_progress_still_stops_at_the_ceiling(self):
        reply, sent, _ = self.run_task([(f"f{n}.py", "x\n") for n in range(9)])
        self.assertIsInstance(reply, RuntimeError)
        self.assertEqual(len(sent), recover.CEILING + 1)

    def test_rewriting_the_same_file_or_an_empty_one_is_not_progress(self):
        for writes in ([("a.py", "x\n")] * 9, [(f"e{n}.py", "") for n in range(9)]):
            with self.subTest(first=writes[0]):
                reply, sent, _ = self.run_task(writes)
                self.assertIsInstance(reply, RuntimeError)
                self.assertLessEqual(len(sent), recover.LIMIT + 2)


class SilentTurn(unittest.TestCase):
    """A command sent to the background ended the turn with an empty reply (T7-3, T10-1, T11-3)."""

    def test_the_shell_says_so_and_asks_once(self):
        for replies, left in ((["", "all done"], False), (["", ""], True)):
            with self.subTest(replies=replies):
                prompts, printed, queue = [], [], list(replies)

                class Agent:
                    async def chat(self, prompt):
                        prompts.append(prompt)
                        text = queue.pop(0)

                        async def stream():
                            yield text

                        return stream()

                with tempfile.TemporaryDirectory() as folder:
                    asyncio.run(agent_shell._send_once(Agent(), "task", "task", "m", workspace=folder,
                                                       out=lambda text="", **_: printed.append(str(text))))
                screen = "\n".join(printed)
                self.assertEqual(prompts, ["task", agent_shell._NO_REPLY])
                self.assertIn("stopped without a reply", screen)
                self.assertEqual("Still no reply" in screen, left)


class WireToolNames(unittest.TestCase):
    def test_a_call_written_as_text_is_known_by_every_name(self):
        for name in (*capabilities.SHELL_TOOLS, "list_dir", "grep_search", "replace_file_content", "write_to_file"):
            with self.subTest(name=name):
                self.assertEqual(agent_shell.raw_tool_call_name('{"name": "%s", "arguments": {}}' % name), name)


class LineNumbers(unittest.TestCase):
    def test_the_prompt_says_they_are_not_in_the_file(self):
        self.assertIn("Line numbers shown when you view a file are not part of the file", MAIN_SYSTEM_PROMPT)

if __name__ == "__main__":
    unittest.main()
