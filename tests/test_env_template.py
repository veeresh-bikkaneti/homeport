"""Setup copies .env.example to .env, so a model named there reads as your own choice and beats the ranking."""
import re
import unittest
from pathlib import Path

import data_home  # noqa: F401

EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


class Template(unittest.TestCase):
    def test_the_template_picks_no_model_and_keeps_the_line_setup_rewrites(self):
        values = re.findall(r"^LOCAL_LLM_MODEL=(.*)$", EXAMPLE.read_text(encoding="utf-8"), re.M)
        self.assertEqual([value.strip() for value in values], [""])


if __name__ == "__main__":
    unittest.main()
