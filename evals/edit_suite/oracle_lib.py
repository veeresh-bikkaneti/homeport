"""Shared helpers for the edit-suite oracles (standard library only).

Every oracle runs its child processes on a temp copy of the trial, so nothing
is written inside the trial folder.
"""
import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
PY = sys.executable
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


class Fail(Exception):
    """A reason the workspace fails. The message follows FAIL:."""


def fail(reason):
    raise Fail(reason)


def _temp_dir(prefix):
    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    atexit.register(shutil.rmtree, str(tmp), True)
    return tmp


def snapshot(trial):
    """Copy the trial into a temp folder and return the copy's path."""
    dest = _temp_dir("oracle_") / "w"
    shutil.copytree(trial, dest, ignore=shutil.ignore_patterns("__pycache__", ".git"))
    return dest


def scratch_dir():
    return _temp_dir("oracle_in_")


def run(args, cwd, stdin=None, timeout=4):
    """Run the interpreter with args in cwd. A hang is a FAIL, never a stall."""
    try:
        return subprocess.run(
            [PY, *[str(a) for a in args]], cwd=str(cwd), input=stdin,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=ENV,
        )
    except subprocess.TimeoutExpired:
        fail("a command timed out after %d s" % timeout)


def last_line(text):
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return lines[-1][:160] if lines else "(no output)"


DRIVER = r'''
import contextlib, importlib, io, json, sys
specs = json.load(sys.stdin)
out = []
sink = io.StringIO()
for spec in specs:
    try:
        with contextlib.redirect_stdout(sink):
            fn = getattr(importlib.import_module(spec["module"]), spec["fn"])
            out.append({"ok": fn(*spec.get("args", []), **spec.get("kwargs", {}))})
    except BaseException as exc:
        out.append({"err": type(exc).__name__})
sys.stdout.write(json.dumps(out, default=repr))
'''


def call(work, specs):
    """Call module.fn(*args, **kwargs) for each spec in one child process."""
    p = run(["-c", DRIVER], work, stdin=json.dumps(specs))
    if p.returncode != 0:
        fail("could not run the code: " + last_line(p.stderr))
    try:
        return json.loads(p.stdout)
    except ValueError:
        fail("could not read results from the code")


def check_cases(work, cases, label):
    """cases: (module, fn, args, kwargs or None, want).

    want is ("ok", value) or ("err", ExceptionName). Values compare as JSON.
    """
    specs = [{"module": m, "fn": f, "args": a, "kwargs": k or {}} for m, f, a, k, _ in cases]
    got = call(work, specs)
    bad = []
    for (m, f, a, k, want), g in zip(cases, got):
        if want[0] == "err":
            good = g == {"err": want[1]}
        else:
            good = "ok" in g and g["ok"] == want[1]
        if not good:
            bad.append("%s.%s(%s) gave %s, want %s" % (
                m, f, json.dumps(a)[:80], json.dumps(g)[:80], json.dumps(want)[:80]))
    if bad:
        fail("%d of %d %s checks wrong; first: %s" % (len(bad), len(cases), label, bad[0]))
    return "%d %s checks" % (len(cases), label)


def need_files(trial, *names):
    for name in names:
        if not (trial / name).is_file():
            fail("%s is missing from the workspace" % name)


def run_unittest(work, module):
    """Run python -m unittest module in work; return how many tests ran."""
    p = run(["-m", "unittest", module], work)
    if p.returncode != 0:
        fail("%s failed: %s" % (module, last_line(p.stderr)))
    m = re.search(r"Ran (\d+) test", p.stderr)
    ran = int(m.group(1)) if m else 0
    if ran == 0:
        fail("%s ran no tests" % module)
    return ran


def main_guard(check):
    if len(sys.argv) != 2:
        print("FAIL: usage: check.py <trial_dir>")
        sys.exit(1)
    trial = Path(sys.argv[1]).resolve()
    if not trial.is_dir():
        print("FAIL: trial folder not found")
        sys.exit(1)
    try:
        summary = check(trial)
    except Fail as exc:
        print("FAIL: " + str(exc))
        sys.exit(1)
    except Exception as exc:  # any surprise is a FAIL, never a traceback
        print("FAIL: oracle could not check the workspace (%s)" % type(exc).__name__)
        sys.exit(1)
    print("PASS: " + summary)
    sys.exit(0)
