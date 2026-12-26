"""A file:// path inside the workspace counts as that path; every other URI is still outside."""
import tempfile
import unittest
from pathlib import Path

from agl.app import agent_policy


class FileUri(unittest.TestCase):
    def test_only_a_local_file_uri_inside_the_workspace_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "ws"
            root.mkdir()
            inside = (root / "a b.py").as_uri()  # the space is percent-encoded
            self.assertTrue(agent_policy._inside(inside, [str(root)]))
            outside = [(root.parent / "x.py").as_uri(), root.as_uri() + "/%2e%2e/x.py", "file://server/share/x",
                       "file:////server/share/x", inside + "?q=1", inside + "#f", "file:a.py", "http://h/a.py"]
            for uri in outside:
                with self.subTest(uri=uri):
                    self.assertFalse(agent_policy._inside(uri, [str(root)]))


if __name__ == "__main__":
    unittest.main()
