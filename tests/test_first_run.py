"""First-run behaviour: the session opens before "Ready", tool failures retry once without tools,
nothing prints a traceback, and the window warning fires on small windows only."""

import asyncio
import contextlib
import glob
import io
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

import agl.app.agent
import run
from agl.core import prompt_fit
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT
from agl.ui import banner


def make_sdk(fail_when):
    """A fake google.antigravity. `fail_when(config_kwargs)` returns an exception to raise on open, or None."""
    state = {"opens": [], "events": []}

    class FakeAgent:
        def __init__(self, config):
            self.config = config

        async def __aenter__(self):
            state["opens"].append(self.config.kwargs)
            state["events"].append("open")
            problem = fail_when(self.config.kwargs)
            if problem is not None:
                raise problem
            return self

        async def __aexit__(self, *exc_info):
            return False

        async def chat(self, prompt):
            async def chunks():
                if False:
                    yield ""

            return chunks()

    class FakeConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    pkg = types.ModuleType("google.antigravity")
    pkg.Agent = FakeAgent
    pkg.LocalOpenAIAgentConfig = FakeConfig
    types_mod = types.ModuleType("google.antigravity.types")
    types_mod.CapabilitiesConfig = lambda **kw: object()  # a real config object, as the SDK returns
    hooks_mod = types.ModuleType("google.antigravity.hooks")
    hooks_mod.policy = types.SimpleNamespace(allow_all=lambda: None, confirm_run_command=lambda handler=None: ["confirm"])
    modules = {
        "google": types.ModuleType("google"),
        "google.antigravity": pkg,
        "google.antigravity.types": types_mod,
        "google.antigravity.hooks": hooks_mod,
    }
    return modules, state


def run_session(fail_when, *, window=(32768, "ollama"), inputs=("exit",), model="qwen2.5:14b"):
    """Returns (stdout, stderr, state, project_dir_log_text, level_clear_calls, error)."""
    modules, state = make_sdk(fail_when)
    answers = iter(inputs)
    out, err = io.StringIO(), io.StringIO()
    error = None
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
        sys.modules, modules
    ), mock.patch.object(run, "PROJECT_DIR", tmp), mock.patch.object(
        run, "_SETUP_ONLY", False
    ), mock.patch.object(
        banner, "stage"
    ), mock.patch.object(
        banner, "context_check", return_value=window
    ), mock.patch.object(
        banner, "level_clear", side_effect=lambda *a, **k: state["events"].append("ready")
    ) as clear, mock.patch(
        "builtins.input", side_effect=lambda prompt="": next(answers)
    ), contextlib.redirect_stdout(
        out
    ), contextlib.redirect_stderr(
        err
    ):
        try:
            asyncio.run(
                agl.app.agent.run_agent(
                    model,
                    "http://localhost:11434/v1",
                    ports=run.build_ports(),
                    out=banner.out,
                    input_fn=input,
                )
            )
        except BaseException as exc:
            error = exc
        log_text = "".join(
            open(path, encoding="utf-8").read()
            for path in glob.glob(os.path.join(tmp, "logs", "*"))
        )
    return out.getvalue(), err.getvalue(), state, log_text, clear.call_count, error


def tool_parse_error(kwargs):
    return (
        ValueError("Failed to parse the parameter claims of function verify_claims")
        if "tools" in kwargs
        else None
    )


def always_broken(kwargs):
    return ValueError("Failed to parse the parameter claims of function verify_claims")


