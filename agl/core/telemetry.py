"""The numbers behind /api/telemetry: counts and timings only, never prompt or reply text. Pure, no I/O.

A reading Homeport does not have is null or missing, never zero.
"""
HARDWARE = ("state", "service_up", "gpu", "vram", "context_fill", "context_max", "in_flight")
REQUEST = ("model", "prompt", "reused", "answer", "read_s", "write_s")


def build(snapshot):
    """One JSON-ready reading from a Homeport snapshot."""
    model = snapshot.get("model") or {}
    out = {key: snapshot.get(key) for key in HARDWARE}
    out["model"] = model.get("name")
    out["requests"] = [_request(row) for row in snapshot.get("requests") or []]
    return out


def _request(row):
    kept = {key: row.get(key) for key in REQUEST}
    answer, spent = row.get("answer"), row.get("write_s")
    kept["tok_s"] = round(answer / spent, 1) if answer and spent else None
    return kept
