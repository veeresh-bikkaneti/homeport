"""Oracle for T5. Usage: python check.py <workspace_dir>."""
import ast
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import call, check_cases, fail, main_guard, need_files, run, run_unittest, snapshot  # noqa: E402

HERE = Path(__file__).resolve().parent

def check(trial):
    need_files(trial, "parse_notes.py")
    work = snapshot(trial)
    shutil.copyfile(str(HERE / "notes.txt"), str(work / "notes.txt"))
    result = run(["parse_notes.py"], work)
    if result.returncode != 0:
        fail("parse_notes.py exited %d" % result.returncode)
    try:
        got = json.loads(result.stdout)
    except ValueError:
        fail("stdout is not JSON")
    want = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    if got != want:
        keys = set(want) | set(got if isinstance(got, dict) else {})
        wrong = sorted(k for k in keys if not isinstance(got, dict) or got.get(k) != want.get(k))
        fail("JSON differs at keys %s" % wrong[:5])
    return "%d keys match" % len(want)


if __name__ == "__main__":
    main_guard(check)
