"""Boundary checks added by the hardening review: one class per finding."""
import os
import socket
import tempfile
import unittest

from agl.app import agent_policy, agent_state
from agl.core import home_chat, relay_trim
from agl.platform import homeport_server, relay_server


class BlankWriteTest(unittest.TestCase):
    def test_blank_text_does_not_replace_a_file_that_has_text(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "a.py")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("x = 1\n")
            self.assertTrue(agent_policy.would_empty([root])({"TargetFile": path, "CodeContent": " \n\n"}))
            self.assertFalse(agent_policy.would_empty([root])({"TargetFile": path, "CodeContent": "x = 2\n"}))

class ReservedLabelTest(unittest.TestCase):
    def test_a_persona_cannot_take_the_app_own_labels(self):
        for name in ("Homeport", " system ", "SYSTEM"):
            with self.assertRaises(ValueError):
                home_chat.validate_persona(name)
        self.assertEqual("Homer", home_chat.validate_persona("Homer")["name"])

class DeepBodyTest(unittest.TestCase):
    def test_the_relay_answers_400_to_a_body_nested_too_deeply(self):
        server, port = relay_server.serve(
            0, "http://127.0.0.1:9", 4096, trim=lambda body, window: (body, []), patch_show=relay_trim.patch_show,
            chat_paths=relay_trim.CHAT_PATHS, loopback_host=relay_trim.loopback_host, log=lambda line: None)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        body = b"[" * 100000 + b"]" * 100000
        head = (f"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\n\r\n").encode("ascii")
        with socket.create_connection(("127.0.0.1", port), timeout=30) as client:
            client.sendall(head + body)
            self.assertIn(b" 400 ", client.recv(200).split(b"\r\n", 1)[0])

class HostHeaderTest(unittest.TestCase):
    def test_only_a_plain_loopback_host_with_an_optional_port_passes(self):
        for good in ("localhost", "127.0.0.1:11436", "[::1]:11435", "::1", " LocalHost:80 "):
            self.assertTrue(relay_trim.loopback_host(good), good)
        for bad in ("localhost:1@example.test", "[::1]example.test", "127.0.0.1:abc", "localhost.example.test", ""):
            self.assertFalse(relay_trim.loopback_host(bad), bad)

class AutonomousWarningTest(unittest.TestCase):
    def test_the_warning_says_commands_are_not_held_to_the_project_folder(self):
        self.assertIn("outside the project folder", agent_policy.WARNING)

class ToolCallCeilingTest(unittest.TestCase):
    def test_every_sdk_config_gets_a_ceiling_on_tool_calls(self):
        seen = {}

        class Config:
            def __init__(self, **kwargs):
                seen.update(kwargs)

        Config.__module__ = agent_state.SDK_MODULE + ".stand_in"
        with tempfile.TemporaryDirectory() as root:
            agent_state.with_state(Config, lambda: root)(policies=["any"])
        self.assertEqual(agent_state.MAX_TOOL_CALLS, seen["budget_config"].max_tool_calls)


class ReservedLabelEditTest(unittest.TestCase):
    def test_look_alikes_are_refused_and_an_older_persona_can_still_be_edited(self):
        for name in ("Home\u200bport", "\uff33ystem"):
            with self.assertRaises(ValueError):
                home_chat.validate_persona(name)
        self.assertEqual("x", home_chat.validate_persona("System", "x", keeping="System")["system_prompt"])

class HeaderDeadlineTest(unittest.TestCase):
    def test_a_client_that_trickles_its_headers_is_cut_off(self):
        handler = homeport_server.make_handler(handlers={}, assets={}, token="t", loopback_host=relay_trim.loopback_host)
        handler.request_deadline = 0.5
        server, _ = homeport_server.serve(0, scan=0, handler=handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with socket.create_connection(("127.0.0.1", server.server_address[1]), timeout=10) as client:
            client.sendall(b"GET /healthz HTTP/1.1\r\nHost: 127.0.0.1\r\n")
            client.settimeout(5)
            try:
                self.assertEqual(b"", client.recv(100))
            except ConnectionError:
                pass  # reset: also closed

if __name__ == "__main__":
    unittest.main()
