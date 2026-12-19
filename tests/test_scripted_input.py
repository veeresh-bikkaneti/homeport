"""--answers FILE: each question takes the next line of the file, running out stops the run, and input() is put back."""
import builtins
import io
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agl.app import scripted_input  # noqa: E402
from agl.app import server as agl_server  # noqa: E402
from agl.core import pull_gate  # noqa: E402
from agl.ui import menu_cursor  # noqa: E402

REAL_INPUT = builtins.input


def run_args(path, yes=False):
    return types.SimpleNamespace(answers=path, yes=yes)


class AnswersFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name
        self.logged = []

    def write(self, name, data):
        path = os.path.join(self.dir, name)
        mode = "wb" if isinstance(data, bytes) else "w"
        with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8", "newline": ""})) as handle:
            handle.write(data)
        return path

    def out(self, line):
        self.logged.append(line)

    def tearDown(self):
        self.assertIs(builtins.input, REAL_INPUT, "builtins.input must be the real one after every test")


class Reader(AnswersFile):
    def test_answers_are_used_in_order_and_echoed_with_their_prompt(self):
        path = self.write("a.txt", "y\n2\n\n")
        with scripted_input.session(run_args(path), self.out):
            self.assertEqual(builtins.input("Download it now? [y/N] "), "y")
            self.assertEqual(builtins.input("Pick 1-5: "), "2")
            self.assertEqual(builtins.input("Enter to go: "), "")
        self.assertEqual(self.logged, ["Download it now? [y/N] y", "Pick 1-5: 2", "Enter to go: "])

    def test_crlf_and_a_utf8_bom_are_handled(self):
        path = self.write("crlf.txt", b"\xef\xbb\xbfone\r\ntwo\r\n")
        self.assertEqual(scripted_input.load_lines(path, "--answers"), ["one", "two"])

    def test_running_out_stops_with_exit_3_and_is_never_a_yes(self):
        path = self.write("empty.txt", "")
        with self.assertRaises(SystemExit) as stop:
            with scripted_input.session(run_args(path), self.out):
                builtins.input("  Download it now? [y/N] ")
        self.assertEqual(stop.exception.code, 3)
        self.assertIn("answers file ran out at: Download it now? [y/N]", self.logged[-1])

    def test_a_token_line_is_echoed_masked_but_still_answers(self):
        path = self.write("tok.txt", "HF_TOKEN=hf_abc123secret\nBearer xyz789\n")
        with scripted_input.session(run_args(path), self.out):
            self.assertEqual(builtins.input("Token: "), "HF_TOKEN=hf_abc123secret")
            self.assertEqual(builtins.input("Auth: "), "Bearer xyz789")
        joined = "\n".join(self.logged)
        self.assertNotIn("hf_abc123secret", joined)
        self.assertNotIn("xyz789", joined)


class Refusals(AnswersFile):
    def assertRefused(self, path):
        with self.assertRaises(SystemExit) as refused, mock.patch.object(sys, "stderr", io.StringIO()):
            with scripted_input.session(run_args(path), self.out):
                self.fail("no answer may be read from a refused file")
        self.assertEqual(refused.exception.code, 2)
        self.assertIs(builtins.input, REAL_INPUT)

    def test_a_missing_file_is_refused(self):
        self.assertRefused(os.path.join(self.dir, "nope.txt"))

    def test_a_folder_is_refused(self):
        self.assertRefused(self.dir)

    def test_a_binary_file_is_refused(self):
        self.assertRefused(self.write("bin.dat", b"y\x00\x01\n"))

    def test_a_file_that_is_not_utf8_is_refused(self):
        self.assertRefused(self.write("latin.txt", b"caf\xe9\n"))

    def test_a_file_over_one_megabyte_is_refused(self):
        self.assertRefused(self.write("big.txt", b"y\n" * 500_001))

    def test_a_file_over_2000_lines_is_refused(self):
        self.assertRefused(self.write("long.txt", "y\n" * 2001))

    def test_exactly_2000_lines_is_fine(self):
        path = self.write("ok.txt", "y\n" * 2000)
        self.assertEqual(len(scripted_input.load_lines(path, "--answers")), 2000)

    def test_refusal_message_is_plain_words(self):
        with self.assertRaises(scripted_input.ScriptFileError) as err:
            scripted_input.load_lines(os.path.join(self.dir, "nope.txt"), "--answers")
        self.assertIn("--answers: there is no file at", str(err.exception))

    def test_yes_with_answers_is_an_error(self):
        path = self.write("a.txt", "y\n")
        with self.assertRaises(SystemExit) as err, mock.patch.object(sys, "stderr", io.StringIO()):
            with scripted_input.session(run_args(path, yes=True), self.out):
                self.fail("must not start")
        self.assertEqual(err.exception.code, 2)


