"""No beginner surface ends in a raw traceback (#321): a plain message on screen, the full error in a log."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from agl.ui import crash

ROOT = Path(__file__).resolve().parent.parent


def _boom():
    raise ValueError("the widget broke")


class CrashGuard(unittest.TestCase):
    def _run(self, fn, log_dir):
        shown = io.StringIO()
        with contextlib.redirect_stderr(shown), self.assertRaises(SystemExit) as stop:
            crash.guard(fn, log_dir=log_dir)
        return stop.exception.code, shown.getvalue()

    def test_a_crash_is_a_plain_message_and_the_log_keeps_the_traceback(self):
        with tempfile.TemporaryDirectory() as folder:
            code, shown = self._run(_boom, Path(folder) / "logs")
            log = (Path(folder) / "logs" / "errors.log").read_text(encoding="utf-8")
        self.assertEqual(code, 1)
        self.assertIn("ValueError: the widget broke", shown)
        self.assertIn("--setup-doctor", shown)
        self.assertNotIn("Traceback", shown)
        self.assertIn("Traceback", log)

    def test_a_log_that_cannot_be_written_shows_the_traceback_instead_of_losing_it(self):
        with tempfile.TemporaryDirectory() as folder:
            blocker = Path(folder) / "file"
            blocker.write_text("x", encoding="utf-8")
            code, shown = self._run(_boom, blocker / "logs")
        self.assertEqual(code, 1)
        self.assertIn("Traceback", shown)

    def test_ctrl_c_is_not_a_crash(self):
        def stop():
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory() as folder:
            code, shown = self._run(stop, Path(folder))
            self.assertFalse((Path(folder) / "errors.log").exists())
        self.assertEqual(code, 130)
        self.assertNotIn("Traceback", shown)

    def test_a_clean_run_returns_its_value(self):
        self.assertEqual(crash.guard(lambda value: value, 7), 7)

    def test_every_root_shell_with_a_main_is_guarded(self):
        for path in ROOT.glob("*.py"):
            text = path.read_text(encoding="utf-8")
            if '__name__ == "__main__"' in text:
                self.assertIn("crash.guard(", text.split('__name__ == "__main__"')[1], path.name)


if __name__ == "__main__":
    unittest.main()
