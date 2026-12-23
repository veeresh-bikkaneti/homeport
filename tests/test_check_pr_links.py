"""A PR body must say which issue it closes, or why it closes none."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from check_pr_links import problem  # noqa: E402


class PrLinks(unittest.TestCase):
    def passes(self, body):
        self.assertIsNone(problem(body))

    def fails(self, body):
        self.assertIn("Closes #N", problem(body))

    def test_closes_line(self):
        self.passes("Before:\n\nCloses #287\n\nServes: beginners")

    def test_fixes_and_resolves(self):
        self.passes("Fixes #1")
        self.passes("resolves: #2")

    def test_several_issues(self):
        self.passes("- Closes #287\r\n- Closes #293\r\n")

    def test_no_issue_with_a_reason(self):
        self.passes("No issue: typo in a comment")

    def test_no_issue_without_a_reason(self):
        self.fails("No issue:   \nServes: nobody")

    def test_empty_body(self):
        self.fails("")
        self.fails(None)

    def test_number_inside_a_code_fence_only(self):
        self.fails("```\nCloses #12\n```")
        self.fails("~~~text\nCloses #12")

    def test_template_comment_does_not_count(self):
        self.fails("<!-- Closes #12\nNo issue: why -->")

    def test_unfilled_field(self):
        self.fails("Closes #\n\nServes:")


if __name__ == "__main__":
    unittest.main()
