"""The run must use the guard's temp folder, whatever HOMEPORT_HOME the shell or Windows had."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import data_home  # noqa: E402
from agl.platform.userdata import data_dir  # noqa: E402


class TheRunUsesATempDataFolder(unittest.TestCase):
    def test_data_dir_with_no_arguments_is_inside_the_guards_temp_folder(self):
        self.assertEqual(data_dir().parent, data_home.ROOT)
        self.assertEqual(data_home.ROOT.parent, Path(tempfile.gettempdir()))
        self.assertNotIn("ANTIGRAVITY_LOCAL_HOME", os.environ)

    def test_each_test_gets_its_own_folder(self):
        first = data_dir()
        self._callSetUp()
        self.assertNotEqual(data_dir(), first)


if __name__ == "__main__":
    unittest.main()