class Wiring(AnswersFile):
    def test_no_flag_changes_nothing(self):
        before = builtins.input
        with scripted_input.session(types.SimpleNamespace(answers=None, yes=False), self.out):
            self.assertIs(builtins.input, before)
        self.assertEqual(self.logged, [])

    def test_builtins_input_is_restored_after_an_error_inside_the_run(self):
        path = self.write("a.txt", "y\n")
        with self.assertRaises(RuntimeError):
            with scripted_input.session(run_args(path), self.out):
                raise RuntimeError("boom")

    def test_setup_backend_is_interactive_with_answers_and_no_terminal(self):
        ports = self.setup_ports()
        args = types.SimpleNamespace(yes=False, answers="a.txt")
        with mock.patch.object(agl_server, "detect_backend", return_value="ollama"), \
                mock.patch.object(agl_server, "check_ollama_service", return_value=True), \
                mock.patch.object(agl_server.homeport_life, "after_step_2"):
            agl_server.setup_backend(args, ports=ports, out=lambda line: None)
        self.assertFalse(ports._SETUP_ONLY)

    def test_setup_backend_is_not_interactive_without_answers_and_no_terminal(self):
        ports = self.setup_ports()
        args = types.SimpleNamespace(yes=False, answers=None)
        with mock.patch.object(agl_server, "detect_backend", return_value="ollama"), \
                mock.patch.object(agl_server, "check_ollama_service", return_value=True), \
                mock.patch.object(agl_server.homeport_life, "after_step_2"):
            agl_server.setup_backend(args, ports=ports, out=lambda line: None)
        self.assertTrue(ports._SETUP_ONLY)

    def setup_ports(self):
        return types.SimpleNamespace(
            config=types.SimpleNamespace(llm_base_url=lambda: "http://127.0.0.1:11434/v1"),
            sys=types.SimpleNamespace(stdin=None, stdout=None), _SETUP_ONLY=False,
            os=types.SimpleNamespace(environ={}), stage=lambda *a: None)

    def test_a_download_prompt_answered_y_is_a_yes_and_anything_else_is_not(self):
        plan = {"tag": "demo:1b", "size_gb": 1.0, "free_disk_gb": 100, "disk_total_gb": 200}
        for reply, expected in (("y", "yes"), ("n", "no"), ("maybe", "no")):
            path = self.write(f"dl-{reply}.txt", reply + "\n")
            with mock.patch.object(pull_gate, "check_disk", return_value=(True, 50.0)), \
                    scripted_input.session(run_args(path), self.out):
                got = pull_gate.ask_pull(plan, True, out=lambda line: None)
            self.assertEqual(got, expected, reply)

    def test_a_menu_falls_back_to_typed_mode_while_the_reader_is_installed(self):
        keys = types.SimpleNamespace(available=lambda: "keys")
        self.assertEqual(menu_cursor.wants_keys(keys, None), "keys")
        path = self.write("a.txt", "1\n")
        with scripted_input.session(run_args(path), self.out):
            self.assertIsNone(menu_cursor.wants_keys(keys, None))
