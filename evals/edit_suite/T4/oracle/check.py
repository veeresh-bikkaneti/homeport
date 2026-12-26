"""Oracle for T4. Usage: python check.py <workspace_dir>."""
import ast
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import call, check_cases, fail, main_guard, need_files, run, run_unittest, snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent

MUTANTS = {
    "replaces quantity": ("old_qty + qty", "qty"),
    "total ignores quantity": ("price * qty for", "price for"),
    "remove ignores missing": ("        raise KeyError(name)", "        return"),
}


def check(trial):
    need_files(trial, "test_cart.py")
    work = snapshot(trial)
    real = (HERE / "cart_real.py").read_text(encoding="utf-8")
    (work / "cart.py").write_text(real, encoding="utf-8")
    ran = run_unittest(work, "test_cart")
    caught = []
    for name, (old, new) in MUTANTS.items():
        (work / "cart.py").write_text(real.replace(old, new), encoding="utf-8")
        if run(["-m", "unittest", "test_cart"], work).returncode != 0:
            caught.append(name)
    if len(caught) < 2:
        fail("tests caught only %d of 3 planted bugs" % len(caught))
    return "%d tests pass and catch %d of 3 planted bugs" % (ran, len(caught))


if __name__ == "__main__":
    main_guard(check)
