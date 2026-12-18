"""scripts/check_docs.py must catch a dead anchor, an em dash, and an emoji heading."""
import contextlib
import io
import runpy
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from real_tool import real_tool  # noqa: E402

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_docs.py"


def run(readme):
    """The script's own main, in this interpreter: same exit code and printed text."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "README.md").write_text(readme, encoding="utf-8")
        out = io.StringIO()
        code = 0
        with mock.patch.object(sys, "argv", [str(SCRIPT), "--root", d]), contextlib.redirect_stdout(out):
            try:
                runpy.run_path(str(SCRIPT), run_name="__main__")
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
        return types.SimpleNamespace(returncode=code, stdout=out.getvalue())


class CheckDocs(unittest.TestCase):
    def test_clean_doc_passes(self):
        self.assertEqual(run("# Title\n\nSee [it](#title).\n").returncode, 0)

    def test_dead_anchor_fails(self):
        r = run("# Title\n\nSee [it](#nope).\n")
        self.assertEqual(r.returncode, 1)
        self.assertIn("dead anchor", r.stdout)

    def test_em_dash_fails(self):
        self.assertEqual(run("# Title\n\nOne — two.\n").returncode, 1)

    def test_saying_64k_is_wanted_fails(self):
        for line in ("Coding apps want a context window of 64k.", "The agent needs a 64k window.", "It requires 64k tokens."):
            r = run(f"# Title\n\n{line}\n")
            self.assertEqual(r.returncode, 1, line)
            self.assertIn("64k", r.stdout)

    def test_the_64k_rule_covers_docs_pages_too(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "README.md").write_text("# Title\n", encoding="utf-8")
            (Path(d) / "docs").mkdir()
            (Path(d) / "docs" / "apps.md").write_text("# Apps\n\nCoding tools want a 64k context window.\n", encoding="utf-8")
            out = io.StringIO()
            with mock.patch.object(sys, "argv", [str(SCRIPT), "--root", d]), contextlib.redirect_stdout(out):
                with self.assertRaises(SystemExit) as stop:
                    runpy.run_path(str(SCRIPT), run_name="__main__")
            self.assertEqual(stop.exception.code, 1)
            self.assertIn("docs/apps.md", out.getvalue())

    def test_saying_64k_is_best_but_not_required_passes(self):
        self.assertEqual(run("# Title\n\nCoding apps do best with a 64k window, on a card that can hold it.\n").returncode, 0)

    def test_emoji_heading_fails(self):
        self.assertEqual(run("# \U0001F680 Title\n").returncode, 1)

    @real_tool
    def test_baseline_allows_a_new_heading_but_not_a_renamed_one(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-C", d, *a], check=True, capture_output=True)

            def base():
                return subprocess.run([sys.executable, str(SCRIPT), "--root", d, "--baseline", "HEAD"], capture_output=True, text=True)

            git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t")
            (Path(d) / "README.md").write_text("# Title\n", encoding="utf-8")
            git("add", "."); git("commit", "-q", "-m", "x")
            (Path(d) / "README.md").write_text("# Title\n\n## New section\n", encoding="utf-8")
            self.assertEqual(base().returncode, 0)
            (Path(d) / "README.md").write_text("# Renamed\n", encoding="utf-8")
            self.assertEqual(base().returncode, 1)


if __name__ == "__main__":
    unittest.main()
