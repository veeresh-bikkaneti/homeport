"""The redesign's request and live facts: settings, first word, load time, split, speed and context sentences,
the advice card, the spill readings and the models' size (docs/redesign/contract.md section 3 and contract-additions.md).

Every reading is {"value", "unit"?, "about"?} or {"not_reported": reason}. Never null, never an invented zero.
"""

import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from agl.core import homeport_screens, homeport_view, requests

NOW = datetime(2026, 12, 30, 10, 0, 0, tzinfo=timezone.utc)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "redesign"
STATES = ("stopped", "unloaded", "loading", "connecting", "ready", "writing", "stale", "switching")
NEW_FACT_KEYS = ("first_word_s", "load_s", "temperature", "top_p", "max_tokens", "num_ctx", "notes_tokens", "chat_tokens")


def body(obj):
    return json.dumps(obj).encode("utf-8")


def is_reading(value):
    if not isinstance(value, dict):
        return False
    if "not_reported" in value:
        return set(value) == {"not_reported"} and bool(value["not_reported"])
    return value.get("value") is not None and set(value) <= {"value", "unit", "about"}


def chat_row(**extra):
    """A chat row as homeport_log keeps it, with the new facts only when the test adds them."""
    row = {"t": "2026-12-30T10:00:00+00:00", "agent": "aider", "endpoint": "/api/chat", "model": "qwen2.5:7b",
           "prompt": 1200, "reused": 800, "answer": 240, "read_s": 1.1, "write_s": 19.2, "status": "Done"}
    row.update(extra)
    return row


def loaded_snapshot(rows):
    return {"state": "IDLE", "model": {"name": "qwen2.5:7b", "context_length": 16384, "size": 5_100_000_000,
                                       "expires_at": "2026-12-30T10:04:00Z"},
            "vram": {"gpu_pct": 100, "spills": False},
            "gpu": {"util_pct": 0, "temp_c": 52, "vram_used_mb": 5200, "vram_total_mb": 8192},
            "requests": rows}


class SettingsFromTheForwardedBody(unittest.TestCase):
    def test_numbers_are_kept_from_options_and_the_top_level(self):
        raw = body({"model": "m", "temperature": 0.2, "options": {"top_p": 0.9, "num_predict": 300, "num_ctx": 8192}})
        self.assertEqual(requests.settings_for(raw),
                         {"temperature": 0.2, "top_p": 0.9, "max_tokens": 300, "num_ctx": 8192})

    def test_text_and_booleans_are_never_kept(self):
        raw = body({"model": "m", "temperature": "hot", "top_p": True, "max_tokens": "ten words of prompt"})
        self.assertEqual(requests.settings_for(raw), {})

    def test_unset_settings_and_a_bad_body_give_nothing(self):
        self.assertEqual(requests.settings_for(body({"model": "m"})), {})
        self.assertEqual(requests.settings_for(b"not json"), {})
        self.assertEqual(requests.settings_for(None), {})

    def test_openai_style_max_completion_tokens_is_the_max_tokens(self):
        self.assertEqual(requests.settings_for(body({"max_completion_tokens": 64})), {"max_tokens": 64})


class RowFacts(unittest.TestCase):
    def test_first_word_and_load_come_from_the_clock_and_the_final_reply(self):
        meta = {"path": "/api/chat", "model": "m", "start": 10.0, "first": 10.8, "end": 30.0, "agent": "aider",
                "cut": False, "http_status": 200, "settings": {"num_ctx": 8192}}
        final = {"eval_count": 240, "eval_duration": 19_200_000_000, "prompt_eval_count": 1200,
                 "prompt_eval_duration": 1_100_000_000, "prompt_eval_cached_count": 800, "load_duration": 100_000_000}
        row = requests.row_for(meta, final)
        self.assertEqual(row["first_word_s"], 0.8)
        self.assertEqual(row["load_s"], 0.1)
        self.assertEqual(row["num_ctx"], 8192)
        self.assertNotIn("top_p", row)

    def test_facts_that_were_not_reported_are_left_out_not_zeroed(self):
        meta = {"path": "/v1/chat/completions", "model": "m", "start": 10.0, "first": None, "end": None,
                "agent": "aider", "cut": True, "http_status": 200}
        row = requests.row_for(meta, {"usage": {"prompt_tokens": 5, "completion_tokens": 2}})
        for key in ("first_word_s", "load_s", "temperature", "max_tokens", "notes_tokens"):
            self.assertNotIn(key, row)


