"""The Agents card's model step shows GPU load, so it must say so."""

import unittest
from pathlib import Path

AGENTS_JS = Path(__file__).resolve().parents[1] / "agl" / "ui" / "homeport_web" / "components" / "agents.js"


class AgentsCardLabelTest(unittest.TestCase):
    def test_gpu_load_is_labelled_as_busy_not_as_model_share(self):
        text = AGENTS_JS.read_text(encoding="utf-8")
        self.assertIn("GPU busy ${gpu}%", text)
        self.assertNotIn("on the card", text)


if __name__ == "__main__":
    unittest.main()
