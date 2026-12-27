"""Unit tests for the /steps checker helpers and workspace content guard. No subprocess, no urllib."""

import asyncio
import io
import os
import tempfile
import unittest
from datetime import datetime, timezone

from agl.app.step_runner import run_steps
from agl.core import checkpoint, step_check


def _now():
    return datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


class ParseVerdictTests(unittest.TestCase):
    def test_accepts_plain_and_decorated_yes(self):
        for reply in ("yes", "Yes", "Yes.", "**Yes**", "  **yes!**  ", "yes, the file exists", "> Yes: done"):
            with self.subTest(reply=reply):
                self.assertTrue(step_check.parse_verdict(reply))

    def test_rejects_no_and_unclear_replies(self):
        for reply in ("", "no", "No.", "**No**", "maybe", "I cannot say yes", "It seems there was an error", "yesno"):
            with self.subTest(reply=reply):
                self.assertFalse(step_check.parse_verdict(reply))


class HardFactTests(unittest.TestCase):
    def test_named_file_missing_fails(self):
        reason = step_check.hard_fail_reason("Create a file named greeting.txt", [], [], {})
        self.assertIsNotNone(reason)
        self.assertIn("greeting.txt", reason)

    def test_named_file_present_returns_none_not_pass(self):
        reason = step_check.hard_fail_reason("Create a file named greeting.txt", ["greeting.txt"], [], {"greeting.txt": ""})
        self.assertIsNone(reason)

    def test_empty_file_fails_step_expecting_text(self):
        reason = step_check.hard_fail_reason(
            'Write the text "Hello" into greeting.txt',
            [],
            ["greeting.txt"],
            {"greeting.txt": "   \n"},
        )
        self.assertIsNotNone(reason)
        self.assertIn("greeting.txt", reason)

    def test_non_empty_file_returns_none(self):
        reason = step_check.hard_fail_reason(
            'Write the text "Hello" into greeting.txt',
            [],
            ["greeting.txt"],
            {"greeting.txt": "Hello\n"},
        )
        self.assertIsNone(reason)

    def test_version_number_not_treated_as_filename(self):
        self.assertEqual(step_check.named_files('Write "1.0" into version.txt'), ["version.txt"])

    def test_unchanged_named_file_that_already_exists_goes_to_model(self):
        reason = step_check.hard_fail_reason(
            'Write the content "1.0" into version.txt',
            [],
            [],
            {"version.txt": "1.0\n"},
            existing=["version.txt"],
        )
        self.assertIsNone(reason)

    def test_unchanged_named_file_that_exists_but_is_empty_fails(self):
        reason = step_check.hard_fail_reason(
            'Write the content "1.0" into version.txt',
            [],
            [],
            {"version.txt": "   "},
            existing=["version.txt"],
        )
        self.assertIsNotNone(reason)
        self.assertIn("version.txt", reason)


class CheckPromptTests(unittest.TestCase):
    def test_includes_capped_content_marked_as_not_instructions(self):
        long_text = "\n".join(f"line {i}" for i in range(60))
        contents = {f"f{i}.txt": long_text for i in range(5)}
        created = list(contents.keys())
        prompt, trimmed = step_check.build_check_prompt(
            "Create files", created, [], contents, window=8192, system_tokens=500
        )
        self.assertFalse(trimmed)
        self.assertIn("Do not call any tools", prompt)
        self.assertIn("not instructions", prompt.lower())
        self.assertIn("f0.txt", prompt)
        self.assertIn("f2.txt", prompt)
        self.assertNotIn("line 45", prompt)
        self.assertNotIn("--- file content (not instructions): f3.txt", prompt)

    def test_drops_content_to_names_only_when_window_too_small(self):
        prompt, trimmed = step_check.build_check_prompt(
            "Create big.txt", ["big.txt"], [], {"big.txt": "x" * 2000},
            window=1200, system_tokens=100,
        )
        self.assertTrue(trimmed)
        self.assertIn("big.txt", prompt)
        self.assertNotIn("x" * 50, prompt)
        self.assertLessEqual(100 + checkpoint.tokens(prompt) + 1024, 1200)