class ScreenFacts(unittest.TestCase):
    def row_view(self, row, snap=None):
        snap = snap or loaded_snapshot([row])
        return homeport_view.build(snap, now=NOW)["screens"]["monitor"]["requests"][0]

    def test_settings_read_model_default_when_a_chat_request_left_them_unset(self):
        view = self.row_view(chat_row(first_word_s=0.8, max_tokens=2048))
        self.assertEqual(view["settings"]["temperature"], {"value": "model default"})
        self.assertEqual(view["settings"]["top_p"], {"value": "model default"})
        self.assertEqual(view["settings"]["max_tokens"], {"value": 2048})
        self.assertEqual(view["settings"]["num_ctx"], {"value": "model default"})

    def test_settings_are_not_reported_for_an_old_row_or_a_non_chat_call(self):
        old = self.row_view(chat_row())
        self.assertIn("not_reported", old["settings"]["temperature"])
        other = self.row_view(chat_row(endpoint="/api/tags", first_word_s=0.1))
        self.assertIn("not_reported", other["settings"]["max_tokens"])

    def test_first_word_and_load_are_seconds_or_not_reported(self):
        view = self.row_view(chat_row(first_word_s=0.8, load_s=0.1))
        self.assertEqual(view["first_word"], {"value": 0.8, "unit": "s"})
        self.assertEqual(view["load"], {"value": 0.1, "unit": "s"})
        bare = self.row_view(chat_row())
        self.assertIn("not_reported", bare["first_word"])
        self.assertIn("not_reported", bare["load"])

    def test_split_is_home_chat_only_and_its_numbers_are_estimates(self):
        view = self.row_view(chat_row(agent="home-chat", notes_tokens=120, chat_tokens=1080))
        self.assertEqual(view["split"]["notes"], {"value": 120, "unit": "tokens", "about": True})
        self.assertEqual(view["split"]["chat"], {"value": 1080, "unit": "tokens", "about": True})
        self.assertEqual(view["split"]["answer"], {"value": 240, "unit": "tokens", "about": True})
        agent = self.row_view(chat_row())
        self.assertTrue(all("not_reported" in v for v in agent["split"].values()))

    def test_home_chat_without_a_reported_split_says_so(self):
        view = self.row_view(chat_row(agent="home-chat"))
        self.assertIn("not_reported", view["split"]["notes"])
        self.assertEqual(view["split"]["answer"], {"value": 240, "unit": "tokens", "about": True})

    def test_speed_note_is_a_sentence_from_python_for_the_measured_speed(self):
        fast = self.row_view(chat_row(write_s=20.0))  # 240 / 20 = 12 tok/s
        self.assertEqual(fast["speed_note"], {"value": "Steady, and faster than most people read."})
        middling = self.row_view(chat_row(write_s=40.0))  # 6 tok/s
        self.assertEqual(middling["speed_note"], {"value": "Steady, about as fast as most people read."})
        slow = self.row_view(chat_row(write_s=120.0))  # 2 tok/s
        self.assertEqual(slow["speed_note"], {"value": "Slow: you wait a moment between words."})
        unknown = self.row_view(chat_row(write_s=None))
        self.assertIn("not_reported", unknown["speed_note"])

    def test_context_note_says_how_many_exchanges_of_this_size_fit(self):
        view = self.row_view(chat_row(num_ctx=16384))  # 16384 // (1200 + 240) = 11
        self.assertEqual(view["context_note"], {"value": "Room for about 11 more exchanges this size."})

    def test_context_note_uses_the_loaded_window_when_the_row_has_none(self):
        view = self.row_view(chat_row())  # the row's model is the loaded one, window 16384
        self.assertEqual(view["context_note"], {"value": "Room for about 11 more exchanges this size."})
        other = self.row_view(chat_row(model="other:1b"))
        self.assertIn("not_reported", other["context_note"])

    def test_a_request_too_big_for_the_window_says_no_room_is_left(self):
        view = self.row_view(chat_row(num_ctx=1000))
        self.assertEqual(view["context_note"], {"value": "This exchange fills the whole window."})


