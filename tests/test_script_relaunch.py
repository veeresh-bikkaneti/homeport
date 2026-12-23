"""A first run with --script relaunches inside the new venv. The child reads the script, so the child's exit
code is the verdict: the parent must not fail the run over lines it never read. No real processes."""
import contextlib
import io
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import agl.app.bootstrap as bootstrap
from agl.app import scripted_input


class FirstRunWithAScript(unittest.TestCase):
    def run_first_run(self, child_code):
        """Return the parent's exit code when the relaunched child ends with `child_code`."""
        with tempfile.TemporaryDirectory() as folder:
            paths = {}
            for name, body in (("answers", "1\n"), ("script", "hi\nexit\n")):
                paths[name] = os.path.join(folder, name + ".txt")
                with open(paths[name], "w", encoding="utf-8") as handle:
                    handle.write(body)
            args = SimpleNamespace(answers=paths["answers"], script=paths["script"], transcript=None, yes=False)
            ports = SimpleNamespace(
                stage=lambda *a: None, IS_WIN=True, PROJECT_DIR="proj", VENV_DIR="proj/venv",
                VENV_PYTHON="proj/venv/Scripts/python.exe", script_path="proj/run.py",
                process=SimpleNamespace(call=lambda cmd: child_code),
            )
            code = 0
            with mock.patch.object(bootstrap.os.path, "exists", return_value=True), \
                    mock.patch.object(bootstrap, "choose_data_dir"), \
                    mock.patch.object(bootstrap, "_ensure_dependencies"), \
                    mock.patch.dict(os.environ), contextlib.redirect_stdout(io.StringIO()):
                try:
                    with scripted_input.guard():
                        scripted_input.apply(args, print)
                        bootstrap.bootstrap_venv(ports=ports, out=print, args=args)
                except SystemExit as stop:
                    code = stop.code
            return code

    def test_a_child_that_succeeded_is_a_success(self):
        self.assertEqual(self.run_first_run(0), 0)

    def test_a_child_that_failed_keeps_its_exit_code(self):
        self.assertEqual(self.run_first_run(3), 3)


if __name__ == "__main__":
    unittest.main()
