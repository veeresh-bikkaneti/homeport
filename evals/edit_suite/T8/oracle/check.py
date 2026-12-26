"""Oracle for T8. Usage: python check.py <workspace_dir>."""
import ast
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import call, check_cases, fail, main_guard, need_files, run, run_unittest, snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent

ITEMS = [["a", 2, 10.0]]
CASES = [
    ("pricing", "price", [ITEMS], None, ("ok", 20.0)),
    ("pricing", "price", [ITEMS, "SAVE10"], None, ("ok", 18.0)),
    ("pricing", "price", [ITEMS, "flat5"], None, ("ok", 15.0)),
    ("pricing", "price", [[["a", 1, 3.0]], "FLAT5"], None, ("ok", 0)),
    ("pricing", "price", [ITEMS, "BOGUS"], None, ("err", "ValueError")),
]
RUNS = [
    (["cli.py", "a:2:10"], 0, "Total: 20.00", ""),
    (["cli.py", "a:2:10", "--code", "Save10"], 0, "Total: 18.00", ""),
    (["cli.py", "a:2:10", "--code", "nope"], 2, "", "Unknown discount code: nope"),
]


def check(trial):
    need_files(trial, "pricing.py", "cli.py", "discount_tests.py")
    work = snapshot(trial)
    checked = check_cases(work, CASES, "pricing")
    for args, code, out, err in RUNS:
        got = run(args, work)
        if got.returncode != code or got.stdout.strip() != out or err not in got.stderr:
            fail("%s gave exit %d, %r" % (" ".join(args), got.returncode, (got.stdout + got.stderr)[-120:]))
    run_unittest(work, "discount_tests")
    return "%s, 3 command runs and the added test" % checked


if __name__ == "__main__":
    main_guard(check)