class SessionOpensBeforeReady(unittest.TestCase):
    def test_ready_comes_after_the_session_opens(self):
        out, _, state, _, _, error = run_session(lambda kwargs: None)
        self.assertIsNone(error)
        self.assertEqual(state["events"][:2], ["open", "ready"])
        self.assertIn("System Online", out)

    def test_tool_failure_retries_once_without_tools_and_says_so_in_one_line(self):
        out, err, state, log_text, _, error = run_session(tool_parse_error)
        self.assertIsNone(error)
        self.assertIn("tools", state["opens"][0])
        self.assertNotIn("tools", state["opens"][1])
        self.assertEqual(out.count("so this one runs without it"), 1)
        self.assertIn("System Online", out)
        self.assertNotIn("Traceback", out + err)
        self.assertIn("Traceback", log_text)  # the full trace is kept in logs/

    def test_second_failure_names_cause_and_next_step_without_a_traceback(self):
        out, err, state, log_text, clear_calls, error = run_session(always_broken)
        self.assertIsNone(error)
        self.assertEqual(len(state["opens"]), 2)
        self.assertIn("Cause: ValueError: Failed to parse the parameter claims", out)
        self.assertIn("Next step:", out)
        self.assertIn("run-", out)  # the log file is named on screen
        self.assertNotIn("Traceback", out + err)
        self.assertNotIn("System Online", out)
        self.assertEqual(clear_calls, 0)  # "all done" never prints for a session that did not open
        self.assertIn("Traceback", log_text)

    def test_gemma_has_no_tools_so_a_failure_is_not_retried(self):
        _, _, state, _, _, error = run_session(always_broken, model="gemma4:latest")
        self.assertIsNone(error)
        self.assertEqual(len(state["opens"]), 1)


class HarnessErrorReachesTheCaller(unittest.TestCase):
    def test_the_sdk_execution_error_is_re_raised_not_explained(self):
        class AntigravityExecutionError(Exception):
            pass

        class FailingAgent:
            def __init__(self, config):
                self.config = config

            async def __aenter__(self):
                raise AntigravityExecutionError("the backend stopped mid-open")

            async def __aexit__(self, *exc_info):
                return False

        lines = []
        ports = types.SimpleNamespace(
            PROJECT_DIR="proj",
            path_join=os.path.join,
            runlog=types.SimpleNamespace(log_path=lambda d: os.path.join(d, "run-2026-01-01.log")),
        )

        async def open_session():
            async with contextlib.AsyncExitStack() as stack:
                return await agl.app.agent._open_first_session(
                    stack, FailingAgent, lambda tools: object(), tools=False, ports=ports, out=lines.append
                )

        with self.assertRaises(AntigravityExecutionError):
            asyncio.run(open_session())
        self.assertEqual(lines, [])  # the harness error never reached _explain_open_failure


class StartFailureAdvice(unittest.TestCase):
    ports = types.SimpleNamespace(
        PROJECT_DIR="proj",
        path_join=os.path.join,
        runlog=types.SimpleNamespace(log_path=lambda d: os.path.join(d, "run-2026-01-01.log")),
    )

    def explained(self, exc):
        lines = []
        agl.app.agent._explain_open_failure(exc, ports=self.ports, out=lines.append)
        return "\n".join(lines)

    def test_an_unreachable_model_server_says_start_it(self):
        text = self.explained(ConnectionError("connection refused by 127.0.0.1:11434"))
        self.assertIn("Cause: ConnectionError", text)
        self.assertIn("Next step:", text)
        self.assertIn("ollama serve", text)
        self.assertNotIn("git pull", text)
        self.assertIn("run-2026-01-01.log", text)  # the log path is still named

    def test_a_tool_loading_failure_says_pick_a_tool_capable_model(self):
        text = self.explained(ValueError("Failed to parse the parameter claims of function verify_claims"))
        self.assertIn("Cause: ValueError", text)
        self.assertIn("Next step:", text)
        self.assertIn("tool-capable model", text)
        self.assertNotIn("git pull", text)

    def test_any_other_failure_keeps_the_git_pull_advice(self):
        text = self.explained(ValueError("the config had an unexpected shape"))
        self.assertIn("Cause: ValueError", text)
        self.assertIn("Next step:", text)
        self.assertIn("git pull", text)


class WindowWarning(unittest.TestCase):
    def test_4k_window_warns(self):
        out, *_ = run_session(lambda kwargs: None, window=(4096, "ollama"))
        self.assertIn("4,096 token window", out)

    def test_32k_window_is_quiet(self):
        out, *_ = run_session(lambda kwargs: None, window=(32768, "ollama"))
        self.assertNotIn("token window", out)

    def test_unknown_window_is_quiet(self):
        out, *_ = run_session(lambda kwargs: None, window=None)
        self.assertNotIn("token window", out)


