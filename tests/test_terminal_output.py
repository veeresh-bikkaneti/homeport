"""Model output reaches the terminal without control characters (ESC, BEL), so a model
cannot set the clipboard (OSC 52) or clear the screen through the text it streams."""
import unittest

from agl.app import step_shell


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


if __name__ == "__main__":
    unittest.main()
