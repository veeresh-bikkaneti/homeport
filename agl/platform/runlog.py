"""Copy everything run.py prints into logs/run-<date>.log, so "what did it just say?" has an answer afterwards.

The screen gets the text exactly as printed. The log gets each line with an HH:MM:SS stamp and colour codes removed.
The wrapper hands every other attribute (isatty, encoding, reconfigure) to the real stream, so run.py's
"is this a real terminal?" check still sees the truth. If the log file cannot be opened we just don't log.
"""
import contextlib
import datetime
import os
import re
import sys


_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _stamp_line(line):
    """One log line: HH:MM:SS, then the text with colour codes removed. Blank lines stay blank.
    was _stamp: renamed so one name means one thing (ledger._stamp_epoch stamps an epoch)."""
    clean = _ANSI.sub("", line).rstrip("\r")
    if not clean.strip():
        return ""
    return f"{datetime.datetime.now():%H:%M:%S} {clean}"


class _Tee:
    def __init__(self, stream, log):
        self._stream = stream
        self._log = log
        self._partial = ""

    def write(self, text):
        n = self._stream.write(text)  # the screen gets the text exactly as printed
        try:
            self._partial += text
            while "\n" in self._partial:
                line, self._partial = self._partial.split("\n", 1)
                self._log.write(_stamp_line(line) + "\n")
            self._log.flush()
        except Exception:
            pass  # the log is a courtesy; never break the run over it
        return n

    def flush(self):
        try:
            if self._partial:  # a prompt with no newline (input()) still gets its line in the log
                self._log.write(_stamp_line(self._partial) + "\n")
                self._partial = ""
            self._log.flush()
        except Exception:
            pass
        self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def log_path(log_dir, today=None):
    day = (today or datetime.date.today()).isoformat()
    return os.path.join(log_dir, f"run-{day}.log")


_shared_log = None  # the tee's open log file while a tee block is active; file_logging writes through it


@contextlib.contextmanager
def tee(log_dir, today=None):
    """Mirror stdout and stderr into the day's log file for the duration of the block."""
    global _shared_log
    log = None
    try:
        os.makedirs(log_dir, exist_ok=True)
        log = open(log_path(log_dir, today), "a", encoding="utf-8")
    except OSError:
        log = None
    if log is None:
        yield None
        return
    real_out, real_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Tee(real_out, log), _Tee(real_err, log)
    _shared_log = log
    try:
        yield log.name
    finally:
        _shared_log = None
        sys.stdout, sys.stderr = real_out, real_err
        log.close()


@contextlib.contextmanager
def file_logging(log_dir, today=None):
    """Send Python logging (the SDK's tracebacks included) to the run log instead of the screen.
    Without this the SDK adds its own stderr handler on its first error and prints a wall of trace.
    If the log file cannot be opened, logging is silenced for the duration instead of reaching the screen."""
    import logging

    root = logging.getLogger()
    handler = None
    owns_file = False
    shared = _shared_log
    try:
        os.makedirs(log_dir, exist_ok=True)
        target = log_path(log_dir, today)
        if (
            shared is not None
            and not shared.closed
            and os.path.normcase(os.path.realpath(shared.name)) == os.path.normcase(os.path.realpath(target))
        ):
            handler = logging.StreamHandler(shared)  # one writer: the tee owns the file and its closing
        else:
            handler = logging.FileHandler(target, encoding="utf-8")
            owns_file = True
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
        handler.setLevel(logging.WARNING)
    except OSError:
        handler = None
    saved = root.handlers[:]
    fallback = logging.NullHandler()
    root.handlers[:] = [fallback] if handler is None else [handler]
    try:
        yield
    finally:
        root.handlers[:] = saved
        if handler is not None and owns_file:
            handler.close()
