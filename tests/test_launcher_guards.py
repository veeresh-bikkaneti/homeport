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


if __name__ == "__main__":
    unittest.main()
