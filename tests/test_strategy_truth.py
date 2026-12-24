"""Strategy truth: the same vision and mission everywhere, and no diagram that makes allow_all the default.

Vision and Mission are one sentence each. README, the product spec and the roadmap must say the same words
(the first letter may differ in case, because the roadmap starts its bullets with capitals). A diagram may
mention allow_all only with its condition: that is the autonomous switch, not the default."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STRATEGY_DOCS = [ROOT / "README.md", ROOT / "docs" / "PRODUCT_SPEC.md", ROOT / "docs" / "ROADMAP.md"]
DIAGRAMS = sorted((ROOT / "docs" / "diagrams").glob("*.json"))


def _labelled_value(text, label):
    """The text after `Label:` on the first line that has it, with blockquote, bullet and bold marks removed."""
    for raw in text.splitlines():
        line = re.sub(r"^(?:>\s*)+", "", raw.strip())
        line = re.sub(r"^-\s+", "", line).replace("**", "")
        if line.startswith(label + ":"):
            return line[len(label) + 1:].strip()
    return None


def _same_words(value):
    """Ignore only the case of the first letter."""
    return value[:1].lower() + value[1:] if value else value


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)


class VisionAndMission(unittest.TestCase):
    def _values(self, label):
        found = {}
        for path in STRATEGY_DOCS:
            value = _labelled_value(path.read_text(encoding="utf-8"), label)
            self.assertIsNotNone(value, f"{path.relative_to(ROOT)} has no {label} line")
            found[path.relative_to(ROOT).as_posix()] = _same_words(value)
        return found

    def test_vision_is_the_same_in_every_strategy_doc(self):
        values = self._values("Vision")
        self.assertEqual(len(set(values.values())), 1, values)

    def test_mission_is_the_same_in_every_strategy_doc(self):
        values = self._values("Mission")
        self.assertEqual(len(set(values.values())), 1, values)


class DiagramAllowAll(unittest.TestCase):
    def test_diagrams_are_found(self):
        self.assertGreaterEqual(len(DIAGRAMS), 1)

    def test_allow_all_is_only_named_with_its_autonomous_condition(self):
        bad = []
        for path in DIAGRAMS:
            for text in _strings(json.loads(path.read_text(encoding="utf-8"))):
                if "allow_all" in text and "autonomous" not in text.lower():
                    bad.append(f"{path.name}: {text!r}")
        self.assertEqual(bad, [])

    def test_no_diagram_calls_allow_all_the_default(self):
        bad = []
        for path in DIAGRAMS:
            for text in _strings(json.loads(path.read_text(encoding="utf-8"))):
                if "allow_all" in text and re.search(r"\bdefault", text, re.IGNORECASE):
                    bad.append(f"{path.name}: {text!r}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
