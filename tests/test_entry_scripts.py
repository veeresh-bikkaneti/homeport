"""The Windows entry files say what to try next and pause only on a double-click (#321)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from real_tool import real_tool

ROOT = Path(__file__).resolve().parent.parent


def text(name, root=ROOT):
    return (root / name).read_text(encoding="utf-8")


def _bat_env(extra=None):
    env = dict(os.environ, HOMEPORT_SKIP_LABEL_CHECK="1")
    path_key = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[path_key] = f"{Path(sys.executable).parent};{env.get(path_key, '')}"
    if extra:
        env.update(extra)
    return env


class AFailedStepCanBeRead(unittest.TestCase):
    def test_run_bat_names_the_next_step_and_waits(self):
        end = text("run.bat").split("\n:end\n")[1]
        self.assertIn("Homeport exited with code %RC%.", end)
        self.assertIn("--setup-doctor", end)
        self.assertIn("cmdcmdline", end)
        self.assertIn("\npause\n", end)

    def test_setup_bat_stops_at_each_failed_step_instead_of_saying_complete(self):
        source = text("setup.bat")
        self.assertEqual(source.count("goto :failed"), 3)
        failed = source.split("\n:failed\n")[1]
        self.assertIn("cmdcmdline", failed)
        self.assertIn("\npause\n", failed)

    def test_run_ps1_sends_every_python_exit_through_the_hint_without_pausing(self):
        source = text("run.ps1")
        self.assertEqual(source.count("Stop-WithHint $LASTEXITCODE"), 2)
        self.assertNotIn("\n    exit $LASTEXITCODE", source)
        self.assertNotIn("\nexit $LASTEXITCODE", source)
        self.assertNotIn("Read-Host", source)
        self.assertIn("Homeport exited with code $code.", source)


@unittest.skipUnless(os.name == "nt", "Windows entry scripts")
@real_tool
class EntryScriptsBehavior(unittest.TestCase):
    def _stage(self, tmp, script_name, py_body="import sys; sys.exit(2)"):
        root = Path(tmp)
        shutil.copy(ROOT / script_name, root / script_name)
        (root / "run.py").write_text(py_body, encoding="utf-8")
        return root

    def test_run_bat_does_not_pause_or_hint_when_typed_in_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "run.bat")
            proc = subprocess.run(
                ["cmd"],
                cwd=root,
                env=_bat_env(),
                input=f'"{root / "run.bat"}"\r\necho RC=%ERRORLEVEL%\r\nexit\r\n',
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = proc.stdout + proc.stderr
            self.assertNotIn("Homeport exited with code", out)
            self.assertNotIn("Press any key to continue", out)
            self.assertIn("RC=2", out)

    def test_setup_bat_does_not_pause_or_hint_when_typed_in_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "setup.bat", "import sys; sys.exit(1)")
            proc = subprocess.run(
                ["cmd"],
                cwd=root,
                env=_bat_env(),
                input=f'"{root / "setup.bat"}"\r\necho RC=%ERRORLEVEL%\r\nexit\r\n',
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = proc.stdout + proc.stderr
            self.assertNotIn("Setup did not finish", out)
            self.assertNotIn("Press any key to continue", out)
            self.assertIn("RC=1", out)

    def test_run_bat_does_not_pause_or_hint_from_powershell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "run.bat")
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", r".\run.bat; exit $LASTEXITCODE"],
                cwd=root,
                env=_bat_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Homeport exited with code", out)
            self.assertNotIn("Press any key to continue", out)

    def test_run_bat_does_not_pause_or_hint_from_subprocess_cmd_c(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "run.bat")
            proc = subprocess.run(
                ["cmd", "/c", r".\run.bat"],
                cwd=root,
                env=_bat_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("Homeport exited with code", out)
            self.assertNotIn("Press any key to continue", out)

    def test_setup_bat_does_not_pause_or_hint_from_powershell_or_cmd_c(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "setup.bat", "import sys; sys.exit(1)")
            for cmd in (
                ["powershell", "-NoProfile", "-Command", r".\setup.bat"],
                ["cmd", "/c", r".\setup.bat"],
            ):
                with self.subTest(cmd=cmd[0]):
                    proc = subprocess.run(
                        cmd,
                        cwd=root,
                        env=_bat_env(),
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    out = proc.stdout + proc.stderr
                    self.assertEqual(proc.returncode, 1)
                    self.assertNotIn("Setup did not finish", out)
                    self.assertNotIn("Press any key to continue", out)

    def test_run_bat_double_click_shows_code_and_doctor_tip_only_when_not_doctor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "run.bat")
            bat = root / "run.bat"
            normal = subprocess.run(
                f'cmd.exe /c ""{bat}" "',
                cwd=root,
                env=_bat_env(),
                input="\r\n",
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(normal.returncode, 2)
            self.assertIn("Homeport exited with code 2. Next:", normal.stdout)
            self.assertIn("--setup-doctor", normal.stdout)
            self.assertIn("Press any key to continue", normal.stdout)

            doctor = subprocess.run(
                f'cmd.exe /c ""{bat}" " --setup-doctor',
                cwd=root,
                env=_bat_env(),
                input="\r\n",
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(doctor.returncode, 2)
            self.assertIn("Homeport exited with code 2.", doctor.stdout)
            self.assertNotIn("--setup-doctor", doctor.stdout)
            self.assertIn("Press any key to continue", doctor.stdout)

    def test_setup_bat_double_click_shows_hint_and_pauses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "setup.bat", "import sys; sys.exit(1)")
            bat = root / "setup.bat"
            proc = subprocess.run(
                f'cmd.exe /c ""{bat}" "',
                cwd=root,
                env=_bat_env(),
                input="\r\n",
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("Setup did not finish.", proc.stdout)
            self.assertIn("Press any key to continue", proc.stdout)

    def test_run_ps1_shows_code_and_drops_doctor_tip_after_setup_doctor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._stage(tmp, "run.ps1")
            normal = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "run.ps1")],
                cwd=root,
                env=_bat_env(),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(normal.returncode, 2)
            self.assertIn("Homeport exited with code 2. Next:", normal.stdout)
            self.assertIn("--setup-doctor", normal.stdout)

            doctor = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(root / "run.ps1"), "--setup-doctor"],
                cwd=root,
                env=_bat_env(),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(doctor.returncode, 2)
            self.assertIn("Homeport exited with code 2.", doctor.stdout)
            self.assertNotIn("--setup-doctor", doctor.stdout)


if __name__ == "__main__":
    unittest.main()
