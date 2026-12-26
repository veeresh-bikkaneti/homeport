"""Oracle for T1 (slugify). Usage: python check.py <trial_dir>."""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from oracle_lib import check_cases, main_guard, need_files, snapshot  # noqa: E402

CASES = [
    ("Hello World", "hello-world"),
    ("  Hello,   World!  ", "hello-world"),
    ("Café au lait", "cafe-au-lait"),
    ("Crème brûlée", "creme-brulee"),
    ("Ñandú", "nandu"),
    ("Ça va?", "ca-va"),
    ("naïve—café", "naivecafe"),
    ("Straße", "strae"),
    ("☃ snow ☃", "snow"),
    ("under_score and dash-ed", "under-score-and-dash-ed"),
    ("Version 2.0 (beta)", "version-2-0-beta"),
    ("!!!", ""),
]


def check(trial):
    need_files(trial, "slugify.py")
    cases = [("slugify", "slugify", [text], None, ("ok", want)) for text, want in CASES]
    return check_cases(snapshot(trial), cases, "slugify")


if __name__ == "__main__":
    main_guard(check)
