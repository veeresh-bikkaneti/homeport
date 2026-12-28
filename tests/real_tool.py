"""No test starts a real program unless it is marked @real_tool.

Importing this module installs the guard for the rest of the run. CI runs the marked tests. To skip
them on your own PC, set AGL_SKIP_REAL_TOOLS=1.
"""

import contextlib
import functools
import os
import sys
import unittest

import data_home  # noqa: F401  (a test's data folder is guarded wherever real programs are)

SKIP_ENV = "AGL_SKIP_REAL_TOOLS"
# event name -> which audit argument names the program
EVENTS = {"subprocess.Popen": 1, "os.system": 0, "os.startfile": 0, "os.exec": 0, "os.spawn": 1, "os.posix_spawn": 0}

offences = []
_allowed = [0]


class RealProcessStart(RuntimeError):
    """An unmarked test tried to start a real program."""


def _audit(event, args):
    if event in EVENTS and not _allowed[0]:
        what = f"{event}: {args[EVENTS[event]]}"
        offences.append(what)
        raise RealProcessStart(f"{what} (use a fake, or mark the test @real_tool)")


@contextlib.contextmanager
def _allow():
    _allowed[0] += 1
    try:
        yield
    finally:
        _allowed[0] -= 1


def _wrap(func):
    @functools.wraps(func)
    def inner(*args, **kwargs):
        with _allow():
            return func(*args, **kwargs)
    return inner


def real_tool(target):
    """Mark a test or TestCase whose whole point is the real tool."""
    if isinstance(target, type):
        target.run = _wrap(target.run)
        for name in ("setUpClass", "tearDownClass"):
            if name in vars(target):
                setattr(target, name, classmethod(_wrap(vars(target)[name].__func__)))
    else:
        target = _wrap(target)
    skip = os.environ.get(SKIP_ENV) == "1"
    return unittest.skipIf(skip, f"starts a real program ({SKIP_ENV}=1)")(target)


def _install():
    """Also fail a test that swallowed the refusal, since probes like to catch everything."""
    sys.addaudithook(_audit)
    call = unittest.TestCase._callTestMethod

    def checked(case, method):
        seen = len(offences)
        call(case, method)
        if offences[seen:]:
            case.fail("unmarked real process start: " + "; ".join(offences[seen:]))

    unittest.TestCase._callTestMethod = checked


_install()
