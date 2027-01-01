"""No file changes in a turn whose request names nothing to work on, so the agent says what it assumes."""
import asyncio
import unittest
from pathlib import Path
from unittest import mock

import data_home  # noqa: F401
from test_write_guard import Workspace

from agl.app import agent, agent_code, turn_gate

WRITE = {"TargetFile": "a.py", "CodeContent": "x = 1\n"}
VAGUE = "make it faster"


class Gate(Workspace):
    def write(self, tool="create_file"):
        return self.refusals(tool, WRITE)


class WhichRequestsAreAnchored(Gate):
    def test_d1_every_write_in_the_turn_is_refused(self):
        self.file("index.html", "<h1>hi</h1>\n")
        with turn_gate.turn("make it faster"):
            for tool in ("create_file", "edit_file", "create_file"):
                self.assertEqual(self.write(tool), [turn_gate.REASON])

    def test_a_request_that_names_something_is_not_refused(self):
        self.file("cart.py", "def calc_total(items):\n    return sum(items)\n\n\nclass ShopCart:\n    pass\n")
        for message in ("Fix the bug in calc_total.", "totals are wrong when the cart has a duplicate item",
                        "fix `stats.py`", "write slugify.py with a slugify function", "tidy src/utils",
                        "speed up ShopCart", "speed up `sum`"):
            with self.subTest(message=message), turn_gate.turn(message):
                self.assertEqual(self.write(), [])

    def test_a_word_that_names_a_defined_function_anchors_the_request(self):
        self.file("money.py", "def total(basket):\n    return sum(basket)\n")  # the real T10 has no cart.py
        with turn_gate.turn("Bug report: totals are wrong when the cart has a duplicate item. Fix it."):
            self.assertEqual(self.write(), [])
        with turn_gate.turn(VAGUE):
            self.assertEqual(self.write(), [turn_gate.REASON])

    def test_words_that_anchor_nothing_are_refused(self):
        self.file("cart.py", "items = []\n")
        for message in ("make it faster, e.g. less work", "use JavaScript", "fix `missing_thing`", "go to 3.5x"):
            with self.subTest(message=message), turn_gate.turn(message):
                self.assertEqual(self.write(), [turn_gate.REASON])

    def test_the_next_turn_is_checked_fresh_and_nothing_is_blocked_between_turns(self):
        with turn_gate.turn(VAGUE):
            self.assertEqual(self.write(), [turn_gate.REASON])
        with turn_gate.turn("write a.py"):
            self.assertEqual(self.write(), [])
        self.assertEqual(self.write(), [])


class Reply:
    def __init__(self, text):
        self.text = text

    async def __aiter__(self):
        yield self.text


class Model:
    """A fake agent that tries one write per message. `replies` may hold an exception to raise after the write."""

    def __init__(self, test, *replies):
        self.test, self.replies, self.refused = test, list(replies), []

    async def chat(self, message):
        self.refused.append(bool(self.test.write()))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Reply(reply)

    async def renew(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


class Quiet:
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


PARSE_ERROR = RuntimeError("error parsing tool call")


class TheTurnsAreArmed(Gate):
    def run_task(self, model):
        asyncio.run(agent_code.execute_task(model, VAGUE, self.root, with_memory=False, memory_search=None,
                                            view=Quiet()))

    def test_code_agent_turn_and_its_retry_are_one_turn(self):
        model = Model(self, PARSE_ERROR, "done")
        self.run_task(model)
        self.assertEqual(model.refused, [True, True])

    def test_shell_turn_and_its_re_ask_are_one_turn(self):
        model = Model(self, '{"name": "create_file", "arguments": {}}', "done")
        steps_kw = {"out": Quiet().out, "input_fn": Quiet().input, "workspace": self.root}
        asyncio.run(agent._send_turn(model, VAGUE, "m", steps_kw, window=None, fixed=0, history=0))
        self.assertEqual(model.refused, [True, True])
        self.assertEqual(self.write(), [])


NAMES_A_FILE = "I'd speed up the loop in `index.html`. Shall I?"


class FollowUpsLeanOnTheChat(Gate):
    """Each test types into a real chat loop; `refused` says whether each message's write was blocked."""

    def code_chat(self, typed, *replies):
        model, lines = Model(self, *replies), iter([*typed, "exit"])
        asyncio.run(agent_code.chat_loop(model, self.root, False, input_fn=lambda prompt="": next(lines),
                                         memory_search=None, wiki_dir=Path(self.root) / "wiki", view=Quiet(),
                                         steps=None))
        return model.refused

    def shell_chat(self, typed, *replies):
        model, lines = Model(self, *replies), iter([*typed, "exit"])
        with mock.patch.dict("sys.modules", {"google.antigravity": mock.Mock(Agent=lambda config: model)}):
            asyncio.run(agent._run_shell("m", object(), {"left": False}, ports=mock.Mock(), out=Quiet().out,
                                         input_fn=lambda prompt="": next(lines), workspace=self.root))
        return model.refused

    def test_yes_passes_once_the_reply_named_a_file(self):
        for chat in (self.code_chat, self.shell_chat):
            with self.subTest(chat=chat.__name__):
                self.assertEqual(chat([VAGUE, "yes, do that"], NAMES_A_FILE, "Done."), [True, False])

    def test_a_follow_up_after_an_anchored_turn_passes(self):
        for chat in (self.code_chat, self.shell_chat):
            with self.subTest(chat=chat.__name__):
                self.assertEqual(chat(["fix `stats.py`", "now add tests"], "Fixed.", "Added."), [False, False])

    def test_the_chat_stays_open_after_the_reply_that_named_the_file_is_gone(self):
        self.assertEqual(self.code_chat([VAGUE, "yes, do that", "make it shorter"], NAMES_A_FILE, "Done.", "Done."),
                         [True, False, False])

    def test_yes_is_refused_when_the_reply_named_nothing(self):
        self.assertEqual(self.code_chat([VAGUE, "yes, do that"], "Which part is slow?", "Done."), [True, True])

    def test_a_new_chat_starts_blocked_again(self):
        self.assertEqual(self.code_chat(["fix `stats.py`"], "Fixed."), [False])
        self.assertEqual(self.code_chat(["now add tests"], "Added."), [True])

    def test_a_tool_call_written_as_text_does_not_unlock_its_own_re_ask_or_the_next_turn(self):
        raw = '{"name": "create_file", "arguments": {"TargetFile": "a.py"}}'
        self.assertEqual(self.shell_chat([VAGUE, "yes, do that"], raw, raw, raw, raw, raw, raw),
                         [True] * (2 * (agent.MAX_REASKS + 1)))


if __name__ == "__main__":
    unittest.main()
