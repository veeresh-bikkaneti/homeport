"""`/steps` reads the same workspace memory as normal chat, inside the step's window budget (#350)."""
import unittest

from agl.app import agent_code
from agl.core import steps

CHECKPOINT = "- [ ] rename the widget\n"
HIT = {"category": "doc", "title": "Widgets", "path": "docs/w.md", "start_line": 1, "end_line": 2,
       "content": "widgets are blue"}


class StepMemory(unittest.TestCase):
    def test_the_section_is_added_to_the_step_prompt(self):
        prompt = steps.step_prompt(CHECKPOINT, "rename the widget", window=8000, system_tokens=10,
                                   memory=agent_code.format_memory([HIT]))
        self.assertIn("widgets are blue", prompt)

    def test_a_section_that_does_not_fit_is_left_out_and_the_step_still_runs(self):
        prompt = steps.step_prompt(CHECKPOINT, "rename the widget", window=2000, system_tokens=10,
                                   memory="x " * 5000)
        self.assertNotIn("x x x", prompt)

    def test_with_memory_off_the_steps_get_no_searcher(self):
        search = lambda query, limit: [HIT]
        self.assertNotIn("memory", agent_code.with_step_memory({}, False, search))
        self.assertIn("widgets are blue", agent_code.with_step_memory({}, True, search)["memory"]("q"))


if __name__ == "__main__":
    unittest.main()
