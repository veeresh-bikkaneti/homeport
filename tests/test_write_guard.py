"""Deny rules that stop a write from emptying a file, and an edit aimed at viewer line numbers."""
import os
import tempfile
import unittest

from agl.app import agent_policy


class DenyRules:
    """Stands in for the SDK's policy module: keeps every deny rule so a test can ask what it refuses."""

    def workspace_only(self, roots):
        return []

    def deny(self, tool, when=None, name="", reason=""):
        return (tool, when, reason)


class Workspace(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.full = self.file("a.py", "one = 1\ntwo = 2\n")
        self.empty = self.file("empty.py", "")

    def file(self, name, text):
        path = os.path.join(self.root, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        return path

    def refusals(self, tool, args):
        rules = agent_policy.confinement(DenyRules(), [self.root])
        return [reason for name, when, reason in rules if name == tool and (when is None or when(args))]


class EmptyWrites(Workspace):
    def test_text_under_a_wrong_name_is_refused_and_the_right_name_given(self):
        for name in ("Content", "content", "text", "ReplacementContent"):
            for target in (self.full, os.path.join(self.root, "new.py")):
                with self.subTest(name=name, target=os.path.basename(target)):
                    reasons = self.refusals("create_file", {"TargetFile": target, name: "x = 1\n"})
                    self.assertEqual(len(reasons), 1)
                    self.assertIn("CodeContent", reasons[0])

    def test_no_text_at_all_over_a_file_with_content_is_refused(self):
        for args in ({"TargetFile": self.full}, {"TargetFile": self.full, "CodeContent": ""},
                     {"TargetFile": "a.py", "CodeContent": ""}):
            with self.subTest(args=args):
                self.assertEqual(len(self.refusals("create_file", args)), 1)

    def test_a_correct_write_and_a_new_or_already_empty_file_are_allowed(self):
        for args in ({"TargetFile": self.full, "CodeContent": "three = 3\n"},
                     {"TargetFile": os.path.join(self.root, "__init__.py"), "CodeContent": ""},
                     {"TargetFile": os.path.join(self.root, "__init__.py")},
                     {"TargetFile": self.empty, "CodeContent": ""}):
            with self.subTest(args=args):
                self.assertEqual(self.refusals("create_file", args), [])


class LineNumberPrefixes(Workspace):
    def test_a_target_copied_with_viewer_numbers_is_refused(self):
        reasons = self.refusals("edit_file", {"TargetFile": self.full, "TargetContent": "1: one = 1\n2: two = 2\n"})
        self.assertEqual(len(reasons), 1)
        self.assertIn("line number", reasons[0])

    def test_real_text_is_allowed_even_when_it_looks_numbered(self):
        numbered = self.file("steps.txt", "1: wake\n2: eat\n")
        for args in ({"TargetFile": self.full, "TargetContent": "one = 1\n"},
                     {"TargetFile": self.full, "TargetContent": "1: one = 1\ntwo = 2\n"},
                     {"TargetFile": numbered, "TargetContent": "1: wake\n2: eat\n"},
                     {"TargetFile": self.full, "TargetContent": ""}):
            with self.subTest(args=args):
                self.assertEqual(self.refusals("edit_file", args), [])


if __name__ == "__main__":
    unittest.main()
