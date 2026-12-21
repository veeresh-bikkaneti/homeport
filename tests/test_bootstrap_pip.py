"""The venv bootstrap never upgrades pip itself (a kill mid-swap can leave a venv with no pip) and skips the
shared pip cache. No real processes."""
import subprocess
import unittest
from types import SimpleNamespace
from unittest import mock

import agl.app.bootstrap as bootstrap


class FakeProcess:
    CalledProcessError = subprocess.CalledProcessError
    TimeoutExpired = subprocess.TimeoutExpired
    DEVNULL = subprocess.DEVNULL

    def __init__(self, fail_post_import=False):
        self.calls = []
        self.installed = False
        self.fail_post_import = fail_post_import

    def run(self, cmd, **kwargs):
        self.calls.append((cmd, kwargs))
        if "-r" in cmd:
            self.installed = True
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if "-c" in cmd and (not self.installed or self.fail_post_import):
            err = ("ImportError: DLL load failed while importing _pydantic_core: An Application Control policy has blocked this file."
                   if self.fail_post_import == "app_control" else "")
            return SimpleNamespace(returncode=1, stdout="", stderr=err)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def call(self, cmd, **kwargs):
        return 0


def run_bootstrap(process):
    ports = SimpleNamespace(
        stage=lambda *a: None, process=process, IS_WIN=False,
        PROJECT_DIR="proj", VENV_DIR="proj/venv", VENV_PYTHON="proj/venv/bin/python",
        script_path="proj/run.py",
        sys=SimpleNamespace(exit=mock.Mock(side_effect=SystemExit(1))),
    )
    out = mock.Mock()
    relaunch = None
    with mock.patch.object(bootstrap.os.path, "exists", return_value=True), \
            mock.patch.object(bootstrap.os, "execv", side_effect=SystemExit(0)):
        try:
            bootstrap.bootstrap_venv(ports=ports, out=out)
        except SystemExit as e:
            relaunch = e
    return relaunch, out


def upgrade_calls(process):
    return [cmd for cmd, _ in process.calls if "--upgrade" in cmd]


class FirstRunInstall(unittest.TestCase):
    def test_pip_is_never_upgraded_so_it_is_never_killed_mid_swap(self):
        process = FakeProcess()
        run_bootstrap(process)
        self.assertEqual(upgrade_calls(process), [])

    def test_the_requirements_install_skips_the_shared_http_cache_too(self):
        process = FakeProcess()
        run_bootstrap(process)
        cmds = [cmd for cmd, _ in process.calls if "-r" in cmd]
        self.assertEqual(len(cmds), 1)
        self.assertIn("--no-cache-dir", cmds[0])

    def test_first_run_installs_the_requirements_and_relaunches(self):
        process = FakeProcess()
        exit_, _ = run_bootstrap(process)
        self.assertIsNotNone(exit_, "bootstrap must reach the relaunch")
        self.assertEqual(exit_.code, 0)
        self.assertTrue(any("-r" in cmd for cmd, _ in process.calls), "requirements install skipped")

    def test_post_install_import_failure_exits_1_without_success_message(self):
        process = FakeProcess(fail_post_import=True)
        exit_, out = run_bootstrap(process)
        self.assertIsNotNone(exit_)
        self.assertEqual(exit_.code, 1)
        printed = "\n".join(str(call.args[0]) for call in out.call_args_list)
        self.assertNotIn("successfully installed", printed.lower())
        self.assertIn("could not be loaded", printed.lower())

    def test_app_control_block_names_file_and_exits_through_port(self):
        process = FakeProcess(fail_post_import="app_control")
        exit_, out = run_bootstrap(process)
        self.assertIsNotNone(exit_)
        self.assertEqual(exit_.code, 1)
        printed = "\n".join(str(call.args[0]) for call in out.call_args_list)
        self.assertIn("'_pydantic_core'", printed)
        self.assertIn("Smart App Control", printed)
        self.assertNotIn("Allow Python packages", printed)


if __name__ == "__main__":
    unittest.main()
