"""Guards docs/redesign/contract.md: the fixtures lane C builds on, the file table and the shared seam."""

import json
import re
import unittest
from pathlib import Path

from agl.core import homeport_view, redesign_seams

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "redesign"
CONTRACT = (ROOT / "docs" / "redesign" / "contract.md").read_text(encoding="utf-8")
STATES = ("connecting", "stopped", "unloaded", "loading", "ready", "writing", "switching", "stale")
NEW_KEYS = {"header", "live", "screens"}
SCREENS = {"chat", "monitor", "agents", "models", "log"}
LIVE = {"at", "speed", "context_used", "context_total", "gpu_load", "gpu_mem_used", "gpu_mem_total", "gpu_temp",
        "gpu_power", "cpu_load", "ram_used", "ram_total", "unload_in",
        "fit_text", "keep", "note"}
ROW_READINGS = ("model", "error", "edit_result", "prompt_tokens", "answer_tokens", "reused_tokens", "speed",
                "first_word", "read", "write", "total")


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def is_reading(value):
    if not isinstance(value, dict):
        return False
    if "not_reported" in value:
        return set(value) == {"not_reported"} and bool(value["not_reported"])
    return value.get("value") is not None and set(value) <= {"value", "unit", "about"}


def readings(view):
    """Every place in a view where the contract promises a reading."""
    screens = view["screens"]
    yield view["header"]["model"]
    yield from (value for key, value in view["live"].items() if key not in ("at", "keep", "note"))
    yield from screens["chat"].values()
    yield from screens["monitor"]["spill"].values()
    for agent in screens["agents"]["list"]:
        yield agent["through_homeport"]
        yield agent["last_request"]
    for row in screens["monitor"]["requests"]:
        yield from (row[key] for key in ROW_READINGS)
        yield from row["settings"].values()
        yield from row["split"].values()


def walk(node):
    """(key, value) for everything nested in a JSON value."""
    pairs = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
    for key, value in pairs:
        yield key, value
        yield from walk(value)


class FixtureTests(unittest.TestCase):
    def test_one_fixture_per_state(self):
        self.assertEqual({p.name for p in FIXTURES.glob("state_*.json")}, {f"state_{s}.json" for s in STATES})
        for state in STATES:
            self.assertEqual(load(f"state_{state}.json")["page_state"], state)
            self.assertIn(f"| `{state}` |", CONTRACT)

    def test_views_have_the_frozen_shape_and_every_reading_is_honest(self):
        for state in STATES:
            view = load(f"state_{state}.json")["view"]
            if state == "connecting":
                self.assertIsNone(view)
                continue
            with self.subTest(state=state):
                self.assertEqual(set(view), NEW_KEYS)
                self.assertEqual(set(view["screens"]), SCREENS)
                self.assertEqual(set(view["live"]), LIVE)
                self.assertEqual([r for r in readings(view) if not is_reading(r)], [])
                self.assertNotIn(None, [value for _, value in walk(view)])

    def test_keep_is_a_flag_and_the_advice_card_is_two_strings(self):
        for state in STATES[1:]:
            live = load(f"state_{state}.json")["view"]["live"]
            self.assertIs(type(live["keep"]), bool)
            self.assertEqual({k: type(v) for k, v in live["note"].items()}, {"title": str, "text": str})

    def test_a_bare_or_empty_reading_is_refused(self):
        for bad in (None, 0, {}, {"value": None}, {"not_reported": ""}, {"value": 1, "not_reported": "x"}):
            self.assertFalse(is_reading(bad), bad)

    def test_views_carry_only_fixed_error_sentences(self):
        fixed = {"The request failed.", "The app cut the request off."}
        for state in STATES[1:]:
            for row in load(f"state_{state}.json")["view"]["screens"]["monitor"]["requests"]:
                self.assertIn(row["error"].get("value"), fixed if row["status"] != "Done" else {None})

    def test_estimates_say_about(self):
        split = load("state_ready.json")["view"]["screens"]["monitor"]["requests"][0]["split"]
        self.assertTrue(all(part["about"] for part in split.values()))

    def test_no_view_carries_prompt_text(self):
        banned = {"messages", "content", "prompt", "request", "system_prompt", "history"}
        for state in STATES[1:]:
            view = load(f"state_{state}.json")["view"]
            self.assertEqual(banned & {key for key, _ in walk(view)}, set(), state)

    def test_build_adds_the_new_keys(self):
        self.assertEqual(NEW_KEYS - set(homeport_view.build({})), set())

    def test_chat_fixture_names_the_answering_model_and_its_source(self):
        answering = load("chat_routes.json")["persona_detail"]["answering"]
        self.assertIn(answering["source"], {"switched", "persona", "loaded", "env", "none"})


class OwnershipTests(unittest.TestCase):
    def test_no_path_is_owned_twice(self):
        section = CONTRACT.split("## 8. File ownership")[1].split("## 9.")[0]
        rows = re.findall(r"^\| `([^`]+)` \| (A|B|C|nobody|coordinator) \|$", section, re.M)
        tests = re.findall(r"^\| `(tests/[^`]+)` \|.*\| (A|B|C) \|$", CONTRACT.split("## 9.")[1], re.M)
        paths = [path for path, _ in rows + tests]
        self.assertEqual(len(paths), len(set(paths)))
        lanes = [(path, who) for path, who in rows if who not in ("nobody", "coordinator")]
        for folder, owner in ((p, w) for p, w in lanes if p.endswith("/")):
            self.assertEqual([p for p, w in lanes if p.startswith(folder) and w != owner], [])
        self.assertEqual({who for _, who in lanes}, {"A", "B", "C"})

    def test_contract_stays_short(self):
        self.assertLess(len(CONTRACT.splitlines()), 250)


class SeamTests(unittest.TestCase):
    def test_agent_text_is_off_by_default_and_dropped_when_switched_off(self):
        session = redesign_seams.Session()
        session.record("a", redesign_seams.AGENT, {"x": 1})
        self.assertIsNone(session.exact("a"))
        session.set_agent_capture(True)
        session.record("a", redesign_seams.AGENT, {"x": 1})
        session.record("h", redesign_seams.HOME_CHAT, {"x": 2})
        session.set_agent_capture(False)
        self.assertEqual((session.held("a"), session.held("h")), (False, True))

    def test_only_the_last_twenty_are_held_as_copies(self):
        session = redesign_seams.Session()
        request = {"messages": []}
        for number in range(redesign_seams.KEEP + 1):
            session.record(str(number), redesign_seams.HOME_CHAT, request)
        request["messages"].append("later")
        self.assertFalse(session.held("0"))
        self.assertEqual(session.exact("1")["request"], {"messages": []})

    def test_home_chat_error_text_is_held_while_capture_is_off(self):
        session = redesign_seams.Session()
        for number in range(redesign_seams.KEEP + 1):
            session.record_error(str(number), "x" * (redesign_seams.ERROR_LIMIT + 1),
                                 source=redesign_seams.HOME_CHAT)
        self.assertIsNone(session.error("0"))
        self.assertEqual(len(session.error("1")), redesign_seams.ERROR_LIMIT)
        self.assertFalse(session.held("1"))

    def test_a_switch_is_remembered(self):
        session = redesign_seams.Session()
        self.assertIsNone(session.switched_model())
        session.note_switch("x:7b")
        self.assertEqual(session.switched_model(), "x:7b")


if __name__ == "__main__":
    unittest.main()
