"""A long capability list never runs into the note after it (#331)."""
import unittest
from unittest import mock

from agl.ui import model_menu


class RowSpacing(unittest.TestCase):
    def test_a_long_capability_list_keeps_a_space_before_the_note(self):
        with mock.patch.object(model_menu, "_cap_text", return_value="vision, tools, thinking"), \
                mock.patch.object(model_menu, "_tail_text", return_value="newer than gemma2:27b"):
            line = model_menu._row_line(10, {"tag": "gemma4:26b", "size_gb": 18.7}, "x", 20, plain=True)
        self.assertIn("thinking newer than", line)


if __name__ == "__main__":
    unittest.main()
