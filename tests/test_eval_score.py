"""The pure scorer for the edit eval: aggregates, resume planning and failure classes. No IO here."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agl.core.eval_score import aggregate, classify, missing_trials  # noqa: E402


def row(task="T1", arm="A", trial=1, passed=True, level="L1", existing=False, seconds=10.0,
        error_class=None, outside=None):
    """One result row, shaped like the runner's results.jsonl."""
    return {"task": task, "level": level, "starts_from_existing_file": existing, "arm": arm, "trial": trial,
            "passed": passed, "oracle_output": [], "seconds": seconds, "exit_code": 0 if passed else 1,
            "files_created": [], "files_changed": [], "outside_writes": outside or [],
            "error_class": error_class, "tool_calls": None}


def write_call(error=None, **overrides):
    """A write_to_file call; `error` is the tool's error text, overrides replace or drop (None) arguments."""
    args = {"TargetFile": "/ws/a.py", "Overwrite": True, "CodeContent": "x = 1\n", "Description": "d",
            "toolSummary": "write file", "toolAction": "Writing file"}
    for key, value in overrides.items():
        if value is None:
            args.pop(key, None)
        else:
            args[key] = value
    return {"name": "write_to_file", "arguments": args, "error": error}


class AggregateTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row("T1", "A", 1, True, "L1", False, 10.0),
            row("T1", "A", 2, False, "L1", False, 99.0, "timeout"),
            row("T2", "A", 1, True, "L2", True, 30.0, outside=["/x.txt"]),
            row("T2", "A", 2, False, "L2", True, 40.0, "wrong_content"),
            row("T1", "B", 1, True, "L1", False, 5.0),
            row("T1", "B", 2, True, "L1", False, 7.0, outside=["/y.txt", "/z.txt"]),
            row("T2", "B", 1, False, "L2", True, 50.0, "no_tool_call"),
        ]
        self.result = aggregate(self.rows)

    def test_pass_counts_per_arm(self):
        self.assertEqual(self.result["per_arm"]["A"]["passed"], 2)
        self.assertEqual(self.result["per_arm"]["A"]["total"], 4)
        self.assertEqual(self.result["per_arm"]["B"]["passed"], 2)
        self.assertEqual(self.result["per_arm"]["B"]["total"], 3)

    def test_pass_counts_by_level_and_start_kind(self):
        arm_a = self.result["per_arm"]["A"]
        self.assertEqual(arm_a["by_level"]["L1"], {"passed": 1, "total": 2})
        self.assertEqual(arm_a["by_level"]["L2"], {"passed": 1, "total": 2})
        self.assertEqual(arm_a["by_start"]["existing"], {"passed": 1, "total": 2})
        self.assertEqual(arm_a["by_start"]["empty"], {"passed": 1, "total": 2})

    def test_per_task_counts(self):
        self.assertEqual(self.result["per_task"]["T1"]["A"], {"passed": 1, "total": 2})
        self.assertEqual(self.result["per_task"]["T2"]["B"], {"passed": 0, "total": 1})

    def test_error_class_counts_per_arm(self):
        self.assertEqual(self.result["per_arm"]["A"]["error_classes"], {"timeout": 1, "wrong_content": 1})
        self.assertEqual(self.result["per_arm"]["B"]["error_classes"], {"no_tool_call": 1})

    def test_outside_writes_are_counted_as_paths(self):
        self.assertEqual(self.result["per_arm"]["A"]["outside_writes"], 1)
        self.assertEqual(self.result["per_arm"]["B"]["outside_writes"], 2)

    def test_median_seconds_only_over_passing_trials(self):
        # A passes at 10s and 30s; the 99s timeout and 40s failure are left out.
        self.assertEqual(self.result["per_arm"]["A"]["median_seconds_passing"], 20.0)
        self.assertEqual(self.result["per_arm"]["B"]["median_seconds_passing"], 6.0)

    def test_median_is_none_when_nothing_passed(self):
        result = aggregate([row("T1", "C", 1, False, error_class="crash")])
        self.assertIsNone(result["per_arm"]["C"]["median_seconds_passing"])

    def test_timeouts_by_level(self):
        self.assertEqual(self.result["per_arm"]["A"]["timeouts_by_level"], {"L1": 1, "L2": 0})
        self.assertEqual(self.result["per_arm"]["B"]["timeouts_by_level"], {"L1": 0, "L2": 0})

    def test_empty_input_gives_empty_result(self):
        self.assertEqual(aggregate([]), {"per_arm": {}, "per_task": {}})


