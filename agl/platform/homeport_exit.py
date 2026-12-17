"""How a stopped Homeport process ends. A stop must end the process, so nothing left behind can keep it alive:
a read still in flight, a library's worker thread, or a step that never returns.
"""
import os
import sys
import threading
import time

STOP_DEADLINE_S = 95  # answers in flight (30) plus the index save (60) plus a little; `homeport.py stop` looks for 100


def end_process(code, exit_fn=None):
    """Flush what was printed, then end the process at once with `code`. A plain return would wait for every
    non-daemon thread, and one that never ends keeps a stopped Homeport running."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.flush()
        except (OSError, ValueError):
            pass
    (exit_fn or os._exit)(code if isinstance(code, int) else 0)


def exit_later(seconds=STOP_DEADLINE_S, before=None, exit_fn=None):
    """A daemon timer that ends the process after `seconds` unless cancelled. `before` (deleting the state
    file) runs first, so a stop that ran out of time still leaves no Homeport behind. Returns the timer."""
    def fire():
        try:
            if before is not None:
                before()
        except Exception:  # the exit below must happen whatever the cleanup does
            pass
        trace("deadline", seconds)
        end_process(0, exit_fn)
    timer = threading.Timer(seconds, fire)
    timer.daemon = True
    timer.start()
    return timer


def trace(step, seconds, stream=None):
    """One line per stopping step on stderr, which a background Homeport sends to its start log."""
    target = stream if stream is not None else sys.stderr
    if target is None:
        return
    try:
        target.write(f"{time.strftime('%H:%M:%S')} stop step {step}: {seconds:.1f}s\n")
        target.flush()
    except (OSError, ValueError):
        pass
