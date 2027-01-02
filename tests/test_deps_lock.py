"""Setup installs from the hashed lock where the lock covers this computer."""

import re
import unittest
from pathlib import Path

from agl.core import deps_lock

ROOT = Path(__file__).resolve().parent.parent


class TestDepsLock(unittest.TestCase):
    def test_a_covered_computer_installs_from_the_lock_with_hashes(self):
        for system, machine in (("win32", "AMD64"), ("linux", "x86_64"), ("darwin", "arm64")):
            args, note = deps_lock.install_args(str(ROOT), (3, 12), system, machine)
            self.assertEqual(args[:2], ["--require-hashes", "-r"])
            self.assertTrue(args[2].endswith("requirements.lock"))
            self.assertIsNone(note)

    def test_an_uncovered_computer_uses_the_requirements_and_says_so(self):
        for version, system, machine in (((3, 11), "linux", "x86_64"), ((3, 12), "darwin", "x86_64")):
            args, note = deps_lock.install_args(str(ROOT), version, system, machine)
            self.assertTrue(args[1].endswith("requirements.txt"))
            self.assertIn("without hash checks", note)

    def test_every_requirement_is_in_the_lock_and_every_pin_is_hashed(self):
        lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
        for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").split():
            self.assertIn(line, lock)
        pins = [block for block in re.split(r"\n(?=\S)", lock) if "==" in block and not block.startswith("#")]
        self.assertGreater(len(pins), 30)
        self.assertEqual([p for p in pins if "--hash=sha256:" not in p], [])
