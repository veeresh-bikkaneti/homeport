"""Oracle for T10. Usage: python check.py <workspace_dir>."""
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
    ("receipt", "total_for", [[["a", 2.0, 1], ["a", 2.0, 2]]], None, ("ok", 6.0)),
    ("receipt", "total_for", [[["a", 2.0, 1], ["b", 1.5, 2], ["a", 2.0, 1]]], None, ("ok", 7.0)),
    ("receipt", "total_for", [[["a", 2.0, 2], ["a", 2.0, 2], ["a", 2.0, 2]]], None, ("ok", 12.0)),
    ("receipt", "total_for", [[["x", 0.1, 3]]], None, ("ok", 0.3)),
    ("receipt", "total_for", [[]], None, ("ok", 0)),
]


def check(trial):
    need_files(trial, "receipt.py")
    return check_cases(snapshot(trial), CASES, "total")


if __name__ == "__main__":
    main_guard(check)
