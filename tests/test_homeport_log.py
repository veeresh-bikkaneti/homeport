"""Homeport request log: schema-only rows, pruning by age, malformed lines, and the in-flight tracker.

Every test writes into a temporary folder and passes `path` and `now`, so no real user data is touched.
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agl.platform import homeport_log  # noqa: E402

NOW = datetime(2026, 12, 2, 10, 0, 0, tzinfo=timezone.utc)


def row(when, **extra):
    base = {"t": when.isoformat(timespec="seconds"), "agent": "claude-code", "endpoint": "/api/chat",
            "model": "m:1b", "prompt": 120, "reused": 40, "answer": 60, "read_s": 0.5, "write_s": 2.0,
            "status": "Done"}
    base.update(extra)
    return base


class Append(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "log.jsonl"

    def tearDown(self):
        self._dir.cleanup()

    def test_only_schema_keys_are_written(self):
        facts = dict(first_word_s=0.8, load_s=0.1, temperature=0.2, top_p=0.9, max_tokens=300, num_ctx=8192,
                     notes_tokens=120, chat_tokens=1080)
        homeport_log.append(row(NOW, secret_text="do not store", extra=1, **facts), path=self.path, now=NOW)
        stored = json.loads(self.path.read_text(encoding="utf-8").strip())
        self.assertEqual(set(stored), set(homeport_log.KEYS))
        self.assertNotIn("secret_text", stored)

    def test_new_facts_are_written_only_when_present_and_only_as_numbers(self):
        homeport_log.append(row(NOW), path=self.path, now=NOW)
        homeport_log.append(row(NOW, first_word_s=0.8, temperature="hot", top_p=True, max_tokens=None), path=self.path, now=NOW)
        bare, numbers = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        for key in ("first_word_s", "temperature", "top_p", "max_tokens", "num_ctx", "load_s"):
            self.assertNotIn(key, bare)
        self.assertEqual(numbers["first_word_s"], 0.8)
        self.assertNotIn("temperature", numbers)
        self.assertNotIn("top_p", numbers)
        self.assertNotIn("max_tokens", numbers)

    def test_a_missing_time_gets_now(self):
        homeport_log.append({"status": "Cut"}, path=self.path, now=NOW)
        stored = json.loads(self.path.read_text(encoding="utf-8").strip())
        self.assertEqual(stored["t"], NOW.isoformat(timespec="seconds"))


class Load(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "log.jsonl"

    def tearDown(self):
        self._dir.cleanup()

    def test_old_rows_are_pruned_from_the_file_and_the_result(self):
        old = row(NOW - timedelta(days=9))
        fresh = row(NOW - timedelta(hours=1))
        self.path.write_text(json.dumps(old) + "\n" + json.dumps(fresh) + "\n", encoding="utf-8")
        rows = homeport_log.load(7, path=self.path, now=NOW)
        self.assertEqual(rows, [fresh])
        self.assertEqual(self.path.read_text(encoding="utf-8").count("\n"), 1)

    def test_malformed_lines_are_skipped_and_removed(self):
        fresh = row(NOW)
        self.path.write_text("not json\n" + json.dumps(fresh) + "\n[1, 2]\n", encoding="utf-8")
        self.assertEqual(homeport_log.load(7, path=self.path, now=NOW), [fresh])
        self.assertEqual(self.path.read_text(encoding="utf-8").count("\n"), 1)

    def test_a_missing_file_gives_no_rows(self):
        self.assertEqual(homeport_log.load(7, path=self.path, now=NOW), [])


class Tracker(unittest.TestCase):
    def test_in_flight_counts_starts_and_finishes(self):
        tracker = homeport_log.Tracker()
        tracker.started({"path": "/api/chat"})
        tracker.started({"path": "/api/chat"})
        self.assertEqual(tracker.in_flight, 2)
        tracker.finished({"path": "/api/chat"}, row(NOW))
        self.assertEqual(tracker.in_flight, 1)

    def test_recent_gives_the_newest_rows_oldest_first(self):
        tracker = homeport_log.Tracker()
        for minute in range(5):
            tracker.finished({}, row(NOW + timedelta(minutes=minute), model=f"m{minute}"))
        self.assertEqual([r["model"] for r in tracker.recent(2)], ["m3", "m4"])
        self.assertEqual(tracker.recent(0), [])


if __name__ == "__main__":
    unittest.main()
