"""Blackbox launcher-guard tests: the real entry points, started as real processes.

One guard now: run.py's entry (check_safe_install_dir in agl/app/bootstrap.py, path test in
agl/core/paths.py). run.bat and run.ps1 reach run.py, and setup.bat calls
`python run.py --check-install-dir` before it creates anything. So each launcher is run from a
fake system folder whose name starts with a dot (the backslash-dot shape findstr once misread)
and must print the one guard text and exit 1.

The fake folder holds run.py, its top-level imports and the agl/ package, but no
requirements.txt and no .env: if a guard ever failed open, the setup would fail on the missing
requirements file instead of downloading anything.

Every test here starts real processes; AGL_SKIP_REAL_TOOLS=1 skips the module.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WIN = sys.platform == "win32"
PY_GUARD_TEXT = "Homeport cannot set up there"
LAUNCHERS = ("run.bat", "setup.bat", "run.ps1")
# run.py's top-level imports, walked from run.py with ast (imports inside functions are lazy and skipped)
RUNTIME_MODULES = ("run", "agent_setup", "app_roots", "handoff", "probe")


def _run(args, cwd, env_extra, timeout=90):
    env = dict(os.environ)
    # pip must never reach PyPI from a test: a guard that failed open would otherwise hang on the network
    env.update({"PIP_NO_INDEX": "1", "PIP_NO_INPUT": "1"})
    env.update(env_extra)
    # the launchers print UTF-8 (chcp 65001, PYTHONUTF8); decode it that way, never by locale
    return subprocess.run(args, cwd=str(cwd), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env)


def _flat(text):
    """Collapse whitespace: PowerShell wraps its error text at the console width."""
    return " ".join(text.split())


def _copy_runtime(dest):
    """The minimal real tree run.py needs to start: its modules plus agl/, nothing else."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name in RUNTIME_MODULES:
        shutil.copy(ROOT / f"{name}.py", dest / f"{name}.py")
    shutil.copytree(ROOT / "agl", dest / "agl", ignore=shutil.ignore_patterns("__pycache__"),
                    dirs_exist_ok=True)


def _fake_system_home(tmp, env_var="WINDIR"):
    """A fake system root named with a leading dot, the tree and launchers inside System32.

    The path then holds a backslash-dot, the exact sequence findstr regex-misread.
    """
    fake_root = Path(tmp).resolve() / ".sys.root"  # resolved: the runner temp dir is an 8.3 short path
    blocked = fake_root / "System32" / "homeport"
    _copy_runtime(blocked)
    for name in LAUNCHERS:
        shutil.copy(ROOT / name, blocked / name)
    return fake_root, blocked


