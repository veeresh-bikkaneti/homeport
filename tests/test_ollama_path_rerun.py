"""A rerun in the window that installed Ollama must find it, though that window's PATH predates the install."""
import os
import tempfile
import types
import unittest
from unittest import mock

from agl.app import server


class RerunInTheSameWindow(unittest.TestCase):
    def test_a_running_service_still_puts_ollama_on_path_for_the_pull(self):
        with tempfile.TemporaryDirectory() as local:
            folder = os.path.join(local, "Programs", "Ollama")
            os.makedirs(folder)
            open(os.path.join(folder, "ollama.exe"), "w").close()
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": local, "PATH": local}):
                ports = types.SimpleNamespace(
                    IS_WIN=True, os=os, stage=lambda *a: None,
                    shutil=types.SimpleNamespace(which=lambda name: None if folder not in os.environ["PATH"] else name),
                    ollama=types.SimpleNamespace(check_service=lambda **k: True))
                self.assertTrue(server.check_ollama_service("http://127.0.0.1:11434", ports=ports, out=lambda *a: None))
                self.assertIn(folder, os.environ["PATH"].split(os.pathsep))


if __name__ == "__main__":
    unittest.main()
