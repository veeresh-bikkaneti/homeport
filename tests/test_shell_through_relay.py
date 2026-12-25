"""The built-in shell's chat calls go through a running Homeport's pass-through (#329)."""
import types
import unittest

from agl.app import homeport_life

SHELL = "http://localhost:11434/v1"


def ports(state, alive=True, ollama="http://127.0.0.1:11434"):
    life = types.SimpleNamespace(read_state=lambda: state, pid_alive=lambda pid: alive)
    return types.SimpleNamespace(homeport=life, config=types.SimpleNamespace(ollama_api_base=lambda: ollama))


class ShellEndpoint(unittest.TestCase):
    def test_a_running_homeport_gets_the_chat_calls(self):
        got = homeport_life.chat_endpoint(SHELL, ports=ports({"pid": 7, "pass_port": 11437}))
        self.assertEqual(got, "http://127.0.0.1:11437/v1")

    def test_stays_direct_without_a_live_pass_through(self):
        for wired in (ports(None), ports({"pid": 7, "pass_port": None}), ports({"pid": 7, "pass_port": 1}, alive=False),
                      types.SimpleNamespace()):
            with self.subTest(wired=wired):
                self.assertEqual(homeport_life.chat_endpoint(SHELL, ports=wired), SHELL)

    def test_another_model_server_is_left_alone(self):
        other = "http://localhost:1234/v1"
        got = homeport_life.chat_endpoint(other, ports=ports({"pid": 7, "pass_port": 11437}))
        self.assertEqual(got, other)


class LostPassThrough(unittest.TestCase):
    def test_says_so_once_homeport_has_stopped(self):
        sent_to = "http://127.0.0.1:11437/v1"
        running = ports({"pid": 7, "pass_port": 11437})
        self.assertEqual(homeport_life.lost_pass_through(SHELL, sent_to, ports=running), "")
        self.assertIn("type exit", homeport_life.lost_pass_through(SHELL, sent_to, ports=ports(None)))

    def test_says_nothing_for_a_shell_that_talks_directly(self):
        self.assertEqual(homeport_life.lost_pass_through(SHELL, SHELL, ports=ports(None)), "")


if __name__ == "__main__":
    unittest.main()