@unittest.skipUnless(WIN, "the launchers and the guard are Windows-only")
@real_tool
class BatGuards(unittest.TestCase):
    def test_a_refused_folder_gets_no_run_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run([sys.executable, "run.py"], blocked, {"WINDIR": str(fake_root), "HOMEPORT_NO_RUN_LOG": ""})
            self.assertIn(PY_GUARD_TEXT, proc.stdout + proc.stderr)
            self.assertFalse((blocked / "logs").exists())

    def test_run_bat_blocks_a_system_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run(["cmd", "/c", r".\run.bat"], blocked, {"WINDIR": str(fake_root), "HOMEPORT_SKIP_LABEL_CHECK": "1"})
            out = proc.stdout + proc.stderr
            self.assertIn(PY_GUARD_TEXT, out)
            self.assertEqual(proc.returncode, 1)

    def test_setup_bat_blocks_a_system_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run(["cmd", "/c", r".\setup.bat"], blocked, {"WINDIR": str(fake_root)})
            out = proc.stdout + proc.stderr
            self.assertIn(PY_GUARD_TEXT, out)
            self.assertEqual(proc.returncode, 1)

    def test_run_bat_blocks_under_program_files_x86(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run(["cmd", "/c", r".\run.bat"], blocked, {"HOMEPORT_SKIP_LABEL_CHECK": "1", "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
                                                            "ProgramFiles(x86)": str(fake_root)})
            self.assertIn(PY_GUARD_TEXT, proc.stdout + proc.stderr)

    def test_run_bat_blocks_a_case_variant_of_the_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run(["cmd", "/c", r".\run.bat"], blocked, {"WINDIR": str(fake_root).swapcase(), "HOMEPORT_SKIP_LABEL_CHECK": "1"})
            self.assertIn(PY_GUARD_TEXT, proc.stdout + proc.stderr)

    def test_a_windows_old_style_folder_is_not_blocked(self):
        # Not run through run.bat or setup.bat: an unblocked launcher would start a real setup.
        # The check itself is the proof: the same run.py flag exits 0 and prints no guard text.
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, _ = _fake_system_home(tmp)
            sibling = Path(tmp).resolve() / ".sys.root.old" / "System32" / "homeport"
            _copy_runtime(sibling)
            proc = _run([sys.executable, "run.py", "--check-install-dir"], sibling,
                        {"WINDIR": str(fake_root)})
            out = proc.stdout + proc.stderr
            self.assertNotIn(PY_GUARD_TEXT, out)
            self.assertEqual(proc.returncode, 0)


@unittest.skipUnless(WIN, "the launchers and the guard are Windows-only")
@real_tool
class PsGuard(unittest.TestCase):
    def test_run_ps1_blocks_a_system_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_root, blocked = _fake_system_home(tmp)
            proc = _run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "run.ps1"],
                        blocked, {"WINDIR": str(fake_root)})
            self.assertIn(PY_GUARD_TEXT, _flat(proc.stdout + proc.stderr))
            self.assertEqual(proc.returncode, 1)


@unittest.skipUnless(WIN, "the launchers and the guard are Windows-only")
@real_tool
class PythonEntryGuard(unittest.TestCase):
    """run.py's entry guard: fires on every run, venv or not, before any setup starts."""

    def test_run_py_blocks_a_system_folder(self):
        # WINDIR pointed at the repo's parent: this checkout is "inside" it, so the guard must
        # refuse before anything else happens (no venv, no server, no model call).
        proc = _run([sys.executable, "run.py"], ROOT, {"WINDIR": str(ROOT.parent)})
        out = proc.stdout + proc.stderr
        self.assertIn(PY_GUARD_TEXT, out)
        self.assertEqual(proc.returncode, 1)

    def test_run_py_blocks_a_system_folder_from_inside_a_venv(self):
        # The film pass saw a full server run from a system folder because the guard used to
        # live in bootstrap_venv, which run.py skips once the venv exists. A throwaway venv
        # python must be blocked the same way. The venv is built inside the repo tree: this
        # machine refuses venv creation under the Temp folder (WinError 5, measured).
        with tempfile.TemporaryDirectory(prefix=".launcher-guard-", dir=ROOT) as tmp:
            venv = Path(tmp) / "venv"
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, timeout=120,
                           capture_output=True)
            venv_python = venv / "Scripts" / "python.exe"
            proc = _run([str(venv_python), "run.py"], ROOT, {"WINDIR": str(ROOT.parent)})
            out = proc.stdout + proc.stderr
            self.assertIn(PY_GUARD_TEXT, out)
            self.assertEqual(proc.returncode, 1)


