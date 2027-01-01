"""Connect and the text-only commands must not wait on an /api/show read per installed model."""
import types
import unittest
from unittest import mock

from agl.app import homeport_actions, homeport_facts, homeport_ops


class QuickFacts(unittest.TestCase):
    def setUp(self):
        homeport_facts._KV_SEEN.clear()
        self.shown = []
        details = {n: {"name": n, "size_gb": 9.0} for n in ("a:14b", "b:20b")}
        self.ports = mock.MagicMock()
        self.ports.ollama.show = self.shown.append  # a slow Ollama: every call here is a wait
        self.ports.ollama.installed_details.return_value = details
        self.ports.ollama.loaded_models.return_value = [{"name": "a:14b"}]
        self.ports.gpu.read_gpu.return_value = {"vram_total_mb": 16000}
        host = mock.MagicMock()
        host.state.return_value = {}
        live = types.SimpleNamespace(port=11435, tracker=types.SimpleNamespace(in_flight=0))
        self.actions = homeport_ops.action_ports(self.ports, host, live)
        self.actions.rewire = lambda name: True

    def test_connect_and_help_read_no_model(self):
        for line, confirm in (("rewire pi", False), ("rewire pi", True), ("rewire opencode", False), ("help", False)):
            with self.subTest(line=line, confirm=confirm):
                homeport_actions.run(line, confirm, ports=self.actions)
                self.assertEqual(self.shown, [])

    def test_a_command_that_needs_sizes_reads_them(self):
        homeport_actions.run("switch b:20b", False, ports=self.actions)
        self.assertEqual(sorted(self.shown), ["a:14b", "b:20b"])

    def test_get_still_knows_what_is_installed(self):
        answer = homeport_actions.run("get b:20b", False, ports=self.actions)
        self.assertIn("already on this PC", answer["msg"])
        self.assertEqual(self.shown, [])


if __name__ == "__main__":
    unittest.main()
