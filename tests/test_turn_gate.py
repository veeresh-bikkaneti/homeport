"""The first write of a turn is refused once when the request names no file, so the agent says what it assumes."""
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


class WhichRequestsNameAFile(Gate):
    def test_a_vague_request_is_refused_once_then_allowed(self):
        for tool in ("create_file", "edit_file"):
            with self.subTest(tool=tool), turn_gate.turn(VAGUE):
                self.assertEqual(self.write(tool), [turn_gate.REASON])
                self.assertEqual(self.write(tool), [])

    def test_a_request_that_names_a_file_is_not_refused(self):
        self.file("Makefile", "all:\n")
        for message in ("fix `a.py`", "Fix a.py's rounding.", "write slugify.py with a slugify function",
                        "tidy src/utils", "update the Makefile", "add a .gitignore"):
            with self.subTest(message=message), turn_gate.turn(message):
                self.assertEqual(self.write(), [])

    def test_ordinary_punctuation_is_not_a_file_name(self):
        for message in (VAGUE + ".", "make it faster, e.g. less work", "speed up reads and/or writes", "go to 3.5x"):
            with self.subTest(message=message), turn_gate.turn(message):
                self.assertEqual(self.write(), [turn_gate.REASON])

    def test_a_new_turn_arms_again_and_nothing_is_armed_between_turns(self):
        for _ in range(2):
            with turn_gate.turn(VAGUE):
                self.assertEqual(self.write(), [turn_gate.REASON])
        with turn_gate.turn(VAGUE):
            pass  # a turn that wrote nothing leaves nothing behind for /steps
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
        self.assertEqual(model.refused, [True, False])

    def test_shell_turn_and_its_re_ask_are_one_turn(self):
        model = Model(self, '{"name": "create_file", "arguments": {}}', "done")
        steps_kw = {"out": Quiet().out, "input_fn": Quiet().input, "workspace": self.root}
        asyncio.run(agent._send_turn(model, VAGUE, "m", steps_kw, window=None, fixed=0, history=0))
        self.assertEqual(model.refused, [True, False])
        self.assertEqual(self.write(), [])


if __name__ == "__main__":
    unittest.main()
