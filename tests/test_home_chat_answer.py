"""Who answers Home Chat (D2): a model switched to on the page, then the persona's, then loaded, then the env."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agl.app import home_chat as app_chat
from agl.core import homeport_commands, switched_model
from agl.core import home_chat as core
from agl.app import homeport_actions
from agl.platform.home_chat_store import PersonaStore

FIXTURE = Path(__file__).parent / "fixtures" / "old_persona_v1"
PID = "old-helper"


class FakeModel:
    def __init__(self):
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        return "ok"


class OrderTests(unittest.TestCase):
    def test_switched_model_wins(self):
        self.assertEqual(core.answering_model("b:7b", "a:7b", "c:7b", "d:7b"), ("b:7b", "switched"))

    def test_persona_model_is_next(self):
        self.assertEqual(core.answering_model(None, "a:7b", "c:7b", "d:7b"), ("a:7b", "persona"))

    def test_loaded_model_is_next(self):
        self.assertEqual(core.answering_model(None, "", "c:7b", "d:7b"), ("c:7b", "loaded"))

    def test_env_model_is_last(self):
        self.assertEqual(core.answering_model(None, "", None, "d:7b"), ("d:7b", "env"))

    def test_nothing_gives_no_model(self):
        self.assertEqual(core.answering_model(None, "", None, ""), ("", "none"))


class SwitchedAnswersTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        shutil.copytree(FIXTURE, self.root / PID)
        self.windows = []
        self.store = PersonaStore(self.root, answer=lambda model: core.answering_model(
            switched_model.current(), model, "c:7b", "d:7b")[0])

    def tearDown(self):
        switched_model.note(None)
        self.tmp.cleanup()

    def test_switched_model_is_sent_and_sizes_the_window(self):
        switched_model.note("b:7b")
        model = FakeModel()
        app_chat.chat(self.store, model, PID, "hi", window_of=lambda m: self.windows.append(m) or 4096)
        self.assertEqual(model.requests[0]["model"], "b:7b")
        self.assertEqual(self.windows, ["b:7b"])

    def test_persona_file_is_not_rewritten_by_a_switch(self):
        switched_model.note("b:7b")
        app_chat.chat(self.store, FakeModel(), PID, "hi")
        self.assertEqual(json.loads((self.root / PID / "persona.json").read_text(encoding="utf-8"))["model"],
                         "qwen2.5:7b")

    def test_already_loaded_switch_records_the_switch(self):
        facts = {"loaded": "qwen:7b", "installed": [{"name": "qwen:7b", "fit": "gpu"}]}
        self.assertEqual(homeport_commands.decide("switch", "qwen:7b", facts)["switched"], "qwen:7b")

        class Ports:
            def facts(self):
                return facts

            def preload(self, *args):
                raise AssertionError("an already loaded model must not be loaded again")

        homeport_actions.run("switch qwen:7b", True, ports=Ports())
        self.assertEqual(switched_model.current(), "qwen:7b")


if __name__ == "__main__":
    unittest.main()
