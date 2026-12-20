"""The root-import guard, on a tiny fake tree: one clean pass, one fail with both kinds of leak."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import check_root_imports  # noqa: E402


def fake_tree(folder, body):
    root = Path(folder)
    (root / "agl" / "app").mkdir(parents=True)
    (root / "ledger.py").write_text("", encoding="utf-8")
    (root / "agl" / "app" / "thing.py").write_text(body, encoding="utf-8")
    return root


class CheckRootImports(unittest.TestCase):
    def test_a_clean_tree_passes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = fake_tree(folder, 'import os\nimport sys\nsys.modules.get("google.antigravity")\n')
            self.assertEqual(check_root_imports.check(root), [])

    def test_a_root_import_and_a_lookup_by_name_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = fake_tree(folder, 'import sys\n\ndef f():\n    import ledger\n    return sys.modules["memory"]\n')
            self.assertEqual(check_root_imports.check(root), [
                "agl/app/thing.py:4: imports root module ledger",
                "agl/app/thing.py:5: looks up module 'memory' by name",
            ])

    def test_a_root_shell_over_its_line_cap_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = fake_tree(folder, "")
            (root / "serve.py").write_text("x = 1\n" * 121, encoding="utf-8")
            (root / "run.py").write_text("x = 1\n" * 199, encoding="utf-8")
            self.assertEqual(check_root_imports.check_shell_caps(root),
                             ["serve.py:121: root shell is 121 lines, cap 120"])

    def test_an_unlisted_root_py_file_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = fake_tree(folder, "")
            (root / "run.py").write_text("", encoding="utf-8")
            self.assertEqual(check_root_imports.check_root_files(root),
                             ["ledger.py:1: root .py file outside the Layer contract shell list"])


if __name__ == "__main__":
    unittest.main()
