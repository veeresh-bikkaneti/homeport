"""run.bat starts the page, not the terminal deck, so it says how to open the deck (#332)."""
import types
import unittest
from unittest import mock

from agl.app import homeport_life


class DeckHint(unittest.TestCase):
    def run_step(self, url):
        lines = []
        ports = types.SimpleNamespace(homeport=object(), open_browser=None, time=types.SimpleNamespace(sleep=None))
        args = types.SimpleNamespace(monitor=False, no_monitor=False, workspace=None)
        with mock.patch.object(homeport_life, "ensure", return_value=url):
            homeport_life.after_step_2(args, "ollama", ports=ports, out=lines.append)
        return "\n".join(lines)

    def test_says_how_to_open_the_deck_once_the_page_is_up(self):
        self.assertIn("python run.py --monitor", self.run_step("http://127.0.0.1:11436"))

    def test_says_nothing_when_homeport_did_not_come_up(self):
        self.assertEqual(self.run_step(None), "")


if __name__ == "__main__":
    unittest.main()