class LiveFacts(unittest.TestCase):
    def test_spill_is_the_card_share_the_processor_share_and_the_size(self):
        spill = homeport_view.build(loaded_snapshot([]), now=NOW)["screens"]["monitor"]["spill"]
        self.assertEqual(spill["gpu_pct"], {"value": 100, "unit": "%"})
        self.assertEqual(spill["cpu_pct"], {"value": 0, "unit": "%"})
        self.assertEqual(spill["size"], {"value": 5.1, "unit": "GB"})

    def test_spill_is_not_reported_with_no_model(self):
        spill = homeport_view.build({"state": "UNLOADED"})["screens"]["monitor"]["spill"]
        self.assertTrue(all("not_reported" in v for v in spill.values()))

    def test_the_advice_card_names_a_hot_card_or_a_spill_or_is_empty(self):
        hot = dict(loaded_snapshot([]), gpu={"temp_c": 90})
        self.assertEqual(homeport_view.build(hot, now=NOW)["live"]["note"]["title"], "The graphics card is running hot.")
        spilled = dict(loaded_snapshot([]), vram={"gpu_pct": 60, "spills": True})
        self.assertEqual(homeport_view.build(spilled, now=NOW)["live"]["note"]["title"],
                         "Part of the model runs on the processor.")
        self.assertEqual(homeport_view.build(loaded_snapshot([]), now=NOW)["live"]["note"], {"title": "", "text": ""})

    def test_models_carry_size_and_fit_or_say_why_not(self):
        snap = {"state": "IDLE", "model": {"name": "qwen2.5:7b"},
                "installed": [{"name": "qwen2.5:7b", "fit": "gpu", "size_gb": 4.7}, {"name": "big:70b", "fit": None}]}
        rows = homeport_view.build(snap)["screens"]["models"]["list"]
        self.assertEqual(rows[0]["size"], {"value": "4.7 GB"})
        self.assertEqual(rows[0]["fit"], "gpu")
        self.assertIn("not_reported", rows[1]["size"])
        self.assertIn("not_reported", rows[1]["fit"])

    def test_agents_read_through_homeport_as_a_reading(self):
        snap = {"state": "IDLE", "agents": [{"name": "aider", "wired": False}, {"name": "cline", "wired": True}]}
        rows = homeport_view.build(snap)["screens"]["agents"]["list"]
        self.assertEqual(rows[0]["through_homeport"], {"value": False})
        self.assertEqual(rows[1]["through_homeport"], {"value": True})
        self.assertEqual(rows[0]["connect_cmd"], "rewire aider")

    def test_the_chat_page_names_the_model_switched_on_it(self):
        snap = {"state": "IDLE", "switched_model": "qwen2.5:7b"}
        self.assertEqual(homeport_view.build(snap)["screens"]["chat"]["switched_model"], {"value": "qwen2.5:7b"})


class StateFixtures(unittest.TestCase):
    """build() of a snapshot for each state carries every key the fixture shows, and no null anywhere in the new keys."""

    def walk_paths(self, node, prefix=""):
        """Key paths through the dicts. A reading is one leaf: it is either a value or a not_reported, both valid."""
        if isinstance(node, dict):
            for key, value in node.items():
                yield f"{prefix}.{key}"
                if not (isinstance(value, dict) and set(value) <= {"value", "unit", "about", "not_reported"}):
                    yield from self.walk_paths(value, f"{prefix}.{key}")

    def no_nulls(self, node, where):
        if node is None:
            self.fail(f"null at {where}")
        if isinstance(node, dict):
            for key, value in node.items():
                self.no_nulls(value, f"{where}.{key}")
        elif isinstance(node, list):
            for i, value in enumerate(node):
                self.no_nulls(value, f"{where}[{i}]")

    def test_every_state_fixture_has_its_keys_and_no_null_in_the_new_keys(self):
        for state in STATES:
            fixture = json.loads((FIXTURES / f"state_{state}.json").read_text(encoding="utf-8"))
            if fixture["view"] is None:
                continue
            word = fixture["view"]["header"]["state"]
            snap = dict(loaded_snapshot([chat_row(first_word_s=0.8, num_ctx=16384)]), state=word)
            if word in ("STOPPED", "UNLOADED"):
                snap.pop("model")
            view = homeport_view.build(snap, now=NOW)
            with self.subTest(state=state):
                for key in ("header", "live", "screens"):
                    self.no_nulls(view[key], key)
                    fixture_paths = set(self.walk_paths(fixture["view"][key])) - {
                        p for p in self.walk_paths(fixture["view"][key]) if ".requests." in p or ".list." in p}
                    built_paths = set(self.walk_paths(view[key]))
                    self.assertFalse(fixture_paths - built_paths, sorted(fixture_paths - built_paths)[:5])
                for row in view["screens"]["monitor"]["requests"]:
                    for key in ("first_word", "load", "settings", "split", "speed_note", "context_note"):
                        self.assertIn(key, row)
                    for value in (row["first_word"], row["load"], row["speed_note"], row["context_note"]):
                        self.assertTrue(is_reading(value), value)


if __name__ == "__main__":
    unittest.main()
