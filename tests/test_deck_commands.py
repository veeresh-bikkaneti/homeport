"""--commands FILE for --deck: each line is a deck command, run in order. Ports are fakes; no sockets, no processes."""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import homeport  # noqa: E402
from test_homeport_command_wiring import _ports  # noqa: E402


class DeckCommandsFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.frames = []

    def write(self, data, name="commands.txt"):
        path = os.path.join(self._tmp.name, name)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8", "newline": ""})) as handle:
            handle.write(data)
        return path

    def run_deck(self, *flags):
        def stop(_seconds):
            raise KeyboardInterrupt

        with mock.patch.object(homeport, "_ports", return_value=_ports()):
            return homeport.main(["--deck", "--plain", *flags], out=self.frames.append, sleep=stop)

    def refused(self, argv):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            homeport.main(argv, out=self.frames.append, sleep=lambda _s: None)
        return caught.exception.code, err.getvalue()

    def test_two_commands_run_in_order_and_the_last_answer_shows(self):
        path = self.write("help\nunload\n")
        with mock.patch.object(homeport.homeport_cli, "deck_command", side_effect=[("one", None), ("two", None)]) as run:
            code = self.run_deck("--commands", path)
        self.assertEqual(code, 0)
        self.assertEqual([c.args[0] for c in run.call_args_list], ["help", "unload"])
        self.assertEqual(self.frames[0].splitlines()[-1], "two")

    def test_the_lines_run_once_and_not_again_on_the_next_refresh(self):
        path = self.write("help\n")
        ticks = []

        def sleep(_seconds):
            ticks.append(1)
            if len(ticks) == 3:
                raise KeyboardInterrupt

        with mock.patch.object(homeport.homeport_cli, "deck_command", return_value=("ok", None)) as run, \
                mock.patch.object(homeport, "_ports", return_value=_ports()):
            homeport.main(["--deck", "--plain", "--commands", path], out=self.frames.append, sleep=sleep)
        self.assertEqual(run.call_count, 1)

    def test_a_missing_file_is_refused_with_exit_2_before_the_deck_draws(self):
        code, message = self.refused(["--deck", "--commands", os.path.join(self._tmp.name, "nope.txt")])
        self.assertEqual(code, 2)
        self.assertIn("--commands: there is no file at", message)
        self.assertEqual(self.frames, [])

    def test_an_oversize_file_is_refused_with_exit_2(self):
        path = self.write("x\n" * 2001)
        code, message = self.refused(["--deck", "--commands", path])
        self.assertEqual(code, 2)
        self.assertIn("2,001 lines. The limit is 2,000.", message)
        self.assertEqual(self.frames, [])

    def test_a_binary_file_is_refused_with_exit_2(self):
        code, message = self.refused(["--deck", "--commands", self.write(b"\x00\x01\x02")])
        self.assertEqual(code, 2)
        self.assertIn("binary", message)

    def test_commands_without_deck_is_refused_with_exit_2(self):
        code, message = self.refused(["--once", "--commands", self.write("help\n")])
        self.assertEqual(code, 2)
        self.assertIn("--commands needs --deck", message)

    def test_no_closing_stop_ends_the_deck_cleanly_at_eof(self):
        path = self.write("help\n")
        with mock.patch.object(homeport.homeport_cli, "deck_command", return_value=("ok", None)) as run, \
                mock.patch.object(homeport, "_ports", return_value=_ports()):
            code = homeport.main(["--deck", "--plain", "--commands", path], out=self.frames.append, sleep=lambda _s: None)
        self.assertEqual(code, 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(len(self.frames), 1)

    def test_no_flag_behaves_as_before(self):
        with mock.patch.object(homeport, "_ports", return_value=_ports()):
            code = homeport.main(["--deck", "--plain"], out=self.frames.append,
                                 sleep=mock.Mock(side_effect=KeyboardInterrupt), commands=lambda: ["help"])
        self.assertEqual(code, 0)
        self.assertIn("Commands: switch, unload", self.frames[0].splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
