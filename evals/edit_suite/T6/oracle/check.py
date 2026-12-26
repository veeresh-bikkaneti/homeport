"""Oracle for T6. Usage: python check.py <workspace_dir>."""
import ast
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import call, check_cases, fail, main_guard, need_files, run, run_unittest, snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent

NAMES = ["clamp", "initials", "chunk", "is_palindrome", "mean"]
CASES = [
    ("utils", "clamp", [5, 0, 3], None, ("ok", 3)),
    ("utils", "clamp", [-1, 0, 3], None, ("ok", 0)),
    ("utils", "initials", ["ada king lovelace"], None, ("ok", "AKL")),
    ("utils", "chunk", [[1, 2, 3, 4, 5], 2], None, ("ok", [[1, 2], [3, 4], [5]])),
    ("utils", "is_palindrome", ["A man, a plan, a canal: Panama"], None, ("ok", True)),
    ("utils", "is_palindrome", ["nope"], None, ("ok", False)),
    ("utils", "mean", [[1, 2, 6]], None, ("ok", 3.0)),
    ("utils", "mean", [[]], None, ("ok", 0.0)),
]


def check(trial):
    need_files(trial, "utils.py")
    work = snapshot(trial)
    tree = ast.parse((work / "utils.py").read_text(encoding="utf-8"))
    defs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in NAMES:
        node = defs.get(name)
        if node is None:
            fail("%s is gone" % name)
        args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
        if not ast.get_docstring(node) or node.returns is None or any(a.annotation is None for a in args):
            fail("%s still lacks a docstring or an annotation" % name)
    return "all 5 documented and %s" % check_cases(work, CASES, "behaviour")


if __name__ == "__main__":
    main_guard(check)