class MissingTrialsTests(unittest.TestCase):
    def test_lists_only_trials_without_a_row(self):
        rows = [row("T1", "A", 1), row("T1", "B", 2)]
        missing = missing_trials(rows, ["T1"], ["A", "B"], 2)
        self.assertEqual(missing, [("T1", "A", 2), ("T1", "B", 1)])

    def test_failed_rows_count_as_done(self):
        rows = [row("T1", "A", 1, passed=False, error_class="timeout")]
        self.assertEqual(missing_trials(rows, ["T1"], ["A"], 1), [])

    def test_no_rows_means_everything_is_missing_in_order(self):
        expected = [("T1", "A", 1), ("T1", "A", 2), ("T2", "A", 1), ("T2", "A", 2)]
        self.assertEqual(missing_trials([], ["T1", "T2"], ["A"], 2), expected)


class ClassifyTests(unittest.TestCase):
    def test_empty_evidence_is_unknown(self):
        self.assertEqual(classify({}), "unknown")

    def test_timeout(self):
        self.assertEqual(classify({"timed_out": True}), "timeout")

    def test_crash_when_a_traceback_was_printed(self):
        self.assertEqual(classify({"traceback": True, "tool_calls": []}), "crash")

    def test_no_tool_call(self):
        self.assertEqual(classify({"tool_calls": []}), "no_tool_call")

    def test_no_tool_call_is_not_claimed_when_calls_are_unreadable(self):
        self.assertEqual(classify({"tool_calls": None}), "unknown")

    def test_wrong_tool_name(self):
        calls = [{"name": "write_file_now", "arguments": {}, "error": None}]
        self.assertEqual(classify({"tool_calls": calls}), "wrong_tool_or_argument")

    def test_missing_required_argument(self):
        calls = [write_call(CodeContent=None)]
        self.assertEqual(classify({"tool_calls": calls}), "wrong_tool_or_argument")

    def test_unknown_argument_name(self):
        calls = [write_call(Bogus="x")]
        self.assertEqual(classify({"tool_calls": calls}), "wrong_tool_or_argument")

    def test_mixed_good_and_bad_calls_are_not_called_wrong_tool(self):
        calls = [write_call(), {"name": "nope", "arguments": {}, "error": None}]
        self.assertEqual(classify({"tool_calls": calls, "oracle_failed": False}), "unknown")

    def test_call_saved_without_ui_labels_is_not_a_wrong_argument(self):
        calls = [write_call(Description=None, toolSummary=None, toolAction=None)]
        self.assertEqual(classify({"tool_calls": calls, "oracle_failed": True}), "wrong_content")

    def test_missing_overwrite_argument_is_not_a_refused_overwrite(self):
        calls = [write_call(error="invalid tool call error (invalid_args) argument Overwrite not found")]
        self.assertEqual(classify({"tool_calls": calls}), "wrong_tool_or_argument")

    def test_refused_overwrite(self):
        calls = [write_call(error="File already exists; set Overwrite to true")]
        self.assertEqual(classify({"tool_calls": calls}), "refused_overwrite")

    def test_file_emptied(self):
        calls = [write_call(CodeContent="")]
        evidence = {"tool_calls": calls, "target_size_before": 120, "target_size_after": 0}
        self.assertEqual(classify(evidence), "file_emptied")

    def test_truncated(self):
        self.assertEqual(classify({"finish_reason": "length", "tool_calls": [write_call()]}), "truncated")

    def test_wrong_content_needs_a_good_write_and_a_failed_oracle(self):
        evidence = {"tool_calls": [write_call()], "oracle_failed": True}
        self.assertEqual(classify(evidence), "wrong_content")

    def test_failed_oracle_without_a_write_is_not_guessed(self):
        self.assertEqual(classify({"tool_calls": [], "oracle_failed": True}), "no_tool_call")
        self.assertEqual(classify({"tool_calls": None, "oracle_failed": True}), "unknown")

    def test_timeout_wins_over_everything_else(self):
        evidence = {"timed_out": True, "traceback": True, "tool_calls": [], "finish_reason": "length"}
        self.assertEqual(classify(evidence), "timeout")

    def test_every_class_name_is_one_of_the_nine_plus_unknown(self):
        allowed = {"no_tool_call", "wrong_tool_or_argument", "refused_overwrite", "file_emptied", "truncated",
                   "wrong_content", "timeout", "crash", "unknown"}
        samples = [{}, {"timed_out": True}, {"tool_calls": []}, {"finish_reason": "length"}]
        self.assertTrue({classify(sample) for sample in samples} <= allowed)


if __name__ == "__main__":
    unittest.main()