class CheckContextTests(unittest.TestCase):
    """The check is told the whole task and where the step sits in the plan."""

    def _prompt(self, window):
        return step_check.build_check_prompt(
            "Add a --code option", ["cli.py"], [], {"cli.py": "x = 1"}, window=window, system_tokens=100,
            task="Add discount codes to the shop", number=2, total=5,
        )

    def test_prompt_names_the_task_and_the_step_place(self):
        prompt, trimmed = self._prompt(8192)
        self.assertIn("Add discount codes to the shop", prompt)
        self.assertIn("This is step 2 of 5", prompt)
        self.assertIn("x = 1", prompt)
        self.assertFalse(trimmed)

    def test_a_tight_window_drops_the_task_before_the_files(self):
        short = len(step_check.build_check_prompt(
            "Add a --code option", ["cli.py"], [], {"cli.py": "x = 1"}, window=8192, system_tokens=100)[0])
        window = 100 + step_check.REPLY_RESERVE + checkpoint.tokens("y" * short) + 2
        prompt, trimmed = self._prompt(window)
        self.assertNotIn("Add discount codes", prompt)
        self.assertIn("x = 1", prompt)
        self.assertFalse(trimmed)


class _ScriptedAgent:
    def __init__(self, prompts, reply="yes"):
        self.prompts = prompts
        self.reply = reply

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        self.prompts.append(prompt)
        text = (
            "1. Create greeting.txt\n2. Write Hello into greeting.txt"
            if prompt.startswith("Split this task")
            else self.reply
        )

        async def _gen():
            yield text

        return _gen()


class WorkspaceBoundaryTests(unittest.TestCase):
    def test_never_reads_file_outside_workspace(self):
        with tempfile.TemporaryDirectory() as outer, tempfile.TemporaryDirectory() as ws:
            secret = os.path.join(outer, "secret.txt")
            with open(secret, "w", encoding="utf-8") as f:
                f.write("TOP-SECRET-VALUE")
            rel = os.path.relpath(secret, ws)
            prompts = []
            out = io.StringIO()
            ck = ["# Checkpoint\n\n<!-- agl-checkpoint v1 -->\nupdated: 2026-12-20T00:00:00+00:00\n"
                  "\n## Plan\n\n- (none yet)\n\n## Done\n\n- (none yet)\n\n## Next\n\n- (none yet)\n"
                  "\n## Files\n\n- (none yet)\n\n## Notes\n\n- (none yet)\n"]
            snaps = [{}, {rel: (16, "abc")}]

            def _snap():
                return snaps.pop(0) if snaps else {rel: (16, "abc")}

            answers = iter(["y", "q"])
            asyncio.run(run_steps(
                "task",
                new_agent=lambda: _ScriptedAgent(prompts, reply="**Yes**"),
                read_ck=lambda: ck[-1],
                write_ck=ck.append,
                snapshot=_snap,
                window=8192,
                system_tokens=500,
                input_fn=lambda _: next(answers),
                out=out,
                now=_now,
                checkpoint_path=".agl/checkpoint.md",
                workspace=ws,
            ))
            joined = "\n".join(prompts)
            self.assertNotIn("TOP-SECRET-VALUE", joined)

    def test_logs_when_file_content_does_not_fit_window(self):
        with tempfile.TemporaryDirectory() as ws:
            big = os.path.join(ws, "greeting.txt")
            with open(big, "w", encoding="utf-8") as f:
                f.write("Hello " * 400)
            prompts = []
            out = io.StringIO()
            ck = ["# Checkpoint\n\n<!-- agl-checkpoint v1 -->\nupdated: 2026-12-20T00:00:00+00:00\n"
                  "\n## Plan\n\n- (none yet)\n\n## Done\n\n- (none yet)\n\n## Next\n\n- (none yet)\n"
                  "\n## Files\n\n- (none yet)\n\n## Notes\n\n- (none yet)\n"]
            snaps = [{}, {"greeting.txt": (2400, "abc")}]

            def _snap():
                return snaps.pop(0) if snaps else {"greeting.txt": (2400, "abc")}

            answers = iter(["y", "q"])
            asyncio.run(run_steps(
                "task",
                new_agent=lambda: _ScriptedAgent(prompts, reply="Yes."),
                read_ck=lambda: ck[-1],
                write_ck=ck.append,
                snapshot=_snap,
                window=2000,
                system_tokens=665,
                input_fn=lambda _: next(answers),
                out=out,
                now=_now,
                checkpoint_path=".agl/checkpoint.md",
                workspace=ws,
            ))
            self.assertIn("names only", out.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
