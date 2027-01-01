"""No file changes in a turn whose request names nothing to work on, so the agent says what it assumes."""
import asyncio
import unittest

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


if __name__ == "__main__":
    unittest.main()
