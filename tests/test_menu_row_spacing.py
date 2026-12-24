"""A long capability list never runs into the note after it (#331)."""
import unittest
from unittest import mock

from agl.ui import model_menu, newer_menu


class RowSpacing(unittest.TestCase):
    def test_a_long_capability_list_keeps_a_space_before_the_note(self):
        with mock.patch.object(model_menu, "_cap_text", return_value="vision, tools, thinking"), \
                mock.patch.object(model_menu, "_tail_text", return_value="newer than gemma2:27b"):
            line = model_menu._row_line(10, {"tag": "gemma4:26b", "size_gb": 18.7}, "x", 20, plain=True)
        self.assertIn("thinking newer than", line)


if __name__ == "__main__":
    unittest.main()


class NewerRowSpacing(unittest.TestCase):
    def test_a_newer_row_keeps_a_space_before_newer_than(self):
        row = {"tag": "gemma4:26b", "size_gb": 18.7, "replaces": ["gemma2:27b"],
               "badges": ("vision", "tools", "thinking"), "fit": "part on CPU"}
        self.assertIn("thinking newer than", newer_menu.row_line(10, row, 2))