class SessionClosesWhenReadyFails(unittest.TestCase):
    def test_a_failing_ready_print_still_closes_the_session(self):
        closed = []
        modules, state = make_sdk(lambda kwargs: None)
        agent_cls = modules["google.antigravity"].Agent
        original_exit = agent_cls.__aexit__

        async def tracking_exit(self, *exc_info):
            closed.append(True)
            return await original_exit(self, *exc_info)

        agent_cls.__aexit__ = tracking_exit
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(
            sys.modules, modules
        ), mock.patch.object(run, "PROJECT_DIR", tmp), mock.patch.object(
            run, "_SETUP_ONLY", False
        ), mock.patch.object(
            banner, "stage"
        ), mock.patch.object(
            banner, "context_check", return_value=(32768, "ollama")
        ), mock.patch.object(
            banner, "level_clear", side_effect=OSError("console went away")
        ), mock.patch(
            "builtins.input", side_effect=lambda prompt="": "exit"
        ), contextlib.redirect_stdout(
            io.StringIO()
        ):
            asyncio.run(
                agl.app.agent.run_agent(
                    "qwen2.5:14b",
                    "http://localhost:11434/v1",
                    ports=run.build_ports(),
                    out=banner.out,
                    input_fn=input,
                )
            )
        self.assertTrue(closed)  # the first session was closed, not left open


class FileLogging(unittest.TestCase):
    def test_root_handlers_are_restored_and_traces_reach_the_file(self):
        import logging

        from agl.platform import runlog

        root = logging.getLogger()
        before = root.handlers[:]
        with tempfile.TemporaryDirectory() as tmp:
            with runlog.file_logging(tmp):
                self.assertEqual(len(root.handlers), 1)
                try:
                    raise ValueError("boom")
                except ValueError:
                    logging.getLogger("agl.session").exception("did not open")
            self.assertEqual(root.handlers, before)
            text = "".join(
                open(path, encoding="utf-8").read() for path in glob.glob(os.path.join(tmp, "*"))
            )
        self.assertIn("ValueError: boom", text)

    def test_an_unwritable_log_dir_stays_silent(self):
        import logging

        from agl.platform import runlog

        root = logging.getLogger()
        before = root.handlers[:]
        with tempfile.NamedTemporaryFile() as blocker:
            with runlog.file_logging(os.path.join(blocker.name, "logs")):
                stderr, sys.stderr = sys.stderr, io.StringIO()
                try:
                    try:
                        raise ValueError("boom")
                    except ValueError:
                        logging.getLogger("agl.session").exception("did not open")
                finally:
                    captured, sys.stderr = sys.stderr, stderr
                self.assertEqual(captured.getvalue(), "")
        self.assertEqual(root.handlers, before)

    def test_an_unwritable_log_dir_adds_a_silent_fallback(self):
        import logging

        from agl.platform import runlog

        root = logging.getLogger()
        before = root.handlers[:]
        with tempfile.NamedTemporaryFile() as blocker:
            with runlog.file_logging(
                os.path.join(blocker.name, "logs")
            ):  # a file where a folder should be
                self.assertEqual(len(root.handlers), 1)
                self.assertIsInstance(root.handlers[0], logging.NullHandler)
        self.assertEqual(root.handlers, before)


class PromptFitMath(unittest.TestCase):
    def test_fixed_part_counts_prompt_tools_and_sdk_allowance(self):
        def tool(claims: list[str]) -> str:
            """Check claims."""

        bare = prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT)
        self.assertGreaterEqual(bare, prompt_fit.SDK_OVERHEAD_TOKENS + len(MAIN_SYSTEM_PROMPT) // 4)
        self.assertGreater(prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT, [tool]), bare)

    def test_thresholds(self):
        self.assertIsNone(prompt_fit.fit_warning(3000, 32768))
        self.assertIn("long chats", prompt_fit.fit_warning(3000, 4096))
        self.assertIn("do not fit", prompt_fit.fit_warning(5000, 4096))
        for unknown in (None, 0, -1, True, "4096"):
            self.assertIsNone(prompt_fit.fit_warning(3000, unknown))

    def test_fit_warning_sits_exactly_on_the_half_window_line(self):
        # The limit is "fixed * 2 > window": exactly half is fine, one token over warns, one under is fine.
        self.assertIsNone(prompt_fit.fit_warning(500, 1000))
        self.assertIn("long chats", prompt_fit.fit_warning(501, 1000))
        self.assertIsNone(prompt_fit.fit_warning(499, 1000))


if __name__ == "__main__":
    unittest.main()
