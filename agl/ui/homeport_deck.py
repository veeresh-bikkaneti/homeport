"""The Homeport terminal deck: a view in, a list of lines out.

Pure on purpose: no print, no key reading, no sockets. homeport.py decides when to draw a frame.
Every fact on screen comes from the view. The only fixed words here are the drawer names, the prompt
and the two empty-state texts.
"""

import textwrap

DRAWERS = ("Island", "Requests", "Models", "Budget", "Hardware", "Log")
PROMPT = "homeport> type a command and press Enter (help lists them)"
NO_REQUESTS = "No requests yet. The pass-through is not running in this build."
NO_REQUESTS_LIVE = "No requests yet. Point a coding app at the pass-through address."
NO_EVENTS = "No events yet."
NOTHING_NEEDED = "Nothing needs you. All healthy."
BAR_WIDTH = 30
CODES = {"blue": 34, "amber": 33, "red": 31, "teal": 36, "violet": 35, "muted": 90}
DOT_MARKS = {"ok": "*", "warn": "!", "bad": "x", "off": "-"}
DOT_TONES = {"ok": "teal", "warn": "amber", "bad": "red", "off": "muted"}
STATE_TONES = {"STOPPED": "red", "UNLOADED": "muted", "LOADING": "amber", "IDLE": "teal", "GEN": "violet"}
LEVEL_TONES = {"WARN": "amber", "ERROR": "red"}
PLAIN_MAP = {"—": "-", "–": "-", "…": "...", "→": "->", "·": "-"}
FILL, EMPTY = "█", "░"


def drawer_names():
    return DRAWERS


def _t(value):
    return "" if value is None else str(value)


def _station(view, sid, index):
    """The station with this id; the position is the fallback when the id is missing."""
    stations = view.get("stations") or []
    for station in stations:
        if station.get("id") == sid:
            return station
    return stations[index] if len(stations) > index else {}


class _Deck:
    def __init__(self, width, plain):
        self.width = width
        self.plain = plain

    def fit(self, text):
        """ASCII only in plain mode, and cut to the width with ... when too long."""
        if self.plain:
            text = "".join(ch if ord(ch) < 128 else PLAIN_MAP.get(ch, "?") for ch in text)
        if len(text) > self.width:
            text = text[: self.width - 3] + "..."
        return text

    def paint(self, text, tone):
        if self.plain or tone not in CODES:
            return text
        return f"\x1b[{CODES[tone]}m{text}\x1b[0m"

    def line(self, text, tone=None):
        return self.paint(self.fit(text), tone)

    def station(self, station):
        mark = DOT_MARKS.get(station.get("dot"), "-")
        sub = f" ({_t(station.get('sub'))})" if station.get("sub") else ""
        body = self.fit(f"{mark} {_t(station.get('title'))}: {_t(station.get('value'))}{sub}")
        return self.paint(body[:1], DOT_TONES.get(station.get("dot"))) + body[1:]

    def bar(self, item):
        pct = item.get("pct")
        if pct is None:
            filled, shown = 0, "n/a"
        else:
            pct = max(0.0, min(100.0, float(pct)))
            filled, shown = int(round(BAR_WIDTH * pct / 100)), f"{round(pct)}%"
        empty = BAR_WIDTH - filled
        cells = "#" * filled + "." * empty if self.plain else FILL * filled + EMPTY * empty
        return self.line(f"{_t(item.get('label'))} [{cells}] {shown}", item.get("tone"))


def _tabs(deck, drawer):
    parts = [deck.paint(f"[{name}]", "teal") if i == drawer else name for i, name in enumerate(DRAWERS)]
    return " | ".join(parts)


def _island(deck, view):
    out = []
    for item in view.get("lines") or []:
        out.append(deck.line(_t(item.get("plain")), item.get("tone")))
        if item.get("raw"):
            out.append(deck.line("  " + _t(item["raw"]), "muted"))
    return out


def _budget(deck, budget):
    out = []
    for key in ("vram", "context"):
        item = budget.get(key)
        if item is None:
            continue
        out.append(deck.bar(item))
        if item.get("raw"):
            out.append(deck.line("  " + _t(item["raw"]), "muted"))
    return out


def _body(deck, view, drawer):
    name = DRAWERS[drawer]
    budget = view.get("budget") or {}
    if name == "Island":
        return _island(deck, view)
    if name == "Requests":
        rows = (view.get("requests") or {}).get("rows") or []
        if not rows:
            live = _station(view, "pass", 1).get("dot") == "ok"
            return [deck.line(NO_REQUESTS_LIVE if live else NO_REQUESTS)]
        return [deck.line(" ".join(f"{k}={_t(v)}" for k, v in req.items())) for req in rows]
    if name == "Models":
        needs = view.get("needs") or []
        out = [deck.station(_station(view, "model", 1))]
        if needs:
            out += [deck.line(_t(need.get("text")), "amber") for need in needs]
        else:
            out.append(deck.line(NOTHING_NEEDED))
        for m in view.get("models") or []:
            out.append(deck.line(f"  {_t(m.get('line'))}"))
        out += [deck.line(f"{_t(t['title'])}: {_t(t['raw'])}") for t in (view.get("tiles") or {}).values()]
        return out
    if name == "Budget":
        return _budget(deck, budget)
    if name == "Hardware":
        out = [deck.station(_station(view, "gpu", 4))]
        vram = budget.get("vram") or {}
        if vram.get("raw"):
            out.append(deck.line("  " + _t(vram["raw"]), "muted"))
        return out
    events = view.get("events") or []
    log = view.get("log") or {}
    tail = [deck.line(_t(line), "muted") for line in log.get("lines") or []]
    if log.get("path"):
        tail.insert(0, deck.line(f"Log file: {_t(log['path'])}"))
    if not events:
        return [deck.line(NO_EVENTS), *tail]
    return tail + [deck.line(f"{_t(e.get('t'))} {_t(e.get('level'))} {_t(e.get('text'))}",
                      LEVEL_TONES.get(_t(e.get("level")).upper())) for e in events]


def render(view, width=118, drawer=0, plain=False, message=""):
    """The whole deck as a list of lines, one per screen row, each at most `width` columns."""
    if drawer not in range(6):
        raise ValueError(f"drawer must be 0 to 5, not {drawer!r}")
    deck = _Deck(width, plain)
    model = _station(view, "model", 1)
    gpu = _station(view, "gpu", 4)
    state_tone = STATE_TONES.get(view.get("state"))
    lines = [
        deck.line(" | ".join(["Homeport", _t(view.get("word")), _t(model.get("title")), _t(gpu.get("value"))]),
                  state_tone),
        deck.line(f"{view['word']}. {view['verdict']}", state_tone),
        "",
    ]
    lines += [deck.station(station) for station in view.get("stations") or []]
    lines += ["", _tabs(deck, drawer)]
    lines += _body(deck, view, drawer)
    lines += ["", deck.line(PROMPT)]
    for text in [message] if isinstance(message, str) else message:  # a question may bring its raw line below it
        if text:  # wrapped, not cut: a manual step has to be readable to the end
            lines.extend(deck.line(part) for part in textwrap.wrap(text, width))
    return lines
