"""Ctrl+C while the venv is being created: one plain line, exit 130, no half-made venv."""
import os
import tempfile
import types
import unittest

from agl.app import bootstrap


class CtrlCDuringVenv(unittest.TestCase):
    def test_plain_line_exit_130_and_the_half_made_venv_is_removed(self):
        with tempfile.TemporaryDirectory() as project:
            venv_dir = os.path.join(project, "venv")
            seen, said = {}, []

            def check_call(cmd, **kwargs):
                seen.update(kwargs)
                os.makedirs(venv_dir)
                raise KeyboardInterrupt

            ports = types.SimpleNamespace(process=types.SimpleNamespace(check_call=check_call), IS_WIN=True)
            with self.assertRaises(SystemExit) as stopped:
                bootstrap.create_venv(venv_dir, ports=ports, out=said.append)
            self.assertEqual(stopped.exception.code, 130)
            self.assertFalse(os.path.exists(venv_dir))
            self.assertEqual(len(said), 1)
            self.assertIn("Stopped with Ctrl+C", said[0])
            self.assertIn("run.bat", said[0])
            # the child python has its own console output, so it must not reach the screen
            self.assertIn("stdout", seen)
            self.assertIn("stderr", seen)


if __name__ == "__main__":
    unittest.main()
