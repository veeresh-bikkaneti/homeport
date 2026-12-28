"""Arm L with a warm model: one LiteRT engine for the whole run, a fresh conversation for every trial.

Eval-only. It runs edit_eval.py in this process and swaps the "one child per trial" step for a direct call,
so the slow part (loading the model) happens once. Load time is printed on its own line.
"""
import contextlib
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))


class _Warm:
    """Hands every caller the same loaded engine and ignores the close until the process ends."""

    def __init__(self, build):
        self.build, self.loaded = build, None

    def __call__(self, *args, **kwargs):
        return self

    def keep(self, args, kwargs):
        if self.loaded is None:
            started = time.monotonic()
            self.loaded = self.build(*args, **kwargs).__enter__()
            sys.__stdout__.write(f"engine load: {time.monotonic() - started:.1f}s\n")
            sys.__stdout__.flush()
        return contextlib.nullcontext(self.loaded)


def main():
    import litert_lm

    import edit_eval
    import edit_eval_litert
    import edit_eval_trial

    warm = _Warm(litert_lm.Engine)
    litert_lm.Engine = lambda *args, **kwargs: warm.keep(args, kwargs)

    def run_child(argv, trial, timeout):
        def give_up():
            sys.__stdout__.write(f"TIMEOUT after {timeout}s in {trial.name}; stopping, no row written\n")
            sys.__stdout__.flush()
            os._exit(4)  # a stuck native generation cannot be cancelled from Python

        os.environ.update(edit_eval_trial._child_env(trial))
        os.chdir(trial / "cwd")
        watchdog = threading.Timer(timeout, give_up)
        watchdog.start()
        started, code = time.monotonic(), 0
        sys.argv = argv[1:]
        with (trial / "transcript.txt").open("w", encoding="utf-8") as log, \
                contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            try:
                edit_eval_litert.main()
            except Exception as exc:
                sys.stdout.write(f"{type(exc).__name__}: {exc}\n")
                code = 1
        watchdog.cancel()
        os.chdir(edit_eval_trial.REPO)
        return code, False, round(time.monotonic() - started, 1)

    edit_eval_trial.run_child = run_child
    edit_eval_trial._git_status = set  # trials run in process; edits to the worktree meanwhile are not theirs
    return edit_eval.main()


if __name__ == "__main__":
    sys.exit(main())
