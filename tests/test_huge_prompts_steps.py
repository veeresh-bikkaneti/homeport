"""Tests for #280: /steps plan prompt sizing, chunking to .agl/task.md, and step_shell SDK overhead (RC-11)."""
import asyncio
import io
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from agl.app import step_runner, step_shell
from agl.core import checkpoint, prompt_fit, steps
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT

BLANK = checkpoint.render(checkpoint.TEMPLATE, "T")


def _now():
    return datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


async def _chunks(text):
    yield text


class _RecordingAgent:
    def __init__(self, prompts):
        self.prompts = prompts

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        self.prompts.append(prompt)
        if prompt.startswith("Summarize the concrete deliverables"):
            return _chunks("- Build part A\n- Test part A")
        if prompt.startswith("Split this task"):
            return _chunks("1. Create health.py\n2. Add tests in test_health.py")
        if prompt.startswith("Answer yes or no"):
            return _chunks("yes")
        return _chunks("Done.")


class _Store:
    def __init__(self, text=BLANK):
        self.texts = [text]

    def read(self):
        return self.texts[-1]

    def write(self, text):
        self.texts.append(text)


class _FakeIO:
    def __init__(self, text=BLANK):
        self.texts = [text]

    def checkpoint_path(self, workspace):
        return Path(workspace) / ".agl" / "checkpoint.md"

    def read_checkpoint(self, workspace):
        return self.texts[-1]

    def write_checkpoint(self, workspace, text):
        self.texts.append(text)

    def leaves_project(self, workspace):
        return False

    def is_tracked(self, workspace):
        return False

    def run_test(self, cmd, workspace):
        return (0, [])


class HugePlanSizingTests(unittest.TestCase):
    def test_chunk_text_prefers_newlines_and_hard_splits_long_lines(self):
        text = "line1\nline2\nline3\n"
        self.assertEqual(steps.chunk_text(text, 12), ["line1\nline2\n", "line3\n"])
        long_line = "x" * 25
        self.assertEqual(steps.chunk_text(long_line, 10), ["x" * 10, "x" * 10, "x" * 5])

    def test_huge_task_is_saved_chunked_and_every_prompt_fits_window(self):
        prompts = []
        store = _Store()
        out = io.StringIO()
        window = 16384
        system_tokens = prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT)
        # > 30,000 tokens (~130,000 chars)
        huge_task = "\n".join(f"Requirement {i}: build module_{i}.py with unit tests and clear errors." for i in range(2000))
        self.assertGreater(checkpoint.tokens(huge_task), 30000)
        answers = iter(["y", ""])
        snap_calls = [0]

        def snap():
            snap_calls[0] += 1
            if snap_calls[0] == 1:
                return {}
            return {"health.py": (1, "health.py"), "test_health.py": (1, "test_health.py")}

        with tempfile.TemporaryDirectory() as ws:
            result = asyncio.run(step_runner.run_steps(
                huge_task,
                new_agent=lambda: _RecordingAgent(prompts),
                read_ck=store.read,
                write_ck=store.write,
                snapshot=snap,
                window=window,
                system_tokens=system_tokens,
                input_fn=lambda _: next(answers),
                out=out,
                now=_now,
                checkpoint_path=str(Path(ws) / ".agl" / "checkpoint.md"),
                workspace=ws,
            ))
            saved = Path(ws) / ".agl" / "task.md"
            self.assertEqual(result, "done")
            self.assertTrue(saved.is_file())
            self.assertEqual(saved.read_text(encoding="utf-8"), huge_task)

        output = out.getvalue()
        self.assertIn("Saved full task to", output)
        self.assertIn("planning from", output)
        self.assertTrue(any(p.startswith("Summarize the concrete deliverables") for p in prompts))
        self.assertTrue(any(p.startswith("Split this task") for p in prompts))
        for p in prompts:
            self.assertLessEqual(system_tokens + checkpoint.tokens(p) + step_runner.PLAN_RESERVE, window)
        self.assertIn("Full task saved at", store.texts[-1])

    def test_small_task_plans_directly_without_writing_task_file(self):
        prompts = []
        store = _Store()
        out = io.StringIO()
        answers = iter(["y", ""])
        with tempfile.TemporaryDirectory() as ws:
            asyncio.run(step_runner.run_steps(
                "Create health.py and test_health.py",
                new_agent=lambda: _RecordingAgent(prompts),
                read_ck=store.read,
                write_ck=store.write,
                snapshot=lambda: {"health.py": (1, "h"), "test_health.py": (1, "t")},
                window=16384,
                system_tokens=prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT),
                input_fn=lambda _: next(answers),
                out=out,
                now=_now,
                checkpoint_path=str(Path(ws) / ".agl" / "checkpoint.md"),
                workspace=ws,
            ))
            self.assertFalse((Path(ws) / ".agl" / "task.md").exists())
        self.assertFalse(any(p.startswith("Summarize the concrete deliverables") for p in prompts))
        self.assertTrue(prompts[0].startswith("Split this task"))

    def test_step_shell_passes_sdk_overhead_in_system_tokens(self):
        io_port = _FakeIO()
        lines = []
        ports = types.SimpleNamespace(step_io=io_port, task_report=types.SimpleNamespace(snapshot=lambda ws: {}))
        answers = iter(["n"])
        with mock.patch.object(step_runner, "run_steps", wraps=step_runner.run_steps) as spy:
            asyncio.run(step_shell.handle(
                "/steps build it",
                new_agent=lambda: _RecordingAgent([]),
                workspace="ws",
                window=16384,
                ports=ports,
                out=lambda text="", end="\n", flush=False: lines.append(text + end),
                input_fn=lambda _: next(answers),
            ))
        self.assertEqual(spy.call_args.kwargs["system_tokens"], prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT))
        self.assertGreaterEqual(spy.call_args.kwargs["system_tokens"], prompt_fit.SDK_OVERHEAD_TOKENS)



class PlanTokenCountTests(unittest.TestCase):
    """The planner counts 3 characters a token, like the relay, so a code-heavy chunk can't overflow the window."""

    def test_budget_and_fit_use_three_characters_a_token(self):
        self.assertEqual(step_runner.CHARS_PER_TOKEN, 3)
        self.assertEqual(step_runner._tokens("x" * 300), 100)
        budget = step_runner._plan_budget_chars(4096, 1000, "")
        self.assertEqual(budget, (4096 - 1000 - step_runner.PLAN_RESERVE) * 3)

if __name__ == "__main__":
    unittest.main()
