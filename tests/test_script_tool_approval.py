"""The agent's "Run it? [y/N]" takes its answer from the --script file in a scripted run. Fakes only."""
import builtins
import io
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agl.app import agent_policy, scripted_input  # noqa: E402


def call(lines=None, **kw):
    """Ask once about `ls`, with a script reader holding `lines` (None = no --script run)."""
    shown = io.StringIO()
    scripted_input._ACTIVE["reader"] = (
        scripted_input.ScriptReader(lines, lambda *a, **k: print(*a, file=shown)) if lines is not None else None
    )
    try:
        ask = agent_policy.terminal_asker(out=lambda text="": shown.write(text + "\n"), **kw)
        return ask(SimpleNamespace(args={"CommandLine": "ls"})), shown.getvalue()
    finally:
        scripted_input._ACTIVE["reader"] = None


class ScriptedToolApproval(unittest.TestCase):
    def test_a_y_line_runs_the_command(self):
        self.assertTrue(call(["y"])[0])

    def test_an_n_line_declines_it(self):
        self.assertFalse(call(["n"])[0])

    def test_running_out_declines_it(self):
        self.assertFalse(call([])[0])

    def test_the_answer_comes_from_the_same_stream_as_the_other_lines(self):
        reader = scripted_input.ScriptReader(["y", "next line"], lambda *a, **k: None)
        scripted_input._ACTIVE["reader"] = reader
        self.addCleanup(lambda: scripted_input._ACTIVE.update(reader=None))
        ask = agent_policy.terminal_asker(out=lambda text="": None)
        self.assertTrue(ask(SimpleNamespace(args={"CommandLine": "ls"})))
        self.assertEqual(reader("You > "), "next line")

    def test_no_script_reads_input_as_it_is_at_call_time(self):
        asker = agent_policy.terminal_asker(out=lambda text="": None)  # built before input is swapped
        with mock.patch.object(builtins, "input", return_value="y") as fake:
            self.assertTrue(asker(SimpleNamespace(args={"CommandLine": "ls"})))
        fake.assert_called_once_with("Run it? [y/N] ")

    def test_an_input_fn_passed_in_still_wins(self):
        self.assertFalse(call(["y"], input_fn=lambda prompt: "n")[0])


if __name__ == "__main__":
    unittest.main()
