"""Arm S: the /steps driver answers by prompt text, and its notes never reach the oracle."""
import tempfile
import unittest
from pathlib import Path

from agl.app import step_runner
from agl.core import steps
from scripts import edit_eval_steps, edit_eval_trial


class AnswerTests(unittest.TestCase):
    def test_answers_follow_the_question_not_the_order(self):
        answer = edit_eval_steps.answerer("rename a\nto b", out=lambda _line: None)
        self.assertEqual(answer("CodeAgent [You] > "), "/steps rename a\nto b")
        self.assertEqual(answer(step_runner.ACCEPT_QUESTION), "y")
        self.assertEqual(answer(step_runner.TEST_QUESTION), "")
        self.assertEqual(answer(step_runner.RETRY_QUESTION), "q")
        self.assertEqual(answer("anything else? [y/N] "), "n")
        self.assertEqual(answer("CodeAgent [You] > "), "exit")


    def test_retry_once_per_step_or_skip_by_arm(self):
        current = {"step": "one"}
        retry = edit_eval_steps.answerer("t", out=lambda _line: None, arm="R1", current=current)
        self.assertEqual([retry(step_runner.RETRY_QUESTION), retry(step_runner.RETRY_QUESTION)], ["r", "q"])
        current["step"] = "two"
        self.assertEqual(retry(step_runner.RETRY_QUESTION), "r")
        skip = edit_eval_steps.answerer("t", out=lambda _line: None, arm="SKIP")
        self.assertEqual(skip(step_runner.RETRY_QUESTION), "s")


class StepNotesTests(unittest.TestCase):
    def test_notes_are_counted_and_moved_out_of_the_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            trial = Path(folder)
            (trial / "ws" / ".agl").mkdir(parents=True)
            text = steps.with_plan("", ["one", "two", "three"], "2026-12-26T00:00:00+00:00")
            text = steps.mark_done(text, "one", "2026-12-26T00:01:00+00:00")
            text = steps.mark_done(text, "two", "2026-12-26T00:02:00+00:00", skipped=True)
            (trial / "ws" / ".agl" / "checkpoint.md").write_text(text, encoding="utf-8")
            self.assertEqual(edit_eval_trial.take_step_notes(trial),
                             {"plan_accepted": True, "total": 3, "passed_by_check": 1})
            self.assertFalse((trial / "ws" / ".agl").exists())
            self.assertTrue((trial / "agl" / "checkpoint.md").is_file())

    def test_a_dropped_plan_leaves_no_notes(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(edit_eval_trial.take_step_notes(Path(folder)),
                             {"plan_accepted": False, "total": 0, "passed_by_check": 0})


if __name__ == "__main__":
    unittest.main()
