"""The pure read side of the fail ledger: the latest entry for a model decides."""
import datetime
import time

from agl.core import menu

PASS_TTL_SECONDS = 300  # a pass this young is reused instead of probing again straight away


def _stamp_epoch(epoch):
    """was _stamp: renamed so one name means one thing (runlog._stamp stamps a log line)."""
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _epoch(stamp):
    try:
        return datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError, OSError, OverflowError):  # OSError/OverflowError: .timestamp() on out-of-range dates (Windows, issue #39)
        return None


def latest(model_ref, entries):
    want = menu._norm(str(model_ref))
    found = None
    for item in entries or []:
        if menu._norm(item["modelRef"]) == want:
            found = item  # later lines win
    return found


def status(model_ref, entries):
    """'pass', 'fail' or 'unproven'. The latest entry for the model decides."""
    item = latest(model_ref, entries)
    return item["verdict"] if item else "unproven"


def fresh_pass(model_ref, entries, now=None, ttl=PASS_TTL_SECONDS):
    """True when the model's latest entry is a pass no older than ttl seconds."""
    item = latest(model_ref, entries)
    if not item or item["verdict"] != "pass":
        return False
    when = _epoch(item.get("timestampUtc"))
    if when is None:
        return False
    age = (time.time() if now is None else now) - when
    return 0 <= age <= ttl