# Not a launcher guard. It sits here because this file may import subprocess, and the page can only be run by Node.
@real_tool
@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class NewChatPageTests(unittest.TestCase):
    """The real home-chat.js against a pretend server: nothing typed around New chat may reach the old chat."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        page = Path(cls.tmp.name)
        for name in ("components/home-chat.js", "ui/dom.js"):
            (page / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "agl" / "ui" / "homeport_web" / name, page / name)
        shutil.copyfile(ROOT / "tests" / "fixtures" / "home_chat_page.mjs", page / "home_chat_page.mjs")
        (page / "package.json").write_text('{"type": "module"}', encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_page(self, scenario):
        done = subprocess.run([shutil.which("node"), "home_chat_page.mjs", scenario], cwd=self.tmp.name,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_new_chat_while_a_reply_is_writing_says_to_wait(self):
        seen = self.run_page("during_reply")
        self.assertEqual(seen["note"], "Wait for this reply to finish, or press Stop.")
        self.assertEqual(seen["madeDuringReply"], 0)
        self.assertEqual(seen["noteAfter"], "")
        self.assertEqual(seen["sent"], [{"message": "old question", "chat_id": 1},
                                        {"message": "fresh start", "chat_id": 2}])

    def test_send_is_off_until_new_chat_has_returned(self):
        seen = self.run_page("slow_new_chat")
        self.assertTrue(seen["off"])
        self.assertEqual(seen["sentEarly"], [])
        self.assertEqual(seen["box"], "fresh start")
        self.assertEqual(seen["asked"], 1)
        self.assertFalse(seen["offAfter"])
        self.assertEqual(seen["sent"], [{"message": "fresh start", "chat_id": 2}])

    def test_a_failed_new_chat_keeps_the_text_and_sends_nothing(self):
        seen = self.run_page("failed_new_chat")
        self.assertEqual(seen["sent"], [])
        self.assertEqual(seen["box"], "fresh start")
        self.assertFalse(seen["sendOff"])
        self.assertEqual(seen["note"], "chat storage failed")

    def test_a_reload_that_lands_after_new_chat_does_not_bring_the_old_chat_back(self):
        seen = self.run_page("stale_reload")
        self.assertEqual(seen["sent"], [{"message": "fresh start", "chat_id": 2}])
        self.assertNotIn("old history", seen["onScreen"])

    def test_send_waits_for_the_chat_on_screen_to_load(self):
        seen = self.run_page("first_load")
        self.assertTrue(seen["off"])
        self.assertEqual(seen["sentEarly"], [])
        self.assertEqual(seen["asked"], 0)
        self.assertEqual(seen["sent"], [{"message": "too soon", "chat_id": 1}])

    def test_a_switch_while_a_reply_is_writing_names_only_the_new_model(self):
        seen = self.run_page("switch_during_reply")
        self.assertEqual(len(seen["afterOld"]), 1, seen["afterOld"])
        self.assertIn("Now using b:7b.", seen["afterOld"][0])
        self.assertEqual(seen["afterNew"], seen["afterOld"])

    def test_a_reply_that_ends_after_the_persona_changed_leaves_the_tabs_alone(self):
        self.assertEqual(self.run_page("switch_persona")["tabs"], ["Quinn's chat"])

    def test_a_new_chat_gets_its_tab_and_an_empty_page(self):
        seen = self.run_page("new_chat_tab")
        self.assertEqual(seen["tabs"], ["Old", "New chat"])
        self.assertIn("What are you working on?", seen["screen"])

    def test_send_is_off_while_a_tab_is_still_opening(self):
        seen = self.run_page("slow_tab")
        self.assertTrue(seen["off"])
        self.assertEqual(seen["sentEarly"], [])
        self.assertEqual(seen["asked"], 0)
        self.assertEqual(seen["sent"], [{"message": "for the old tab", "chat_id": 1}])

    def test_send_is_off_until_the_chat_left_after_archiving_is_on_screen(self):
        seen = self.run_page("slow_archive")
        self.assertTrue(seen["off"])
        self.assertEqual(seen["sentEarly"], [])
        self.assertEqual(seen["asked"], 0)
        self.assertEqual(seen["sent"], [{"message": "after archiving", "chat_id": 1}])

    def test_a_persona_with_no_open_chat_gets_one_before_the_first_message(self):
        seen = self.run_page("no_open_chat")
        self.assertEqual(seen["asked"], 1)
        self.assertEqual(seen["sent"], [{"message": "hello", "chat_id": 7}])


if __name__ == "__main__":
    unittest.main()
