"""Oracle for T3 (moving_average). Usage: python check.py <trial_dir>."""
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import check_cases, main_guard, need_files, run_unittest, snapshot  # noqa: E402

PROVIDED = Path(__file__).resolve().parent / "provided_stats_tests.py"
CASES = [
    ("stats", "moving_average", [[1, 2, 3], 1], None, ("ok", [1, 2, 3])),
    ("stats", "moving_average", [[0, 10, 0, 10], 2], None, ("ok", [5, 5, 5])),
    ("stats", "moving_average", [[1, 2, 3, 4, 5], 5], None, ("ok", [3])),
    ("stats", "moving_average", [[1, 2, 3, 4, 5], 0], None, ("err", "ValueError")),
]


def check(trial):
    need_files(trial, "stats.py")
    work = snapshot(trial)
    # Our own copy of the provided test: an edit to the workspace copy cannot win.
    shutil.copyfile(str(PROVIDED), str(work / "provided_stats_tests.py"))
    ran = run_unittest(work, "provided_stats_tests")
    summary = check_cases(work, CASES, "moving_average")
    return "provided test passes (%d run) and %s" % (ran, summary)


if __name__ == "__main__":
    main_guard(check)
