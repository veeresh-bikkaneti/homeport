"""Home Chat goes through Homeport's own pass-through, so its requests reach the Timeline (#329)."""
import unittest

from agl.platform import home_chat_model

OLLAMA = "http://127.0.0.1:11434"


class ThroughPassThrough(unittest.TestCase):
    def test_uses_this_processs_pass_through(self):
        base = home_chat_model.through_relay(OLLAMA, {"pid": 7, "pass_port": 11500}, pid=7)
        self.assertEqual(base, "http://127.0.0.1:11500")

    def test_stays_direct_without_a_pass_through_of_its_own(self):
        for state in (None, {}, {"pid": 7, "pass_port": None}, {"pid": 8, "pass_port": 11500}):
            with self.subTest(state=state):
                self.assertEqual(home_chat_model.through_relay(OLLAMA, state, pid=7), OLLAMA)

    def test_a_remote_model_server_is_never_hidden_behind_the_pass_through(self):
        remote = "http://models.example.com:11434"
        self.assertEqual(home_chat_model.through_relay(remote, {"pid": 7, "pass_port": 11500}, pid=7), remote)


if __name__ == "__main__":
    unittest.main()
