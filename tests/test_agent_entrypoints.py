"""--help must work with the SDK absent, and /clear must be wired into the REPL."""
import os
import subprocess
import sys
import unittest
from real_tool import real_tool  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@real_tool
class TestEntrypointHelp(unittest.TestCase):
    def _help(self, script):
        # -I + empty cwd import path: the SDK is not installed in CI/dev boxes without it,
        # and we block it explicitly so the test holds even where it is.
        code = (
            "import sys, runpy; sys.modules['google']=None; sys.argv=[%r,'--help']; "
            "runpy.run_path(%r, run_name='__main__')" % (script, os.path.join(ROOT, script))
        )
        return subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def test_help_without_sdk(self):
        for script in ("code_agent.py", "agent_with_workspace.py", "test_local.py"):
            with self.subTest(script=script):
                r = self._help(script)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("usage", r.stdout.lower())

    def test_missing_sdk_is_friendly(self):
        code = ("import sys, runpy; sys.modules['google']=None; sys.argv=['code_agent.py','--model','x']; "
                "runpy.run_path('code_agent.py', run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 1)
        self.assertIn("pip install -r requirements.txt", r.stdout)

    def test_agent_session_missing_sdk_prints_plain_message_and_exits_1(self):
        import asyncio
        from types import SimpleNamespace
        from unittest import mock
        import agl.app.agent as agent_mod
        from agl.ui import agent_print

        lines = []
        ports = SimpleNamespace(
            _SETUP_ONLY=False,
            stage=lambda *a: None,
            context_check=lambda **k: (16384, "model"),
            path_join=os.path.join,
            makedirs=lambda *a, **k: None,
            missing_sdk=agent_print.missing_sdk,
            PROJECT_DIR=ROOT,
            sys=SimpleNamespace(modules={}, exit=mock.Mock(side_effect=SystemExit(1))),
        )
        with mock.patch.object(agent_mod, "_sdk_parts", return_value=(None, None, None, None)):
            with self.assertRaises(SystemExit) as ctx:
                asyncio.run(agent_mod._run_agent_session("m", "http://127.0.0.1:11434/v1", {"left": False},
                                                         ports=ports, out=lines.append))
        self.assertEqual(ctx.exception.code, 1)
        printed = "\n".join(lines)
        self.assertIn("google-antigravity", printed)
        self.assertIn("FIRST_RUN_WINDOWS.md", printed)
        self.assertNotIn("Traceback", printed)

    def test_agent_session_reports_port_import_error_once(self):
        import asyncio
        from types import SimpleNamespace
        from unittest import mock
        import agl.app.agent as agent_mod
        from agl.ui import agent_print

        lines = []
        agent_sdk = mock.Mock(side_effect=ImportError("DLL load failed: _x.pyd"))
        ports = SimpleNamespace(
            _SETUP_ONLY=False,
            stage=lambda *a: None,
            context_check=lambda **k: (16384, "model"),
            path_join=os.path.join,
            makedirs=lambda *a, **k: None,
            agent_sdk=agent_sdk,
            missing_sdk=agent_print.missing_sdk,
            PROJECT_DIR=ROOT,
            sys=SimpleNamespace(modules={}, exit=mock.Mock(side_effect=SystemExit(1))),
        )
        with self.assertRaises(SystemExit) as ctx:
            asyncio.run(agent_mod._run_agent_session("m", "http://127.0.0.1:11434/v1", {"left": False},
                                                     ports=ports, out=lines.append))
        self.assertEqual(ctx.exception.code, 1)
        self.assertEqual(agent_sdk.call_count, 1)
        printed = "\n".join(lines)
        self.assertIn("DLL load failed: _x.pyd", printed)


class TestClear(unittest.TestCase):
    @real_tool
    def test_clear_recreates_agent_session(self):
        code = """
import sys, types, asyncio, builtins, tempfile
class A:
    n = 0
    def __init__(s, c): A.n += 1
    async def __aenter__(s): return s
    async def __aexit__(s, *a): pass
names = ['google', 'google.antigravity', 'google.antigravity.hooks', 'google.antigravity.types']
m = {k: types.ModuleType(k) for k in names}
m['google.antigravity'].Agent = A
m['google.antigravity'].LocalOpenAIAgentConfig = lambda **k: None
m['google.antigravity.hooks'].policy = types.SimpleNamespace(allow_all=lambda: None, confirm_run_command=lambda handler=None: ["confirm"])
m['google.antigravity.types'].CapabilitiesConfig = lambda **k: None
sys.modules.update(m)
import code_agent
it = iter(['/clear', '/clear', 'exit'])
builtins.input = lambda p='': next(it)
asyncio.run(code_agent.run_interactive_session('u', 'm', tempfile.mkdtemp()))
print('SESSIONS', A.n)
"""
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertIn("SESSIONS 3", r.stdout, r.stderr)


if __name__ == "__main__":
    unittest.main()


class TestPromptsNameRealFileTool(unittest.TestCase):
    """SDK 0.1.23 has write_to_file(TargetFile, CodeContent, Overwrite), not create_file."""

    # run.py and code_agent.py are thin shells; their file-tool prompts come from agl/core/tool_prompts.py.
    SOURCE_OF = {"run.py": os.path.join("agl", "core", "tool_prompts.py")}
    SOURCE_OF["code_agent.py"] = os.path.join("agl", "core", "tool_prompts.py")

    def test_prompts_use_write_to_file(self):
        for script in ("run.py", "agent_with_workspace.py", "code_agent.py"):
            with self.subTest(script=script):
                with open(os.path.join(ROOT, self.SOURCE_OF.get(script, script)), encoding="utf-8") as f:
                    src = f.read()
                self.assertIn("write_to_file", src)
                self.assertIn("TargetFile", src)
                self.assertIn("CodeContent", src)
                self.assertNotIn("create_file", src)
