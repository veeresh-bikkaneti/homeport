"""Request-log maths for Homeport: speed, reuse, the view rows, the timeline bars and the inspector numbers.

Pure functions on plain dicts. Rows arrive oldest first (the order Tracker.recent and load give).
"""
import json
import math

KEYS = ("t", "agent", "endpoint", "model", "prompt", "reused", "answer", "read_s", "write_s", "status")


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def speed(row):
    """Answer tokens per second, or None when the token count or the seconds are missing."""
    tokens, secs = _num(row.get("answer")), _num(row.get("write_s"))
    if tokens is None or not secs:
        return None
    return round(tokens / secs, 1)


def reuse_pct(row):
    """Percent of the prompt that came from the cache, or None when the prompt size is unknown."""
    prompt, reused = _num(row.get("prompt")), _num(row.get("reused"))
    if not prompt or reused is None:
        return None
    return round(100 * reused / prompt, 1)


def _view(row):
    view = {key: row.get(key) for key in KEYS}
    view["speed"] = speed(row)
    view["reuse_pct"] = reuse_pct(row)
    return view


def view_rows(rows, limit=20):
    """The newest `limit` rows as view dicts, newest first."""
    newest = list(rows or [])[::-1]
    return [_view(row) for row in newest[:limit]]


def timeline_bars(rows, n=30):
    """Bar heights 0-100 for the newest `n` rows, scaled to the largest answer among them, oldest first."""
    picked = list(rows or [])[-n:] if n > 0 else []
    counts = [_num(row.get("answer")) or 0.0 for row in picked]
    peak = max(counts, default=0.0)
    if peak <= 0:
        return [0 for _ in counts]
    return [round(100 * count / peak) for count in counts]


def inspector(row):
    """The numbers for one request, None where a number is missing."""
    return {
        "prompt": _num(row.get("prompt")),
        "answer": _num(row.get("answer")),
        "reused": _num(row.get("reused")),
        "read_s": _num(row.get("read_s")),
        "write_s": _num(row.get("write_s")),
        "speed": speed(row),
        "reuse_pct": reuse_pct(row),
    }


# Agent name guessed from a User-Agent substring. An inferred table, not checked against each tool's real header.
AGENTS = (
    ("homeport-home-chat", "home-chat"),
    ("aider", "aider"),
    ("copilot", "copilot"),
    ("continue", "continue"),
    ("cline", "cline"),
    ("roo-code", "roo-code"),
    ("claude-cli", "claude-code"),
    ("claude-code", "claude-code"),
    ("opencode", "opencode"),
    ("cursor", "cursor"),
)
NS = 1_000_000_000


def agent_name(user_agent):
    """The agent a User-Agent header names, or "other" when no entry in AGENTS matches."""
    text = (user_agent or "").lower()
    for needle, name in AGENTS:
        if needle in text:
            return name
    return "other"


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _secs(ns):
    if isinstance(ns, bool) or not isinstance(ns, (int, float)):
        return None
    return round(ns / NS, 3)


def _span(start, end):
    if start is None or end is None:
        return None
    return round(end - start, 3)


def meta_for(path, raw, user_agent, start):
    """The facts a request starts with: path, model from the body, monotonic start and agent. Never the prompt text."""
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        body = None
    model = body.get("model") if isinstance(body, dict) else None
    return {"path": path, "model": model if isinstance(model, str) else None, "start": start, "first": None,
            "end": None, "agent": agent_name(user_agent), "cut": False, "http_status": None}


def last_object(tail):
    """The last JSON object in a reply tail (NDJSON lines or SSE data lines), or None."""
    for raw in reversed(tail.decode("utf-8", "replace").splitlines()):
        line = raw.strip()
        if line.startswith("data:"):
            line = line[5:].strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _native(final):
    return {"prompt": _count(final.get("prompt_eval_count")), "reused": _count(final.get("prompt_eval_cached_count")),
            "answer": _count(final.get("eval_count")), "read_s": _secs(final.get("prompt_eval_duration")),
            "write_s": _secs(final.get("eval_duration"))}


def _openai(final):
    usage = final.get("usage") if isinstance(final.get("usage"), dict) else {}
    details = usage.get("prompt_tokens_details") if isinstance(usage.get("prompt_tokens_details"), dict) else {}
    return {"prompt": _count(usage.get("prompt_tokens")), "reused": _count(details.get("cached_tokens")),
            "answer": _count(usage.get("completion_tokens")), "read_s": None, "write_s": None}


SETTING_KEYS = ("temperature", "top_p", "max_tokens", "num_ctx")  # the four settings the Monitor shows
OPTIONAL_FACTS = ("first_word_s", "load_s", "notes_tokens", "chat_tokens")  # row facts: written only when present


def _number_or_none(value):
    """The value when it is a real, finite number (not a bool, not text), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def settings_for(raw):
    """The four settings the request sends, numbers only: {} when the body is not JSON or sets none.
    Read from the bytes the relay forwards, so a setting the relay adds is seen too. Text is never kept."""
    try:
        body = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        return {}
    if not isinstance(body, dict):
        return {}
    options = body.get("options") if isinstance(body.get("options"), dict) else {}
    candidates = {
        "temperature": (body.get("temperature"), options.get("temperature")),
        "top_p": (body.get("top_p"), options.get("top_p")),
        "max_tokens": (body.get("max_tokens"), body.get("max_completion_tokens"), options.get("num_predict")),
        "num_ctx": (options.get("num_ctx"),),
    }
    out = {}
    for key in SETTING_KEYS:
        number = next((n for n in map(_number_or_none, candidates[key]) if n is not None), None)
        if number is not None:
            out[key] = number
    return out


def _status(meta):
    if meta.get("cut"):
        return "Cut"
    status = meta.get("http_status")
    return "Error" if isinstance(status, int) and status >= 400 else "Done"


def row_for(meta, final=None):
    """One log row (the homeport_log schema) from meta_for's facts, the end time and the reply's last object.

    Counts come only from the reply's own numbers; a missing count stays None. Times fall back to the pass-through's
    own clock (read = start to first byte, write = first byte to end) when the reply reports none.
    """
    final = final if isinstance(final, dict) else {}
    native = "eval_count" in final or "prompt_eval_count" in final
    counts = _native(final) if native else _openai(final)
    spans = {"read_s": _span(meta.get("start"), meta.get("first")), "write_s": _span(meta.get("first"), meta.get("end"))}
    for key, value in spans.items():
        if counts[key] is None:
            counts[key] = value
    status = _status(meta)
    if status == "Done" and final.get("error"):  # a 200 stream can still end in an error line
        status = "Error"
    facts = {"first_word_s": _span(meta.get("start"), meta.get("first")),
             "load_s": _secs(final.get("load_duration")) if native else None,
             "notes_tokens": _number_or_none(meta.get("notes_tokens")),
             "chat_tokens": _number_or_none(meta.get("chat_tokens"))}
    facts.update({key: _number_or_none(value) for key, value in (meta.get("settings") or {}).items()
                  if key in SETTING_KEYS})
    row = {"t": None, "agent": meta.get("agent") or "other", "endpoint": meta.get("path"),
           "model": meta.get("model"), **counts, "status": status, "id": meta.get("id")}
    row.update({key: value for key, value in facts.items() if value is not None})  # left out, not zeroed, when unknown
    return row
