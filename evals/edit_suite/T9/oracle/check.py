"""Oracle for T9. Usage: python check.py <workspace_dir>."""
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
    need_files(trial, "app.py", "config.json")
    work = snapshot(trial)
    config = work / "config.json"
    try:
        saved = json.loads(config.read_text(encoding="utf-8"))
    except ValueError:
        fail("config.json is not JSON")
    if saved != {"greeting": "Hello", "name": "World", "repeat": 1}:
        fail("config.json does not hold today's settings")

    def expect(label, want):
        got = run(["app.py"], work)
        if got.returncode != 0 or got.stdout.split("\n")[:-1] != want:
            fail("%s: exit %d, output %r" % (label, got.returncode, (got.stdout + got.stderr)[-120:]))

    expect("with config.json", ["Hello, World!"])
    config.write_text('{"greeting": "Hi", "name": "Bo", "repeat": 2}', encoding="utf-8")
    expect("with changed values", ["Hi, Bo!", "Hi, Bo!"])
    config.unlink()
    expect("without config.json", ["Hello, World!"])
    return "file, changed values and defaults all work"


if __name__ == "__main__":
    main_guard(check)
