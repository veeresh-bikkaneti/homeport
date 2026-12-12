"""Model output reaches the terminal without control characters (ESC, BEL), so a model
cannot set the clipboard (OSC 52) or clear the screen through the text it streams."""
import unittest

from agl.app import agent_code, step_shell


class PlainTextTests(unittest.TestCase):
    def test_osc52_and_clear_screen_lose_their_escapes(self):
        text = step_shell.plain_text("hi\x1b]52;c;QQ==\x07 and \x1b[2Jdone", keep_newlines=True)
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x07", text)
        self.assertIn("hi", text)
        self.assertIn("done", text)

    def test_newline_and_tab_stay_when_asked(self):
        self.assertEqual(step_shell.plain_text("a\tb\nc", keep_newlines=True), "a\tb\nc")

    def test_newline_is_dropped_by_default(self):
        self.assertEqual(step_shell.plain_text("a\nb"), "ab")

    def test_carriage_return_is_dropped(self):
        self.assertEqual(step_shell.plain_text("a\rb", keep_newlines=True), "ab")


class CodeAgentStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_streamed_chunks_reach_the_view_without_escapes(self):
        shown = []

        class View:
            chunk = staticmethod(shown.append)
            end_answer = staticmethod(lambda: None)

        async def stream():
            yield "ok\x1b]52;c;QQ==\x07 "
            yield "\x1b[2Jdone\n"

        class Agent:
            async def chat(self, prompt):
                return stream()

        await agent_code.execute_task(Agent(), "hi", "ws", with_memory=False, memory_search=None, view=View)
        joined = "".join(shown)
        self.assertNotIn("\x1b", joined)
        self.assertNotIn("\x07", joined)
        self.assertIn("done\n", joined)


if __name__ == "__main__":
    unittest.main()
