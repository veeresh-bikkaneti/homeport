"""One test per gap closed after the redesign carry-over. The browser behaviour is in tests/browser."""
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


class ContrastAndFocus(unittest.TestCase):
    def test_home_chat_reset_does_not_override_the_teal_button_text(self):
        css = read("styles/home-chat.css")
        self.assertIn(":where(.home-chat) button", css)
        self.assertNotIn("\n.home-chat button, .home-chat input {", css)

    def test_command_box_draws_a_focus_ring(self):
        self.assertRegex(read("styles/command-bar.css"), r"\.cmd:focus-within \{[^}]*outline: 3px solid var\(--focus\)")


if __name__ == "__main__":
    unittest.main()
