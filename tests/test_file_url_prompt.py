"""A file:// address typed at the prompt, pointing inside the workspace, reaches the model as a plain name (#315 N8)."""

import os
import tempfile
import unittest
from pathlib import Path

from agl.core import paths


class TestRelativeFileUrls(unittest.TestCase):
    def setUp(self):
        self.workspace = os.path.join(tempfile.gettempdir(), "my ws")
        self.inside = Path(self.workspace, "sub", "n8.txt").as_uri()  # the space becomes %20

    def say(self, text):
        return paths.relative_file_urls(text, self.workspace)

    def test_inside_becomes_a_workspace_name_and_the_sentence_stays(self):
        name = os.path.join("sub", "n8.txt").replace("\\", "/")
        self.assertEqual(self.say(f"Add a line to {self.inside}, please."), f"Add a line to {name}, please.")
        self.assertEqual(self.say(f'Read "{self.inside}".'), f'Read "{name}".')

    def test_outside_remote_and_plain_text_are_left_as_typed(self):
        outside = Path(tempfile.gettempdir(), "other.txt").as_uri()
        for text in (f"Edit {outside}", "Edit file://server/share/a.txt", "Fetch https://example.com/a",
                     "no address here", f"Edit {Path(self.workspace).as_uri()}/../other.txt"):
            self.assertEqual(self.say(text), text)

    def test_no_workspace_changes_nothing(self):
        self.assertEqual(paths.relative_file_urls(self.inside, None), self.inside)


if __name__ == "__main__":
    unittest.main()
