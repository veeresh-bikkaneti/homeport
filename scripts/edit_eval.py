"""Driver for the Homeport edit eval: the oracle selftest and the summary of a finished run.

  python scripts/edit_eval.py --selftest [--suite DIR]   check every task's oracle, with no model
  python scripts/edit_eval.py --arms A,B --out DIR       run the missing trials, one at a time
  python scripts/edit_eval.py --summary --out DIR        print the aggregates of DIR/results.jsonl as JSON

Each oracle is run twice: on a copy of `start/` (must fail, exit 1) and on `start/` plus `oracle/reference/`
(must pass, exit 0). Children go through agl.platform.process, the one place this repo runs commands.
"""
import argparse
import json
import random
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agl.core import eval_score  # noqa: E402
from agl.platform import process  # noqa: E402
from edit_eval_trial import InfraError, oracle, run_trial  # noqa: E402

DEFAULT_SUITE = REPO / "evals" / "edit_suite"
SCRATCH = REPO / "workspace" / "edit-eval"  # gitignored, and ruff skips it
WORKERS = 4
RESULTS = "results.jsonl"


def _task_dirs(suite):
    """Task folders (each holds meta.json), in numeric order: T1, T2, ... T10."""
    dirs = [p for p in Path(suite).resolve().iterdir() if p.is_dir() and (p / "meta.json").is_file()]
    return sorted(dirs, key=lambda p: (len(p.name), p.name))


def _materialize(task_dir, trial_dir, with_reference):
    """Copy start/ into trial_dir/ws, and lay the reference over it when asked. Returns the ws path."""
    ws = trial_dir / "ws"
    shutil.copytree(task_dir / "start", ws, ignore=shutil.ignore_patterns(".gitkeep"))
    if with_reference:
        reference = task_dir / "oracle" / "reference"
        for src in (p for p in reference.rglob("*") if p.is_file()):
            rel = src.relative_to(reference)
            name = rel.name[:-len(".txt")] if rel.name.endswith(".py.txt") else rel.name
            target = ws / rel.parent / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
    return ws


def _first_line(text):
    lines = [line for line in text.splitlines() if line.strip()]
    return lines[0][:100] if lines else ""


def _selftest_task(task_dir, run_root):
    """(ok, one-line report) for one task: the start must fail and the reference must pass."""
    tid = task_dir.name
    start_trial = run_root / f"{tid}-start"
    start_code, start_out = oracle(task_dir, _materialize(task_dir, start_trial, with_reference=False))
    ref_trial = run_root / f"{tid}-reference"
    ref_code, ref_out = oracle(task_dir, _materialize(task_dir, ref_trial, with_reference=True))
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


def _pick(suite, wanted):
    dirs = _task_dirs(suite)
    if wanted == "all":
        return dirs
    names = wanted.split(",")
    unknown = set(names) - {d.name for d in dirs}
    if unknown:
        raise SystemExit(f"unknown tasks: {sorted(unknown)}")
    return [d for d in dirs if d.name in names]


def _same_setup(out, setup):
    """False when this run folder already holds rows made with another model, timeout or commit."""
    path = out / "run.json"
    if not (out / RESULTS).is_file() or not path.is_file():
        return True
    old = json.loads(path.read_text(encoding="utf-8"))
    return all(old.get(key) == value for key, value in setup.items())


def run(args):
    """Run every missing trial, one at a time, in a seeded order, appending a row after each."""
    if (REPO / ".env").exists():
        sys.stdout.write(f"refusing to start: {REPO / '.env'} would be read by code_agent.py\n")
        return 2
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    tasks = {d.name: d for d in _pick(args.suite, args.tasks)}
    arms = args.arms.split(",")
    order = eval_score.missing_trials(read_rows(out), list(tasks), arms, args.trials)
    random.Random(args.seed).shuffle(order)
    opts = {"model": args.model, "base_url": args.base_url, "timeout": args.timeout}
    if "L" in arms:
        if not args.litert_model:
            sys.stdout.write("arm L needs --litert-model PATH\n")
            return 2
        opts.update(litert_model=str(Path(args.litert_model).resolve()), litert_backend=args.litert_backend,
                    litert_cache=str(out.parent / "cache"))
    head = process.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, encoding="utf-8")
    setup = {**opts, "commit": head.stdout.strip()}
    if not _same_setup(out, setup):
        sys.stdout.write(f"refusing to mix runs: {out} has rows from another setup; use a new --out\n")
        return 2
    (out / "run.json").write_text(json.dumps(
        {**setup, "seed": args.seed, "arms": arms, "trials": args.trials, "order": order}, indent=2),
        encoding="utf-8")
    for done, (task, arm, number) in enumerate(order, 1):
        try:
            row = run_trial(tasks[task], arm, number, out, opts)
        except InfraError as error:
            sys.stdout.write(f"stopped, no row written for {task} {arm} {number}: {error}\n")
            return 3
        with (out / RESULTS).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        sys.stdout.write(f"[{done}/{len(order)}] {task} {arm} {number}: "
                         f"{'pass' if row['passed'] else row['error_class']} {row['seconds']}s "
                         f"outside={len(row['outside_writes'])}\n")
        sys.stdout.flush()
    return 0


def _parser():
    parser = argparse.ArgumentParser(description="Homeport edit eval driver")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--selftest", action="store_true", help="check every oracle with no model")
    mode.add_argument("--summary", action="store_true", help="print aggregates from DIR/results.jsonl")
    mode.add_argument("--arms", help="run trials for these arms, for example A,B")
    parser.add_argument("--model", default="qwen2.5:14b-ctx16k")
    parser.add_argument("--base-url", default="http://localhost:11434/v1")
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--tasks", default="all")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--suite", default=str(DEFAULT_SUITE), help="task folder (default evals/edit_suite)")
    parser.add_argument("--litert-model", help="arm L: path to the .litertlm file")
    parser.add_argument("--litert-backend", default="npu", choices=("npu", "gpu", "cpu"))
    parser.add_argument("--out", help="run folder for --arms and --summary")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    if args.selftest:
        return selftest(args.suite)
    if not args.out:
        sys.stdout.write("--summary and --arms need --out DIR\n")
        return 2
    return summary(args.out) if args.summary else run(args)


if __name__ == "__main__":
    sys.exit(main())
