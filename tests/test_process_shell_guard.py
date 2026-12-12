"""agl/platform/process.py refuses shell= for every command, so a string command never reaches a shell.
The guard raises before subprocess is called, so no process starts here."""
import unittest

from agl.platform import process


class NoShellTests(unittest.TestCase):
    def test_shell_true_is_refused_by_every_entry_point(self):
        for name in ("check_call", "call", "check_output", "popen", "run"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    getattr(process, name)(["echo", "hi"], shell=True)

    def test_shell_false_is_refused_too(self):
        with self.assertRaises(ValueError):
            process.run(["echo", "hi"], shell=False)


if __name__ == "__main__":
    unittest.main()
