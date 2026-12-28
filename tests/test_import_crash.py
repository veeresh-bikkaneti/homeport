"""A shell that dies while it is still importing says so plainly too (#321)."""
import builtins
import contextlib
import io
import runpy
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import agl.ui  # noqa: E402

# shell -> the first thing it needs that could be broken
IMPORTS = {"run.py": "app_roots", "homeport.py": "agent_setup", "memory.py": "agl.app.memory", "serve.py": "memory",
           "relay.py": "agl.core.relay_trim", "handoff.py": "agl.app.agent_session"}
# these read .env while importing; a .env they cannot parse raises here
ENV_SHELLS = ("code_agent.py", "agent_with_workspace.py", "test_local.py")


class ImportTimeCrash(unittest.TestCase):
    def crash_of(self, shell, broken=None):
        real = builtins.__import__

        def fake(name, globals=None, locals=None, fromlist=(), level=0):
            if broken and (name == broken or broken in [f"{name}.{f}" for f in fromlist or ()]):
                raise ImportError("broken for the test")
            return real(name, globals, locals, fromlist, level)

        def bad_env(*a, **k):
            raise ValueError("bad .env")

        saved = agl.ui.__dict__.pop("crash", None)
        if saved is not None:
            self.addCleanup(setattr, agl.ui, "crash", saved)
        with mock.patch.dict(sys.modules), mock.patch.object(sys, "excepthook", sys.__excepthook__), \
                mock.patch.object(sys, "argv", [shell]), mock.patch.object(builtins, "__import__", fake):
            sys.modules.pop("agl.ui.crash", None)
            if not broken:
                sys.modules["dotenv"] = types.SimpleNamespace(load_dotenv=bad_env)
            try:
                runpy.run_path(str(ROOT / shell), run_name="__main__")
            except (ImportError, ValueError):
                info = sys.exc_info()
            else:
                self.fail(f"{shell} did not fail while importing")
            screen = io.StringIO()
            with tempfile.TemporaryDirectory() as logs, contextlib.redirect_stderr(screen):
                hook = sys.excepthook
                self.assertEqual(hook.__module__, "agl.ui.crash", f"{shell}: no plain-words hook yet")
                with mock.patch.dict(hook.__globals__, {"LOG_DIR": Path(logs)}):
                    hook(*info)
                log = (Path(logs) / "errors.log").read_text(encoding="utf-8")
        self.assertIn("Something went wrong", screen.getvalue())
        self.assertNotIn("Traceback", screen.getvalue())
        self.assertIn("Traceback", log)

    def test_a_missing_module_ends_in_plain_words(self):
        for shell, broken in IMPORTS.items():
            with self.subTest(shell=shell):
                self.crash_of(shell, broken)

    def test_an_unreadable_env_file_ends_in_plain_words(self):
        for shell in ENV_SHELLS:
            with self.subTest(shell=shell):
                self.crash_of(shell)

    def test_ctrl_c_while_importing_says_stopped(self):
        from agl.ui import crash
        screen = io.StringIO()
        with contextlib.redirect_stderr(screen):
            crash._hook(KeyboardInterrupt, KeyboardInterrupt(), None)
        self.assertEqual(screen.getvalue(), "\nStopped.\n")


if __name__ == "__main__":
    unittest.main()
