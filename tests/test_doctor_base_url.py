"""doctor checks the same server the shell talks to: LOCAL_LLM_BASE_URL when it is set."""
import os
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agl.app import doctor  # noqa: E402


def _checked(environ):
    asked = []
    ports = types.SimpleNamespace(
        sys=types.SimpleNamespace(version="3.12.3", prefix="/v", base_prefix="/x", platform="win32"),
        ollama=types.SimpleNamespace(check_service=lambda base, timeout=3: asked.append(base) or False),
        config=types.SimpleNamespace(ollama_api_base=lambda: "http://127.0.0.1:11434"))
    with mock.patch.dict(os.environ, environ, clear=True):
        doctor.run_doctor(ports=ports, out=lambda line: None)
    return asked


class DoctorBaseUrl(unittest.TestCase):
    def test_the_shell_setting_wins(self):
        self.assertEqual(_checked({"LOCAL_LLM_BASE_URL": "http://127.0.0.1:12000/v1/"}), ["http://127.0.0.1:12000"])

    def test_without_it_the_usual_address_is_checked(self):
        self.assertEqual(_checked({}), ["http://127.0.0.1:11434"])


if __name__ == "__main__":
    unittest.main()
