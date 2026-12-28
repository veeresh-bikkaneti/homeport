"""No test reads or writes your data folder. Importing this module installs the guard for the rest of the run.

HOMEPORT_HOME points at a temp folder, a new one for every test, so a ledger row one test writes can't
surprise the next. A test that needs a folder of its own still passes env= or home=.
"""

import atexit
import functools
import itertools
import os
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="homeport-tests-"))
_numbers = itertools.count()


def _new_folder():
    os.environ["HOMEPORT_HOME"] = str(ROOT / str(next(_numbers)))
    os.environ.pop("ANTIGRAVITY_LOCAL_HOME", None)


def _install():
    atexit.register(shutil.rmtree, ROOT, ignore_errors=True)
    _new_folder()
    original = unittest.TestCase._callSetUp

    @functools.wraps(original)
    def inner(case):
        _new_folder()
        return original(case)

    unittest.TestCase._callSetUp = inner


_install()
