"""A Homeport that cannot start says why, the skipped index names its file, and the banner tells the truth."""
import contextlib
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agl.app import agent, probe  # noqa: E402
from agl.app import homeport_life as app_life  # noqa: E402
from agl.platform import homeport_life as plat  # noqa: E402
from homeport_fakes import FakeLife  # noqa: E402


def _ensure(life):
    lines = []
    url = app_life.ensure(life, open_browser=life.opened.append, sleep=lambda _s: None, out=lines.append)
    return url, lines


class NoStart(unittest.TestCase):
    def test_a_data_folder_that_refuses_writes_means_one_line_and_no_child(self):
        life = FakeLife(state=None)
        life.cannot_start = lambda: "Homeport can't write X. Fix: Y"
        url, lines = _ensure(life)
        self.assertIsNone(url)
        self.assertEqual(lines, ["Homeport can't write X. Fix: Y"])
        self.assertEqual(life.calls, [])  # nothing started, so no orphan

    def test_a_child_that_exits_early_is_reported_with_its_reason_and_log(self):
        life, asked = FakeLife(state=None), []
        life.start_log_path = lambda: "D:/data/logs/homeport-start.log"
        life.last_reason = lambda _log: "PermissionError: refused."
        life.spawn = lambda args, log=None: asked.append(log)
        url, lines = _ensure(life)
        self.assertIsNone(url)
        self.assertEqual(asked, ["D:/data/logs/homeport-start.log"])
        self.assertEqual(lines, ["Homeport didn't come up in time: PermissionError: refused. "
                                 "Its start log is D:/data/logs/homeport-start.log"])


class Platform(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def _blocked(self, low):
        (self.tmp / "file").write_text("not a folder", encoding="utf-8")
        return plat.cannot_start(self.tmp / "file" / "logs" / "homeport-start.log", low=lambda: low)

    def test_a_writable_folder_is_no_reason(self):
        self.assertIsNone(plat.cannot_start(self.tmp / "logs" / "homeport-start.log", low=lambda: True))

    def test_low_integrity_prints_the_label_fix(self):
        with mock.patch.object(plat.sys, "prefix", "D:/elsewhere/venv"):
            line = self._blocked(True)
            self.assertIn("Low integrity", line)
            self.assertIn(f'icacls {plat._ps(sys.prefix)} /setintegritylevel "(OI)(CI)M" /T', line)
            self.assertIn(str(self.tmp / "file"), line)
            self.assertNotIn("\n", line)

    def _label_fix(self, prefix):
        with mock.patch.object(plat.sys, "prefix", str(prefix)):
            line = self._blocked(True)
        self.assertIn("fresh clone", line)
        return line.split("Fix it in PowerShell: ")[1]

    def _relabel(self, folder):
        return f'icacls {plat._ps(folder)} /setintegritylevel "(OI)(CI)M" /T'

    def test_a_venv_inside_the_repo_relabels_the_repo(self):
        self.assertEqual(self._label_fix(plat.ROOT / "venv"), self._relabel(plat.ROOT))

    def test_a_venv_outside_the_repo_is_relabelled_too(self):
        venv = plat.ROOT.parent / "elsewhere" / "venv"  # only patched in as a string; TEMP may sit inside the repo
        self.assertEqual(self._label_fix(venv), f"{self._relabel(plat.ROOT)}; {self._relabel(venv)}")

    def test_a_path_cannot_run_code_when_pasted(self):
        self.assertEqual(plat._ps("C:/a$(x)'b"), "'C:/a$(x)''b'")

    def test_otherwise_it_prints_the_ownership_fix(self):
        line = self._blocked(False)
        self.assertIn('/grant "${env:USERNAME}:(OI)(CI)F" /T', line)
        self.assertNotIn("Low integrity", line)

    def test_low_integrity_is_read_from_whoami(self):
        def run(_cmd, **_kw):
            return types.SimpleNamespace(stdout="Mandatory Label\\Low  Label  S-1-16-4096")

        self.assertTrue(plat.low_integrity(run=run, is_windows=True))
        self.assertFalse(plat.low_integrity(run=run, is_windows=False))

    def test_the_child_writes_its_errors_to_the_start_log(self):
        got, log = {}, self.tmp / "homeport-start.log"

        def popen(_cmd, **kw):
            got["stderr"] = kw["stderr"].name
            return types.SimpleNamespace(pid=7)

        self.assertEqual(plat.spawn([], popen=popen, python="py.exe", log=log), 7)
        self.assertEqual(got["stderr"], str(log))

    def test_the_reason_is_the_last_line_of_the_log(self):
        log = self.tmp / "homeport-start.log"
        log.write_text("Traceback\n  File x\nOSError: boom\n\n", encoding="utf-8")
        self.assertEqual(plat.last_reason(log), "OSError: boom")
        self.assertEqual(plat.last_reason(self.tmp / "missing.log"), "")

    def test_a_refused_state_write_leaves_a_line_on_stderr(self):
        (self.tmp / "file").write_text("x", encoding="utf-8")
        seen = io.StringIO()
        with contextlib.redirect_stderr(seen), self.assertRaises(OSError):
            plat.write_state({}, self.tmp / "file" / "homeport-state.json")
        self.assertIn("can't write its state file", seen.getvalue())


class SkippedIndex(unittest.TestCase):
    def test_the_line_names_the_index_and_the_next_step(self):
        class Ports:
            PROJECT_DIR = "D:/repo"

            def index_memory(self):
                raise RuntimeError("unable to open database file")

        lines = []
        probe.check_or_update_memory(ports=Ports(), out=lines.append)
        self.assertIn(os.path.join("D:/repo", ".memory", "index.sqlite"), lines[0])
        self.assertTrue(lines[0].endswith(probe.INDEX_NEXT))


class ReadyBanner(unittest.TestCase):
    def _banner(self, env):
        lines = []
        with mock.patch.dict(os.environ, env):
            agent._print_ready("m", "http://localhost:11434/v1", "w", out=lines.append)
        return "\n".join(lines)

    def test_by_default_it_says_it_asks_and_names_127_0_0_1(self):
        text = self._banner({"AGL_AUTONOMOUS": ""})
        self.assertIn("Agent ready, it asks before running commands", text)
        self.assertNotIn("Autonomous Agent Ready", text)
        self.assertIn("http://127.0.0.1:11434/v1", text)

    def test_autonomous_keeps_the_autonomous_wording(self):
        self.assertIn("Autonomous Agent Ready!", self._banner({"AGL_AUTONOMOUS": "1"}))


if __name__ == "__main__":
    unittest.main()
