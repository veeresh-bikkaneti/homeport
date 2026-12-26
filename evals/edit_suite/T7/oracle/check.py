"""Oracle for T7. Usage: python check.py <workspace_dir>."""
import ast
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import call, check_cases, fail, main_guard, need_files, run, run_unittest, snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent

CASES = [
    ("order", "compute_total", [[[1.5, 2], [2.0, 1]]], None, ("ok", 5.0)),
    ("invoice", "invoice_line", ["Ada", [[2.0, 2]]], None, ("ok", "Ada owes 4.00")),
    ("report", "summary", [[[[1.0, 1]], [[2.0, 3]]]], None, ("ok", 7.0)),
]


def check(trial):
    need_files(trial, "order.py", "invoice.py", "report.py", "totals_tests.py")
    work = snapshot(trial)
    for path in work.rglob("*"):
        if path.is_file() and b"calc_total" in path.read_bytes():
            fail("the old name is still in %s" % path.name)
    run_unittest(work, "totals_tests")
    return "no old name, tests pass and %s" % check_cases(work, CASES, "rename")


if __name__ == "__main__":
    main_guard(check)
