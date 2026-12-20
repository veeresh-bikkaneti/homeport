"""The shell's start banner says how shell commands are approved, never the old allow-all policy (RC-42)."""
import unittest

from agl.ui import agent_print


class BannerSaysAskFirstTests(unittest.TestCase):
    def _lines(self, **kw):
        lines = []
        old = agent_print._OUT
        agent_print._OUT = lines.append
        try:
            agent_print.session_header("http://127.0.0.1:11434/v1", "qwen2.5:14b", "ws", False, **kw)
        finally:
            agent_print._OUT = old
        return "\n".join(lines)

    def test_default_banner_says_shell_commands_ask_first(self):
        text = self._lines()
        self.assertIn("Shell commands  : asks first, Run it? [y/N]", text)
        self.assertNotIn("allow_all", text)

    def test_autonomous_banner_says_commands_run_without_asking(self):
        text = self._lines(autonomous=True)
        self.assertIn("run without asking (AGL_AUTONOMOUS=1)", text)
        self.assertNotIn("allow_all", text)


if __name__ == "__main__":
    unittest.main()
