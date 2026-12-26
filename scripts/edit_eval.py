"""Driver for the Homeport edit eval: the oracle selftest and the summary of a finished run.

  python scripts/edit_eval.py --selftest [--suite DIR]   check every task's oracle, with no model
  python scripts/edit_eval.py --summary --out DIR        print the aggregates of DIR/results.jsonl as JSON

Each oracle is run twice: on a copy of `start/` (must fail, exit 1) and on `start/` plus `oracle/reference/`
(must pass, exit 0). Children go through agl.platform.process, the one place this repo runs commands.
"""
import argparse
import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agl.core import eval_score  # noqa: E402
from agl.platform import process  # noqa: E402

DEFAULT_SUITE = REPO / "evals" / "edit_suite"
SCRATCH = REPO / ".claude-tmp" / "edit-eval"
ORACLE_TIMEOUT = 20  # seconds; the oracle itself promises to finish in 20 s
WORKERS = 4
RESULTS = "results.jsonl"


def _task_dirs(suite):
    """Task folders (each holds meta.json), in numeric order: T1, T2, ... T10."""
    dirs = [p for p in Path(suite).resolve().iterdir() if p.is_dir() and (p / "meta.json").is_file()]
    return sorted(dirs, key=lambda p: (len(p.name), p.name))


def _materialize(task_dir, trial_dir, with_reference):
    """Copy start/ into trial_dir/ws, and lay the reference over it when asked. Returns the ws path."""
    ws = trial_dir / "ws"
    shutil.copytree(task_dir / "start", ws)
    if with_reference:
        reference = task_dir / "oracle" / "reference"
        for src in (p for p in reference.rglob("*") if p.is_file()):
            rel = src.relative_to(reference)
            name = rel.name[:-len(".txt")] if rel.name.endswith(".py.txt") else rel.name
            target = ws / rel.parent / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
    return ws


def _run_oracle(task_dir, trial_dir):
    """(exit code, output) of the task's oracle on trial_dir. A hang counts as exit None."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = process.run([sys.executable, str(task_dir / "oracle" / "check.py"), str(trial_dir)],
                           cwd=str(trial_dir), stdin=process.DEVNULL, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=ORACLE_TIMEOUT, env=env,
                           creationflags=process.CREATE_NO_WINDOW)
    except process.TimeoutExpired:
        return None, "oracle timed out"
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _first_line(text):
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[0][:100] if lines else ""


def _selftest_task(task_dir, run_root):
    """(ok, one-line report) for one task: the start must fail and the reference must pass."""
    tid = task_dir.name
    start_trial = run_root / f"{tid}-start"
    _materialize(task_dir, start_trial, with_reference=False)
    start_code, start_out = _run_oracle(task_dir, start_trial)
    ref_trial = run_root / f"{tid}-reference"
    _materialize(task_dir, ref_trial, with_reference=True)
    ref_code, ref_out = _run_oracle(task_dir, ref_trial)
    ok = start_code == 1 and ref_code == 0
    verdict = "ok" if ok else "WRONG"
    return ok, (f"{tid} {verdict}: start exit={start_code} ({_first_line(start_out)}), "
                f"reference exit={ref_code} ({_first_line(ref_out)})")


def selftest(suite):
    """Print one line per task; exit 1 when any oracle gives the wrong answer or there are no tasks."""
    tasks = _task_dirs(suite)
    if not tasks:
        sys.stdout.write(f"no task folders with meta.json in {suite}\n")
        return 1
    run_root = SCRATCH / f"selftest-{time.strftime('%Y%m%d-%H%M%S')}"
    run_root.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda t: _selftest_task(t, run_root), tasks))
    for _, line in results:
        sys.stdout.write(line + "\n")
    all_ok = all(ok for ok, _ in results)
    sys.stdout.write(f"selftest {'passed' if all_ok else 'FAILED'}: {len(results)} tasks\n")
    return 0 if all_ok else 1


def read_rows(out_dir):
    """Rows from DIR/results.jsonl; a missing file is an empty run."""
    path = Path(out_dir) / RESULTS
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def summary(out_dir):
    """Print the aggregates of a finished run as JSON."""
    rows = read_rows(out_dir)
    sys.stdout.write(json.dumps(eval_score.aggregate(rows), indent=2, sort_keys=True) + "\n")
    return 0


def _parser():
    parser = argparse.ArgumentParser(description="Homeport edit eval driver")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selftest", action="store_true", help="check every oracle with no model")
    mode.add_argument("--summary", action="store_true", help="print aggregates from DIR/results.jsonl")
    parser.add_argument("--suite", default=str(DEFAULT_SUITE), help="task folder (default evals/edit_suite)")
    parser.add_argument("--out", help="run folder for --summary")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    if args.selftest:
        return selftest(args.suite)
    if not args.out:
        sys.stdout.write("--summary needs --out DIR\n")
        return 2
    return summary(args.out)


if __name__ == "__main__":
    sys.exit(main())
