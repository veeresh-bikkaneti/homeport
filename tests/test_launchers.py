"""run.bat must switch the console to UTF-8 before anything prints, so emojis render in plain cmd.exe."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from real_tool import real_tool  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@unittest.skipUnless(os.name == "nt", "run.bat is Windows only")
class RunBat(unittest.TestCase):
    @real_tool
    def test_header_switches_to_utf8_before_anything_runs(self):
        # Run the real header of run.bat (everything before the first REM step), then probe the result.
        lines = (ROOT / "run.bat").read_text(encoding="utf-8").splitlines()
        header = lines[: next(i for i, l in enumerate(lines) if l.startswith("REM 1."))]
        with tempfile.TemporaryDirectory() as d:
            probe = Path(d) / "probe.bat"
            probe.write_text("\r\n".join(header + ["chcp", "echo PYTHONUTF8=%PYTHONUTF8%", ""]), encoding="ascii")
            env = {k: v for k, v in os.environ.items() if k != "PYTHONUTF8"}
            out = subprocess.run(["cmd", "/c", str(probe)], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=60).stdout
        self.assertIn("65001", out)
        self.assertIn("PYTHONUTF8=1", out)

    def test_bat_files_are_forced_to_crlf(self):
        self.assertIn("*.bat text eol=crlf", (ROOT / ".gitattributes").read_text())

    def test_label_fix_text_is_in_run_bat(self):
        text = (ROOT / "run.bat").read_text(encoding="utf-8")
        self.assertIn('icacls "%~dp0."', text)
        self.assertIn("Mandatory Label\\Low Mandatory Level", text)
        self.assertIn("Fix it now? [y/N]", text)
        self.assertIn("HOMEPORT_SKIP_LABEL_CHECK", text)
        self.assertIn('/setintegritylevel "(OI)(CI)M" /T /Q', text)
        self.assertIn("--yes", text)
        self.assertIn("low-trust", text)
        self.assertIn("normal PowerShell", text)
        # the label check has to run before the venv Python is used
        self.assertLess(text.index("Mandatory Label\\Low Mandatory Level"), text.index("venv\\Scripts\\python.exe"))

    def _label_probe(self, *, args=(), answer=b"", low_terminal=False, medium_folder=False):
        """Run run.bat's label block in a temp folder with stub icacls and whoami on PATH.

        The stubs only print a label and write a flag file when asked to relabel. No real folder label changes.
        Returns (exit code, output, whether the stub was asked to relabel).
        """
        with tempfile.TemporaryDirectory() as d:
            root, bin_dir = Path(d, "repo"), Path(d, "bin")
            root.mkdir()
            bin_dir.mkdir()
            shutil.copy(ROOT / "run.bat", root / "run.bat")
            (bin_dir / "icacls.bat").write_text(
                "@echo off\r\n"
                'if "%~2"=="/setintegritylevel" goto :relabel\r\n'
                "if defined FAKE_MEDIUM_FOLDER echo Mandatory Label\\Medium Mandatory Level:(OI)(CI)(NW)\r\n"
                'if not defined FAKE_MEDIUM_FOLDER if not exist "%FAKE_FLAG%" echo Mandatory Label\\Low Mandatory Level:(OI)(CI)(NW)\r\n'
                'if not defined FAKE_MEDIUM_FOLDER if exist "%FAKE_FLAG%" echo Mandatory Label\\Medium Mandatory Level:(OI)(CI)(NW)\r\n'
                "exit /b 0\r\n"
                ":relabel\r\n"
                'echo relabelled>"%FAKE_FLAG%"\r\n'
                "exit /b 0\r\n", encoding="ascii")
            (bin_dir / "whoami.bat").write_text(
                "@echo off\r\n"
                "if defined FAKE_LOW_TERMINAL echo Mandatory Label\\Low Mandatory Level\r\n"
                "if not defined FAKE_LOW_TERMINAL echo Mandatory Label\\Medium Mandatory Level\r\n"
                "exit /b 0\r\n", encoding="ascii")
            flag = Path(d, "relabelled.flag")
            env = dict(os.environ, FAKE_FLAG=str(flag))
            # Windows keeps one PATH whatever its case ("Path" here); set that key, or a second "PATH" is ignored.
            path_key = next((k for k in env if k.upper() == "PATH"), "PATH")
            env[path_key] = f"{bin_dir};{env.get(path_key, '')}"
            env.pop("FAKE_LOW_TERMINAL", None)
            env.pop("FAKE_MEDIUM_FOLDER", None)
            if low_terminal:
                env["FAKE_LOW_TERMINAL"] = "1"
            if medium_folder:
                env["FAKE_MEDIUM_FOLDER"] = "1"
            # run.bat goes on to the venv or system Python after the label block; in this temp folder that
            # fails at once (no run.py), which is fine: the tests read the output before that point.
            proc = subprocess.run(["cmd", "/c", str(root / "run.bat"), *args], cwd=root, env=env, input=answer,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
            return proc.returncode, proc.stdout.decode("utf-8", "replace"), flag.exists()

    @real_tool
    def test_low_folder_is_fixed_when_the_user_types_y(self):
        code, out, relabelled = self._label_probe(answer=b"y\r\n")
        self.assertTrue(relabelled, out)
        self.assertIn("Fix it now? [y/N]", out)
        self.assertIn("Folder relabelled to Medium", out)

    @real_tool
    def test_enter_or_a_closed_input_does_not_relabel(self):
        # set /p gives the same result for Enter and for end of input, so neither may relabel.
        for answer in (b"\r\n", b""):
            code, out, relabelled = self._label_probe(answer=answer)
            self.assertFalse(relabelled, answer)
            self.assertEqual(code, 1)
            self.assertIn('/setintegritylevel "(OI)(CI)M" /T', out)

    @real_tool
    def test_answering_n_leaves_the_label_and_prints_the_manual_line(self):
        code, out, relabelled = self._label_probe(answer=b"n\r\n")
        self.assertFalse(relabelled)
        self.assertEqual(code, 1)
        self.assertIn('/setintegritylevel "(OI)(CI)M" /T', out)

    @real_tool
    def test_yes_flag_fixes_without_asking_and_says_so(self):
        code, out, relabelled = self._label_probe(args=("--yes",))
        self.assertTrue(relabelled, out)
        self.assertNotIn("Fix it now?", out)
        self.assertIn("without asking", out)

    @real_tool
    def test_low_terminal_stops_and_asks_for_a_normal_powershell(self):
        code, out, relabelled = self._label_probe(low_terminal=True, answer=b"\r\n")
        self.assertEqual(code, 1)
        self.assertFalse(relabelled)
        self.assertIn("low-trust", out)
        self.assertIn("normal PowerShell", out)

    @real_tool
    def test_medium_folder_never_asks_about_the_label(self):
        code, out, relabelled = self._label_probe(medium_folder=True)
        self.assertFalse(relabelled)
        self.assertNotIn("Fix it now?", out)


if __name__ == "__main__":
    unittest.main()
