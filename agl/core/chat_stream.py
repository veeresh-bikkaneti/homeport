"""Home Chat stream frames: one JSON object per line, no I/O.

``delta`` carries new text, ``stats`` the live counters, and the stream ends with ``done`` or
``error``. There is no ``stopped`` frame: Stop hangs up, so the page draws that line itself.
"""

from __future__ import annotations

import json
from typing import Any

_NS = 1e9


def frame(kind: str, **fields: Any) -> str:
    return json.dumps({"type": kind, **fields}, separators=(",", ":")) + "\n"


def live_stats(tokens: int, elapsed_s: float) -> str:
    """Counters while the reply is writing. *elapsed_s* runs from the first piece."""
    rate = round(tokens / elapsed_s, 1) if tokens > 1 and elapsed_s > 0 else None
    return frame("stats", tokens=tokens, tok_s=rate)


def timings(final: dict[str, Any]) -> dict[str, Any]:
    """Tokens and tok/s from Ollama's final native message; None where it says nothing."""
    tokens = final.get("eval_count")
    spent = final.get("eval_duration")
    rate = round(tokens / spent * _NS, 1) if tokens and spent else None
    return {"tokens": tokens, "tok_s": rate}
