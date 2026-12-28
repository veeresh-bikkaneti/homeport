"""The Windows entry files say what to try next and hold the window open when Python fails (#321)."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def text(name, root=ROOT):
    return (root / name).read_text(encoding="utf-8")


class AFailedStepCanBeRead(unittest.TestCase):
    def test_run_bat_names_the_next_step_and_waits(self):
        end = text("run.bat").split("\n:end\n")[1]
        self.assertIn("--setup-doctor", end)
        self.assertIn("\npause\n", end)

    def test_setup_bat_stops_at_each_failed_step_instead_of_saying_complete(self):
        source = text("setup.bat")
        self.assertEqual(source.count("goto :failed"), 3)
        self.assertIn("\npause\n", source.split("\n:failed\n")[1])

    def test_run_ps1_sends_every_python_exit_through_the_hint(self):
        source = text("run.ps1")
        self.assertEqual(source.count("Stop-WithHint $LASTEXITCODE"), 2)
        self.assertNotIn("\n    exit $LASTEXITCODE", source)
        self.assertNotIn("\nexit $LASTEXITCODE", source)


if __name__ == "__main__":
    unittest.main()
