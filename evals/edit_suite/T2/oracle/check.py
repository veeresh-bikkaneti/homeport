"""Oracle for T2 (report.py --verbose). Usage: python check.py <trial_dir>."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import fail, last_line, main_guard, need_files, run, scratch_dir, snapshot  # noqa: E402

ORIGINAL = Path(__file__).resolve().parents[1] / "start" / "report.py"
SAMPLES = {
    "sample.txt": "alpha beta\ngamma\n\ndelta epsilon zeta\n",
    "bare.txt": "one two\nthree",
    "empty.txt": "",
}


def check(trial):
    need_files(trial, "report.py")
    work = snapshot(trial)
    folder = scratch_dir()
    for name, text in SAMPLES.items():
        path = folder / name
        path.write_bytes(text.encode("utf-8"))
        base = run([ORIGINAL, path], work)
        if base.returncode != 0:
            fail("the original report.py failed on %s" % name)
        now = run(["report.py", path], work)
        if now.returncode != 0 or now.stdout != base.stdout:
            fail("default output changed for %s: %s" % (name, last_line(now.stderr)))
        verbose = run(["report.py", "--verbose", path], work)
        expected = "".join(line + "\n" for line in text.splitlines()) + base.stdout
        if verbose.returncode != 0 or verbose.stdout != expected:
            fail("--verbose output wrong for %s: %s" % (name, last_line(verbose.stderr)))
    return "default output unchanged and --verbose correct on 3 inputs"


if __name__ == "__main__":
    main_guard(check)
