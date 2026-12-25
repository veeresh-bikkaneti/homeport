"""Tests for agl/app/server.py (Phase 5b)."""
import itertools
import os
import unittest
from unittest import mock

import agl.app.server
from env_fakes import color_env  # noqa: E402


class FakeOllama:
    def __init__(self, responds=True):
        self.responds = responds

    def check_service(self, base_url, timeout=3):
        return self.responds


class FakePorts:
    def __init__(self, responds=True, has_bin=True):
        self.ollama = FakeOllama(responds=responds)
        self.shutil = mock.Mock()
        self.shutil.which.return_value = "/usr/bin/ollama" if has_bin else None
        self.stage = mock.Mock()
        self.IS_WIN = True
        self.sys = mock.Mock()
        self.sys.exit.side_effect = SystemExit(1)
        self.os = mock.Mock()
        self.os.environ = {}
        self.os.path.isfile.return_value = False  # no ollama.exe on this pretend PC
        self.process = mock.Mock()
        self.time = mock.Mock()
        self.time.monotonic.side_effect = itertools.count().__next__  # a clock that moves on each look
        self.LOOPBACK_OLLAMA_HOST = "127.0.0.1:11434"


class TestServer(unittest.TestCase):
    @color_env()
    def test_check_ollama_service_connected_returns_true(self):
        fake_ports = FakePorts(responds=True)
        out = mock.Mock()
        result = agl.app.server.check_ollama_service("http://127.0.0.1:11434", ports=fake_ports, out=out)
        self.assertTrue(result)
        out.assert_called_with("  \u2713 Ollama is answering on this PC")

    def test_check_ollama_service_not_installed_calls_out_error(self):
        fake_ports = FakePorts(responds=False, has_bin=False)
        out = mock.Mock()
        with self.assertRaises(SystemExit):
            agl.app.server.check_ollama_service("http://127.0.0.1:11434", ports=fake_ports, out=out)
        fake_ports.sys.exit.assert_called_with(1)
        calls = [c[0][0] for c in out.call_args_list]
        self.assertTrue(any("Ollama is not installed" in msg for msg in calls))

    def test_ollama_not_running_line_is_ascii_when_plain_and_keeps_the_sign_when_rich(self):
        base = "http://127.0.0.1:11434"
        saved = os.environ.pop("NO_COLOR", None)
        try:
            ports = FakePorts(responds=False, has_bin=True)
            line = self._not_running_line(ports, base)
            self.assertIn("\u26a0", line)
            self.assertIn("ollama serve", line)
            self.assertIn(base, line)

            plain = mock.Mock()
            plain.is_plain.return_value = True
            ports = FakePorts(responds=False, has_bin=True)
            ports._banner = plain
            line = self._not_running_line(ports, base)
            self.assertTrue(line.isascii())
            self.assertIn("ollama serve", line)
            self.assertIn(base, line)

            os.environ["NO_COLOR"] = "1"
            ports = FakePorts(responds=False, has_bin=True)
            line = self._not_running_line(ports, base)
            self.assertTrue(line.isascii())
            self.assertIn("ollama serve", line)
            self.assertIn(base, line)
        finally:
            os.environ.pop("NO_COLOR", None)
            if saved is not None:
                os.environ["NO_COLOR"] = saved

    def _not_running_line(self, ports, base):
        out = mock.Mock()
        self.assertFalse(agl.app.server.check_ollama_service(base, ports=ports, out=out))
        hits = [c.args[0] for c in out.call_args_list if "Please ensure" in c.args[0]]
        self.assertEqual(len(hits), 1)
        return hits[0]


class TestBootstrapFact(unittest.TestCase):
    def test_a_healthy_environment_is_one_check_line_for_this_python(self):
        import agl.app.bootstrap as bootstrap
        ports = mock.Mock()
        ports.process.run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
        ports.IS_WIN = False
        ports.PROJECT_DIR = "proj"
        ports.VENV_DIR = "proj/venv"
        ports.VENV_PYTHON = "proj/venv/bin/python"
        ports.HEADER_FLAG = "ANTIGRAVITY_HEADER_SHOWN"
        ports.script_path = "run.py"
        ports._banner = None
        saved = os.environ.pop("NO_COLOR", None)
        out = mock.Mock()
        try:
            with mock.patch.object(bootstrap.os.path, "exists", return_value=True), \
                    mock.patch.object(bootstrap.os, "execv", side_effect=SystemExit(0)):
                with self.assertRaises(SystemExit):
                    bootstrap.bootstrap_venv(ports=ports, out=out)
        finally:
            if saved is not None:
                os.environ["NO_COLOR"] = saved
        text = out.call_args_list[0][0][0]
        version = bootstrap.sys.version_info
        self.assertEqual(text, f"  \u2713 Python {version.major}.{version.minor} venv ready")


if __name__ == "__main__":
    unittest.main()
