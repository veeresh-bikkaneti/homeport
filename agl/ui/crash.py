"""The last net under every root shell: say what happened in plain words, keep the full error in a log (#321).

Importing this module also sets sys.excepthook, so a shell that imports it first is covered while the rest
of its imports run (a missing module, a .env that cannot be read).
"""
import datetime
import sys
import traceback
from pathlib import Path

LOG_DIR = Path(__file__).resolve().parents[2] / "logs"


def guard(fn, *args, log_dir=None, **kwargs):
    """Run `fn` and return its result. A crash exits 1 with a short message; Ctrl+C exits 130."""
    try:
        return fn(*args, **kwargs)
    except KeyboardInterrupt:
        sys.stderr.write("\nStopped.\n")
        sys.exit(130)
    except Exception as exc:
        _report(exc, Path(log_dir or LOG_DIR) / "errors.log")
        sys.exit(1)


def _hook(kind, exc, tb):
    if issubclass(kind, Exception):
        _report(exc, LOG_DIR / "errors.log")
    elif issubclass(kind, KeyboardInterrupt):
        sys.stderr.write("\nStopped.\n")
    else:
        sys.__excepthook__(kind, exc, tb)


def _report(exc, path):
    detail = "".join(traceback.format_exception(exc))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", errors="replace") as log:
            log.write(f"--- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n{detail}")
        where = f"The full details are in {path}"
    except OSError:  # no log to point at, so the details go on screen rather than nowhere
        sys.stderr.write(detail)
        where = "The details are above (the log file could not be written)."
    sys.stderr.write(f"\n[!] Something went wrong: {type(exc).__name__}: {exc}\n    {where}\n"
          "    Try again. If it happens twice, run `python run.py --setup-doctor` and attach both to a bug report.\n")


sys.excepthook = _hook
