"""agl.core.paths.is_under: one containment answer for the system-folder guard and uninstall.

The portable table runs on every OS (CI's ubuntu job too); backslashes and folded case are
normalized on every OS, so those rows need no Windows. The Windows table uses real drive
letters and Program Files names, and runs only where sys.platform is win32.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

from agl.core import paths
from agl.core.paths import from_file_url, is_under

# (label, child, root, expected). Forward slashes, backslashes, dots and case, all OS-neutral.
PORTABLE = (
    ("equal paths", "/srv/repo", "/srv/repo", True),
    ("child under root", "/srv/repo/sub/x", "/srv/repo", True),
    ("trailing separator on root", "/srv/repo/sub", "/srv/repo/", True),
    ("trailing separator on child", "/srv/repo/", "/srv/repo", True),
    ("sibling with the root as a name prefix", "/srv/repo.old/x", "/srv/repo", False),
    ("sibling with the root as a bare prefix", "/srv/repoXYZ", "/srv/repo", False),
    ("the parent is not under its child", "/srv", "/srv/repo", False),
    ("backslash-dot folder inside the root", "/srv/repo/.ai-context/x", "/srv/repo", True),
    ("backslash-dot folder is not a prefix of a sibling", "/srv/repo/.ai-context", "/srv/repo/.ai", False),
    ("dot-dot escapes the root", "/srv/repo/.ai-context/../../other", "/srv/repo", False),
    ("dot-dot that stays inside", "/srv/repo/a/../b", "/srv/repo", True),
    ("empty root is never a match", "/srv/repo", "", False),
    ("missing root is never a match", "/srv/repo", None, False),
    ("backslashes match forward slashes", "\\srv\\repo\\sub", "/srv/repo", True),
    ("mixed separators", "/srv\\repo/sub", "/srv/repo", True),
    ("backslash-dot with backslashes", r"\srv\repo\.ai-context\x", r"\srv\repo", True),
    ("case folds on every OS, as it always has", "/SRV/Repo/x", "/srv/repo", True),
    ("the filesystem root contains everything", "/srv/repo", "/", True),
    ("the filesystem root contains itself", "/", "/", True),
)

# Windows rows: drive letters, system folder names and the backslash-dot that findstr once misread.
WINDOWS = (
    ("the root itself", r"C:\Windows", r"C:\Windows", True),
    ("System32 under Windows", r"C:\Windows\System32\homeport", r"C:\Windows", True),
    ("trailing backslash on child", "C:\\Windows\\", r"C:\Windows", True),
    ("forward slashes on Windows", "c:/windows/system32", r"C:\Windows", True),
    ("Windows.old is a sibling, not inside", r"C:\Windows.old\x", r"C:\Windows", False),
    ("WindowsApps is a sibling, not inside", r"C:\WindowsApps", r"C:\Windows", False),
    ("backslash-dot folder under Windows", r"C:\Windows\.ai-context\x", r"C:\Windows", True),
    ("dot-dot out of a backslash-dot folder", r"C:\repo\.ai-context\..\..\x", r"C:\repo", False),
    ("different drive shares no path", r"D:\Windows\x", r"C:\Windows", False),
    ("Windows upper case, root lower case", r"C:\WINDOWS\X", r"c:\windows", True),
    ("Program Files (x86) is not inside Program Files", r"C:\Program Files (x86)\x",
     r"C:\Program Files", False),
    ("a user folder is not inside Windows", r"C:\Users\sam\homeport", r"C:\Windows", False),
    ("a drive root contains what is under it", r"C:\Users\sam", "C:" + chr(92), True),
    ("a drive root without its slash", r"C:\Users\sam", "C:", True),
    ("a drive root contains itself", "C:" + chr(92), "C:" + chr(92), True),
    ("another drive is not under that drive root", r"D:\x", "C:" + chr(92), False),
)


class IsUnderPortable(unittest.TestCase):
    def test_table(self):
        for label, child, root, expected in PORTABLE:
            with self.subTest(label, child=child, root=root):
                self.assertIs(is_under(child, root), expected)


@unittest.skipUnless(sys.platform == "win32", "drive letters and Windows folder names are Windows-only")
class IsUnderWindows(unittest.TestCase):
    def test_table(self):
        for label, child, root, expected in WINDOWS:
            with self.subTest(label, child=child, root=root):
                self.assertIs(is_under(child, root), expected)


class IsRealUnderTests(unittest.TestCase):
    def test_containment_and_traversal(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "ws"
            sub = root / "sub"
            sibling = Path(td) / "ws.old"
            sub.mkdir(parents=True)
            sibling.mkdir()
            self.assertTrue(paths.is_real_under(str(root), str(root)))
            self.assertTrue(paths.is_real_under(str(sub), str(root)))
            self.assertTrue(paths.is_real_under(str(sub / ".." / "sub"), str(root)))
            self.assertFalse(paths.is_real_under(str(sub / ".." / ".." / "ws.old"), str(root)))
            self.assertFalse(paths.is_real_under(str(sibling), str(root)))
            self.assertFalse(paths.is_real_under("", str(root)))
            self.assertFalse(paths.is_real_under(str(sub), ""))
            self.assertFalse(paths.is_real_under(None, str(root)))

    def test_symlink_escape_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "ws"
            outside = Path(td) / "outside"
            root.mkdir()
            outside.mkdir()
            link = root / "escape"
            try:
                os.symlink(outside, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks require privileges here")
            self.assertFalse(paths.is_real_under(str(link), str(root)))
            self.assertFalse(paths.is_real_under(str(link / "secret.txt"), str(root)))


class FromFileUrlTests(unittest.TestCase):
    def test_file_urls(self):
        self.assertEqual(from_file_url("plain/path"), "plain/path")
        self.assertEqual(from_file_url("file:///tmp/a%20b.txt"), "/tmp/a b.txt")
        self.assertEqual(from_file_url("file://localhost/C:/ws/a.txt"), "C:/ws/a.txt")
        self.assertIsNone(from_file_url("file://server/share/a.txt"))
        self.assertIsNone(from_file_url("https://example.com/a.txt"))
        self.assertIsNone(from_file_url("file:///tmp/a?q=1"))


if __name__ == "__main__":
    unittest.main()
