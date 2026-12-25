"""A fresh Ollama can take a while to answer the first time. Setup waits for it, and still gives up in the end."""
import types
import unittest

from agl.app import server


class FirstStartWait(unittest.TestCase):
    def start(self, answers_at=None):
        """Run step 2 on a fake clock. Each sleep and each unanswered ask costs time, as on a real PC."""
        clock, said = [0.0], []

        def pass_time(seconds):
            clock[0] += seconds

        def check_service(**kwargs):
            if answers_at is not None and clock[0] >= answers_at:
                return True
            pass_time(kwargs["timeout"])
            return False

        ports = types.SimpleNamespace(
            IS_WIN=False, stage=lambda *a: None, owned_ollama_pid=None, LOOPBACK_OLLAMA_HOST="127.0.0.1:11434",
            shutil=types.SimpleNamespace(which=lambda name: name),
            ollama=types.SimpleNamespace(check_service=check_service),
            process=types.SimpleNamespace(popen=lambda *a, **k: types.SimpleNamespace(pid=7), DEVNULL=-3),
            time=types.SimpleNamespace(sleep=pass_time, monotonic=lambda: clock[0]))
        up = server.check_ollama_service("http://127.0.0.1:11434", ports=ports, out=said.append)
        return up, clock[0], "\n".join(said)

    def test_a_slow_first_start_is_waited_for_with_progress(self):
        up, _, said = self.start(answers_at=30)
        self.assertTrue(up)
        self.assertIn("Still waiting for Ollama", said)
        self.assertNotIn("re-run", said)

    def test_an_ollama_that_never_answers_stops_cleanly_after_about_90_seconds(self):
        up, spent, said = self.start()
        self.assertFalse(up)
        self.assertTrue(90 <= spent <= 100, spent)  # includes the 3 s ask before the start
        self.assertIn("re-run", said)


if __name__ == "__main__":
    unittest.main()
