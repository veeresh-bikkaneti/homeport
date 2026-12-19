"""Offline: no download path runs, and the screen says what was skipped."""
import os
import types
import unittest
from unittest import mock

from agl.app import homeport_actions, pick
from agl.core import homeport_commands
from agl.ui import model_menu

ON = {"HOMEPORT_OFFLINE": "1"}
CMD = "ollama pull qwen2.5:14b"


def _boom(*a, **k):
    raise AssertionError("a download or lookup ran while offline")


class Downloads(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, ON)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_menu_pull_gate_prints_the_command(self):
        ports = types.SimpleNamespace(process=types.SimpleNamespace(check_call=_boom), _plan_download=_boom)
        for interactive in (True, False):
            said = []
            self.assertIsNone(pick._pull_with_gate("qwen2.5:14b", interactive, {}, {}, ports=ports, out=said.append))
            self.assertIn(CMD, "".join(said))

    def test_a_bad_tag_gets_no_command(self):
        said = []
        self.assertIsNone(pick._pull_with_gate("x; rm -rf", True, {}, {}, ports=None, out=said.append))
        self.assertNotIn("ollama pull", "".join(said))

    def test_the_get_command_does_not_ask_to_download(self):
        answer = homeport_commands._get("qwen2.5:14b", {"plan": _boom})
        self.assertIn(CMD, answer["msg"])
        self.assertNotIn("run", answer)

    def test_the_get_action_does_not_pull(self):
        answer = homeport_actions._get("qwen2.5:14b", types.SimpleNamespace(pull=_boom), {})
        self.assertIn(CMD, answer["msg"])

    def test_download_rows_say_the_size_was_not_checked(self):
        self.assertEqual(model_menu._size_text({"size_gb": 9.0}), "size not checked (offline)")
        self.assertEqual(model_menu._size_text({"size_gb": 9.0, "installed": True}), "9.0 GB")

    def test_upgrades_search_and_library_are_skipped(self):
        ports = types.SimpleNamespace(_load_env=lambda: None, hf_search=types.SimpleNamespace(search_models=_boom),
                                      ollama_library=types.SimpleNamespace(scan=_boom))
        self.assertIsNone(pick.offer_upgrade([], {}, 0, 0, ports=ports))
        self.assertEqual(pick.hf_menu_search("coder", ports=ports), [])
        self.assertEqual(pick.get_library_rows(True, ports=ports), [])
        said = []
        self.assertEqual(pick.run_check_upgrades(ports=ports, out=said.append), 0)
        self.assertEqual(said[0], pick.OFFLINE_NOTE)
        self.assertIn("skipped", said[1])


if __name__ == "__main__":
    unittest.main()
