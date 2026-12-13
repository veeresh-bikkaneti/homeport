"""Uninstall deletes only what Homeport made: never a home folder, a drive or filesystem root,
an ancestor of home, and never a whole folder outside the project. Paths are plain strings, so
the same checks run on Windows and POSIX without touching the real disk, except InRepoFolderTests,
which lists a real temporary folder."""
import ast
import os
import pathlib
import re
import tempfile
import unittest
from unittest import mock

from agl.app import uninstall
from agl.platform.homeport_log import FILE_NAME as LOG_NAME
from agl.platform.homeport_store import FILE_NAME as STORE_NAME
from agl.platform.state import LEDGER_NAME

PROJECT = "D:/code/homeport"
WIN_HOME = "C:/Users/alice"
POSIX_HOME = "/home/alice"


DATA_FOLDER = re.compile(
    r"(Path\()?(\w+\.)?data_dir\([^/]*\)\)?|(\w+\.)?(ledger_path|state_path)\([^/]*\)\.parent")


def _data_folder_entries():
    found = set()
    for path in (pathlib.Path(__file__).resolve().parents[1] / "agl").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign)
                 and isinstance(n.value, ast.Constant) for t in n.targets if isinstance(t, ast.Name)}
        for node in ast.walk(tree):
            if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                    and DATA_FOLDER.fullmatch(ast.unparse(node.left))):
                continue
            right = node.right
            found.add(right.value if isinstance(right, ast.Constant) else names[right.id])
    return found


class RefusalTests(unittest.TestCase):
    def assertRefused(self, data, home):
        self.assertIsNotNone(uninstall.data_problem(data, home), f"{data!r} should be refused")

    def assertAllowed(self, data, home):
        self.assertIsNone(uninstall.data_problem(data, home), f"{data!r} should be allowed")

    def test_home_folder_is_refused(self):
        self.assertRefused(WIN_HOME, WIN_HOME)
        self.assertRefused(POSIX_HOME, POSIX_HOME)

    def test_a_network_share_root_is_refused(self):
        for data in ("//server/share", "\\\\server\\share\\", "//server"):
            self.assertRefused(data, WIN_HOME)
        self.assertAllowed("//server/share/homeport", WIN_HOME)

    def test_drive_root_is_refused(self):
        for data in ("C:/", "C:\\", "C:"):
            with self.subTest(data=data):
                self.assertRefused(data, WIN_HOME)

    def test_filesystem_root_is_refused(self):
        self.assertRefused("/", POSIX_HOME)

    def test_ancestor_of_home_is_refused(self):
        self.assertRefused("C:/Users", WIN_HOME)
        self.assertRefused("C:\\Users", WIN_HOME)
        self.assertRefused("/home", POSIX_HOME)

    def test_folder_inside_home_is_allowed(self):
        self.assertAllowed("C:/Users/alice/AppData/Roaming/Homeport", WIN_HOME)
        self.assertAllowed("/home/alice/.homeport", POSIX_HOME)

    def test_folder_on_another_drive_is_allowed(self):
        self.assertAllowed("D:/homeport-data", WIN_HOME)

    def test_name_prefix_sibling_of_home_is_allowed(self):
        self.assertAllowed("C:/Users/alice2", WIN_HOME)


class KnownFilesOnlyTests(unittest.TestCase):
    def test_folder_outside_project_is_kept_and_only_known_files_go(self):
        data = "C:/Users/alice/AppData/Roaming/Homeport"
        targets = uninstall.uninstall_targets(PROJECT, data_dir=data)
        self.assertNotIn(data, targets)
        for name in (LEDGER_NAME, LOG_NAME, STORE_NAME):
            self.assertIn(os.path.join(data, name), targets)

    def test_posix_folder_outside_project_is_kept(self):
        data = "/srv/homeport-data"
        targets = uninstall.uninstall_targets("/srv/code/homeport", data_dir=data)
        self.assertNotIn(data, targets)
        self.assertIn(os.path.join(data, LEDGER_NAME), targets)

    def test_folder_inside_project_is_still_removed_whole(self):
        root = os.path.abspath(PROJECT)  # uninstall resolves the project dir; on POSIX "D:/..." is a relative name
        data = os.path.join(root, "data")
        self.assertIn(data, uninstall.uninstall_targets(root, data_dir=data))


