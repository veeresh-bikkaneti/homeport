"""Sandbox run 2026-12-14: winget's Microsoft Store source failed, winget stopped and asked which source to use,
nothing was installed, and run.bat still said "Python is installed". These tests pin the fix."""
import os
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class RunBatWingetTests(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "run.bat").read_text(encoding="utf-8")

    def test_python_install_names_the_winget_source_and_accepts_its_terms(self):
        line = next(l for l in self.text.splitlines() if l.startswith("winget install") and "Python.Python" in l)
        for flag in ("--source winget", "--accept-source-agreements", "--accept-package-agreements",
                     "--disable-interactivity"):
            self.assertIn(flag, line)

    def test_a_failed_winget_never_says_python_is_installed(self):
        self.assertIn('set "WINGET_RC=%ERRORLEVEL%"', self.text)
        self.assertIn('if not "%WINGET_RC%"=="0" goto :python_winget_failed', self.text)
        self.assertIn('if not exist "%NEW_PY%" goto :python_not_found', self.text)
        self.assertNotIn("Python is installed. Open a new terminal", self.text)


class OllamaWingetTests(unittest.TestCase):
    def _ports(self, code, ollama_exe=False):
        from agl.app import server
        calls, recorded, lines, env = [], [], [], {"LOCALAPPDATA": "L"}
        exists = (lambda p: p.endswith("ollama.exe")) if ollama_exe else (lambda _p: False)
        ports = types.SimpleNamespace(
            IS_WIN=True, _SETUP_ONLY=False, input_fn=lambda _p: "y",
            # which() finds ollama only once the install folder is on PATH, as on Windows.
            shutil=types.SimpleNamespace(which=lambda name: name if name == "winget" or (
                name == "ollama" and "Ollama" in env.get("PATH", "")) else None),
            process=types.SimpleNamespace(call=lambda argv: calls.append(argv) or code),
            state=types.SimpleNamespace(record_setup=lambda *a, **k: recorded.append(a)),
            os=types.SimpleNamespace(environ=env, pathsep=os.pathsep,
                                     path=types.SimpleNamespace(join=os.path.join, isfile=exists)))
        return server, ports, calls, recorded, lines

    def test_the_ollama_install_names_the_winget_source(self):
        from agl.app import server
        argv = " ".join(server.OLLAMA_WINGET)
        for flag in ("--source winget", "--accept-source-agreements", "--accept-package-agreements"):
            self.assertIn(flag, argv)

    def test_a_failed_winget_records_nothing_and_says_why(self):
        server, ports, calls, recorded, lines = self._ports(-1978335173)
        self.assertIsNone(server._install_ollama(ports, lines.append))
        self.assertEqual(recorded, [])
        self.assertTrue(any("exit code -1978335173" in l for l in lines), lines)

    def test_no_ollama_exe_after_winget_asks_for_a_new_terminal(self):
        server, ports, calls, recorded, lines = self._ports(0)
        self.assertIsNone(server._install_ollama(ports, lines.append))
        self.assertTrue(any("winget finished, but" in l for l in lines), lines)

    def test_ollama_in_its_install_folder_is_found_this_run(self):
        server, ports, calls, recorded, lines = self._ports(0, ollama_exe=True)
        self.assertTrue(server._install_ollama(ports, lines.append).endswith("ollama"))


if __name__ == "__main__":
    unittest.main()
