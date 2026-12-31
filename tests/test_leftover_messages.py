"""Two messages that left people guessing: a model that is not installed, and a venv that stays."""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from agl.app import uninstall  # noqa: E402
from agl.core import home_chat as core  # noqa: E402
from agl.platform import home_chat_model  # noqa: E402


class NotFound(OSError):
    code = 404


class MissingModel(unittest.TestCase):
    def test_a_model_that_is_not_installed_says_what_to_change(self):
        request = {"model": "nope:1b", "messages": [{"role": "user", "content": "hi"}]}
        with mock.patch.object(home_chat_model.ollama, "chat_json", side_effect=NotFound()):
            with self.assertRaises(core.ModelError) as caught:
                home_chat_model.ollama_model_call(request, "http://127.0.0.1:11434", environ={})
        said = str(caught.exception)
        for part in ("nope:1b", "Preferred model", "LOCAL_LLM_MODEL"):
            self.assertIn(part, said)


class VenvStays(unittest.TestCase):
    def test_paths_left_to_the_cleaner_are_not_reported_as_gone(self):
        lines = []
        uninstall._report(lines.append, ["venv"], ["venv"], [], None, "project")
        said = "\n".join(lines)
        self.assertNotIn("own files are gone", said)
        self.assertIn("venv", said)
        self.assertIn("another program", said)


if __name__ == "__main__":
    unittest.main()