class InRepoFolderTests(unittest.TestCase):
    """A data folder inside the repo goes whole only when it holds nothing but Homeport's own files."""

    def _targets(self, names):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "repo")
            data = os.path.join(root, "agl")
            os.makedirs(data)
            for name in names:
                with open(os.path.join(data, name), "w", encoding="utf-8") as handle:
                    handle.write("x")
            return data, uninstall.uninstall_targets(root, data_dir=data)

    def test_a_folder_holding_other_files_is_kept_and_only_known_files_go(self):
        data, targets = self._targets([LEDGER_NAME, "run.py"])
        self.assertNotIn(data, targets)
        self.assertIn(os.path.join(data, LEDGER_NAME), targets)

    def test_a_folder_holding_only_homeport_files_goes_whole(self):
        data, targets = self._targets([LEDGER_NAME, STORE_NAME])
        self.assertIn(data, targets)

class DataFileNamesTests(unittest.TestCase):
    def test_names_match_the_platform_writers(self):
        self.assertEqual(uninstall.DATA_FILE_NAMES, (LEDGER_NAME, LOG_NAME, STORE_NAME))


class DataFolderWritersTests(unittest.TestCase):
    """DATA_FILE_NAMES is hand-kept, and newer writers never reached it. This reads agl/ for
    `<data folder> / name` and fails when a name is neither removed nor recorded below.
    It cannot see a writer that is handed the folder as a parameter."""

    # Homeport writes these and uninstall leaves them. The set only shrinks; adding one needs the
    # owner's yes in review. Recorded 2026-12-13, review by 2027-01-15 (docs/TECH_DEBT.md).
    LEFT_BEHIND = {
        "personas",  # chats and facts: delete or keep is an open decision (ADR-001)
        "cache",  # Hugging Face search answers
        "logs",  # the background Homeport's start log
        "homeport-state.json",  # `stop` removes it; a crash leaves it
    }

    def test_every_data_folder_entry_is_removed_or_recorded(self):
        written = _data_folder_entries()
        unknown = written - set(uninstall.DATA_FILE_NAMES) - self.LEFT_BEHIND
        self.assertEqual(unknown, set(), "add it to DATA_FILE_NAMES in agl/app/uninstall.py")
        self.assertEqual(self.LEFT_BEHIND - written, set(), "no longer written: drop it here")


class RunRefusalTests(unittest.TestCase):
    def test_refused_folder_stops_before_any_removal_even_with_yes(self):
        lines, removed = [], []
        with mock.patch.object(uninstall, "_remove", side_effect=removed.append):
            code = uninstall.run_uninstall(project_dir=PROJECT, data_dir="/", yes=True,
                                           home=POSIX_HOME, out=lines.append)
        self.assertEqual(code, 1)
        self.assertEqual(removed, [])
        self.assertIn("Nothing was removed", "\n".join(lines))

    def test_kept_folder_is_named_in_the_output(self):
        data = "D:/homeport-data"
        lines = []
        with mock.patch.object(uninstall, "_remove", side_effect=lambda path: None):
            uninstall.run_uninstall(project_dir=PROJECT, data_dir=data, yes=True,
                                    home=WIN_HOME, out=lines.append,
                                    stop_server=lambda: None, remove_startup=lambda: None)
        joined = "\n".join(lines)
        self.assertIn(f"Kept: the data folder {data}", joined)
        self.assertNotIn(f"  {data}\n", joined + "\n")


if __name__ == "__main__":
    unittest.main()
