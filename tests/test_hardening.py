"""Boundary checks added by the hardening review: one class per finding."""
import os
import socket
import tempfile
import unittest

from agl.app import agent_policy
from agl.core import home_chat, relay_trim
from agl.platform import relay_server


class BlankWriteTest(unittest.TestCase):
    def test_blank_text_does_not_replace_a_file_that_has_text(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "a.py")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("x = 1\n")
            self.assertTrue(agent_policy.would_empty([root])({"TargetFile": path, "CodeContent": " \n\n"}))
            self.assertFalse(agent_policy.would_empty([root])({"TargetFile": path, "CodeContent": "x = 2\n"}))

class ReservedLabelTest(unittest.TestCase):
    def test_a_persona_cannot_take_the_app_own_labels(self):
        for name in ("Homeport", " system ", "SYSTEM"):
            with self.assertRaises(ValueError):
                home_chat.validate_persona(name)
        self.assertEqual("Homer", home_chat.validate_persona("Homer")["name"])

if __name__ == "__main__":
    unittest.main()
