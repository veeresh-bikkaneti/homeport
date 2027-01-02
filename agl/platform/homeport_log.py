"""Homeport request log: one JSON line per request the pass-through answered, in the user data folder.

Rows keep only the schema keys. Counts and times go in; prompt and answer text never do.
"""
import collections
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from agl.platform import userdata

FILE_NAME = "homeport-requests.jsonl"
BASE_KEYS = ("t", "agent", "endpoint", "model", "prompt", "reused", "answer", "read_s", "write_s", "status")
# Counts, times and settings. Written only when a value is present, and only as a number: a missing one is left out.
FACT_KEYS = ("first_word_s", "load_s", "temperature", "top_p", "max_tokens", "num_ctx", "notes_tokens", "chat_tokens")
KEYS = BASE_KEYS + FACT_KEYS
_LOCK = threading.Lock()


def _now(now=None):
    return now if now is not None else datetime.now(timezone.utc)


def _stamp(when):
    return when.isoformat(timespec="seconds")


def _parse(stamp):
    try:
        when = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _path(path=None):
    if path is not None:
        return Path(path)
    return Path(userdata.data_dir()) / FILE_NAME


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _schema(row):
    clean = {key: row.get(key) for key in BASE_KEYS}
    for key in FACT_KEYS:  # a fact is written only when it is a number; otherwise the key is left out
        if _number(row.get(key)):
            clean[key] = row[key]
    if row.get("id"):  # finds the request text held in memory; rows without one carry no key for it
        clean["id"] = row["id"]
    return clean


def append(row, path=None, now=None):
    """Write one row as a JSON line. Keys outside the schema are dropped; a missing `t` gets the time now."""
    clean = _schema(row)
    if clean["t"] is None:
        clean["t"] = _stamp(_now(now))
    target = _path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(clean, ensure_ascii=False)
    with _LOCK:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return clean


def load(log_days, path=None, now=None):
    """Rows newer than `log_days` days, oldest first. Malformed lines are skipped and old ones are pruned from the file."""
    target = _path(path)
    if not target.exists():
        return []
    cutoff = _now(now) - timedelta(days=log_days)
    rows, keep = [], []
    with _LOCK:
        lines = target.read_text(encoding="utf-8").splitlines()
        for raw in lines:
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            when = _parse(row.get("t")) if isinstance(row, dict) else None
            if when is None or when < cutoff:
                continue
            keep.append(raw)
            rows.append(_schema(row))
        if len(keep) != len(lines):
            target.write_text("".join(line + "\n" for line in keep), encoding="utf-8")
    return rows


class Tracker:
    """Requests in flight right now, and the last few finished rows. Thread-safe for the pass-through threads."""

    def __init__(self, keep=50):
        self._lock = threading.Lock()
        self._in_flight = 0
        self._recent = collections.deque(maxlen=keep)

    def started(self, meta):
        with self._lock:
            self._in_flight += 1

    def finished(self, meta, row):
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)
            self._recent.append(_schema(row))

    @property
    def in_flight(self):
        with self._lock:
            return self._in_flight

    def recent(self, n=20):
        """The newest `n` finished rows, oldest first (newest last)."""
        with self._lock:
            return list(self._recent)[-n:] if n > 0 else []
