"""Homeport view model: the words, lines, stations, budget and needs the page and the terminal draw.

build() is pure: a snapshot in, one JSON-safe dict out. No I/O and no platform imports.
Numbers live in "raw" text and in the station and budget readouts. Every "plain" sentence is
digit-free except inside a model's own name. A reading that is missing says "not reported".
"""

import re
from datetime import datetime, timezone

from agl.core import homeport_commands, homeport_screens, requests as request_math
from agl.core import homeport_tiles

SLOW_TOKENS_PER_S = 5  # under this many answer tokens a second, answers are called slow (same line as agl/app/probe.py:51)
EVENT_LIMIT = 20
STATUS_EVENTS = {"Done": ("INFO", "was answered"), "Cut": ("WARN", "was cut off by the app"),
                 "Error": ("WARN", "failed")}
UNKNOWN_APP = "an app Homeport does not know yet"
WORDS = {"STOPPED": "Stopped", "UNLOADED": "Unloaded", "LOADING": "Loading", "IDLE": "Ready", "GEN": "Generating"}
VERDICTS = {
    "STOPPED": "Nothing is running. The local model service does not answer.",
    "UNLOADED": "No model is in memory. The next request loads one.",
    "LOADING": "{name} is moving into the graphics card.",
    "IDLE": "{name} is loaded and waiting for the next request.",
    "GEN": "{name} is writing an answer right now.",
}
NOTEBOOK_NUDGE_PCT = 55  # from this fill, a bigger notebook is offered (the mockup's threshold)
SPILL_SENTENCE = "Part of the model spills into system memory, so answers are slower."
NO_ROOM_SENTENCE = "This card cannot hold a bigger notebook. For a long job, /steps <task> splits it into small pieces."
FIT_SENTENCE = "The model fits on your graphics card."
HOT_SENTENCE = "It is running hot. Check the laptop's vents."
_FRACTION = re.compile(r"(\.\d{6})\d+")  # Ollama may send nanoseconds; Python reads microseconds


def _aware(now):
    """`now` as a timezone-aware datetime; None means the current time in UTC."""
    if now is None:
        return datetime.now(timezone.utc)
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _parse_time(value):
    """The expiry time as an aware datetime, or None when the text is missing or is not a time."""
    if not isinstance(value, str):
        return None
    text = _FRACTION.sub(r"\1", value.strip())
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _real(value):
    """The reading as a float, or None when it is missing or not a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _num(value, unit=""):
    """A reading with its unit, or "not reported"."""
    number = _real(value)
    return "not reported" if number is None else f"{number:g}{unit}"


def _gb(value):
    """A byte count as GB with one decimal, or "not reported"."""
    number = _real(value)
    return "not reported" if number is None else f"{number / 1e9:.1f} GB"


def _countdown(model, now):
    """Minutes and seconds until Ollama unloads the model, or None when the expiry is not a time."""
    expires = _parse_time(model.get("expires_at"))
    if expires is None:
        return None
    seconds = max(0, int((expires - now).total_seconds()))
    return f"{seconds // 60}:{seconds % 60:02d}"


KEEP_AFTER_S = 86400  # an unload time further off than this means the model is set to stay loaded


def _unload(model, now):
    """(seconds until unload or None, True when the model is set to stay loaded)."""
    expires = _parse_time(model.get("expires_at"))
    if expires is None:
        return None, False
    seconds = max(0, int((expires - now).total_seconds()))
    return (None, True) if seconds > KEEP_AFTER_S else (seconds, False)


def _live(snapshot, now, model, gpu, rows, has_model, spills, hot, fill, alert_pct):
    mine = [r for r in rows if r.get("model") == model.get("name")] if has_model else []
    used = ((mine[-1].get("prompt") or 0) + (mine[-1].get("answer") or 0)) or None if mine else None
    speed = request_math.speed(rows[-1]) if rows else None
    unload_s, keep = _unload(model, now) if has_model else (None, False)
    loaded_spills = spills if has_model else None
    return homeport_screens.live(
        snapshot.get("sysload") or {}, now.isoformat(timespec="seconds"), gpu=gpu,
        speed=None if speed is None else round(speed, 1), used=used,
        window=model.get("context_length") if has_model else None, unload_s=unload_s, keep=keep,
        spills=loaded_spills,
        note=homeport_screens.advice(bool(loaded_spills), hot, fill if has_model else None, alert_pct))


NO_ID = {"not_reported": "Homeport did not keep an id for this request, so its text is not held."}


def _window_of(row, name, loaded_window):
    """The window a request ran with: the one it sent, else the loaded model's when that is the model it used."""
    sent = row.get("num_ctx")
    if isinstance(sent, int) and not isinstance(sent, bool):
        return sent
    return loaded_window if loaded_window and row.get("model") == name else None


def _spill(vram, model, has_model):
    size = model.get("size")
    size_gb = round(size / 1e9, 1) if has_model and _real(size) is not None else None
    return homeport_screens.spill(vram.get("gpu_pct") if has_model else None, size_gb, has_model)


def _screens(snapshot, name, rows, state, spills, hot, has_model, model, vram):
    held, errored = set(snapshot.get("held") or []), set(snapshot.get("errored") or [])
    loaded_window = model.get("context_length") if has_model else None
    requests = [dict(homeport_screens.request_row(r, request_math.speed(r), _clock(r.get("t")),
                                                  window=_window_of(r, name, loaded_window)),
                     id=r.get("id") or NO_ID, has_exact=r.get("id") in held,
                     has_error_text=r.get("id") in errored)
                for r in rows[::-1]]
    port = snapshot.get("pass_port")
    return homeport_screens.screens(
        name, _events(rows), port, models=homeport_screens.model_list(snapshot.get("installed") or [], name),
        requests=requests, checks=homeport_screens.health(state, spills, hot, port),
        agents=snapshot.get("agents") or [], record_text=bool(snapshot.get("record_text")),
        switched=snapshot.get("switched_model"), spill_=_spill(vram, model, has_model))


def _act(label, cmd):
    return {"label": label, "cmd": cmd}


def _line(key, tone, plain, raw="", action=None):
    return {"key": key, "tone": tone, "plain": plain, "raw": raw, "action": action}


def _notebook_action(fill, ctx_len, alert_pct, ctx_max=None):
    """The one context command that fits the fill: a bigger notebook, or none. Today's offer is 128k at the alert
    and 64k from NOTEBOOK_NUDGE_PCT. `ctx_max`, the biggest window the card can hold (None: not known), lowers the
    aim to the largest command window that fits and is bigger than the one running. 128k is offered only when the
    same sum says it fits, even though the model menu stops at 64K."""
    full = fill >= alert_pct
    if not full and fill < NOTEBOOK_NUDGE_PCT:
        return None
    aim = 131072 if full else 65536
    top = aim if ctx_max is None else min(aim, ctx_max)
    fits = [(tokens, word) for word, tokens in homeport_commands.CONTEXT_TOKENS.items() if ctx_len < tokens <= top]
    if not fits:
        return None
    word = max(fits)[1]
    return _act("Bigger notebook" if full else "Give it a bigger notebook", f"context {word}")


def _real_max(snapshot):
    """The snapshot's context_max when it is a real window (a whole number, not a bool), else None: not known."""
    value = snapshot.get("context_max")
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _workshop(state, name, countdown):
    label = name or "the model"
    if state == "STOPPED":
        return _line("workshop", "red", "Everything is switched off. Nothing is running, and nothing uses your graphics card.",
                     "", _act("Start again", "start"))
    if state == "UNLOADED":
        action = _act("Open it now", f"switch {name}") if name else None
        return _line("workshop", "amber", "The workshop is closed to free your graphics card. "
                     "It reopens on the next question, which then waits a few seconds.", "", action)
    if state == "LOADING":
        return _line("workshop", "blue", f"A new worker, {label}, is moving into the workshop. "
                     "Agents keep working while it loads.")
    if state == "GEN":
        return _line("workshop", "blue", "The workshop is writing an answer right now. Agents wait for it.")
    raw = f"unloads in {countdown}" if countdown else ""
    return _line("workshop", "blue", "The workshop is ready for the next question.", raw, _act("Keep it loaded", "keep"))


def _notebook(fill, ctx_len, alert_pct, ctx_max=None):
    if fill is None:
        return _line("notebook", "muted", "How full the model's notebook is: not reported.")
    raw = f"{fill}% of {ctx_len} tokens" if ctx_len else f"{fill}%"
    action = _notebook_action(fill, ctx_len or 0, alert_pct, ctx_max)
    stuck = action is None and ctx_max is not None and _notebook_action(fill, ctx_len or 0, alert_pct) is not None
    tail = f" {NO_ROOM_SENTENCE}" if stuck else ""
    if fill >= alert_pct:
        return _line("notebook", "red", "The notebook is full, so the model may forget the start of the chat." + tail,
                     raw, action)
    if fill < NOTEBOOK_NUDGE_PCT:
        return _line("notebook", "muted", "The model's notebook has room to spare.", raw, action)
    return _line("notebook", "amber", "The model's notebook is filling up. Once it is full, "
                 "the model forgets the start of the chat." + tail, raw, action)


def _gpu_raw(gpu):
    return (f"GPU {_num(gpu.get('temp_c'), ' C')}, load {_num(gpu.get('util_pct'), '%')}, "
            f"VRAM {_num(gpu.get('vram_used_mb'), ' MB')} of {_num(gpu.get('vram_total_mb'), ' MB')}")


def _card(spills, hot, ctx_len, gpu):
    sentences = [SPILL_SENTENCE if spills else FIT_SENTENCE]
    if hot:
        sentences.append(HOT_SENTENCE)
    action = _act("Use a smaller notebook", "context 32k") if spills and ctx_len > 32768 else None
    tone = "red" if (spills or hot) else "teal"
    return _line("card", tone, " ".join(sentences), _gpu_raw(gpu), action)


def _who(agent):
    """The agent's name for a sentence; the table's "other" and a missing name read as an unknown app."""
    return agent if agent and agent != "other" else UNKNOWN_APP


def _clock(stamp):
    """HH:MM:SS in local time from a logged ISO stamp, or dashes when the stamp is not a time."""
    when = _parse_time(stamp)
    return "--:--:--" if when is None else when.astimezone().strftime("%H:%M:%S")


def _events(rows):
    """One event per finished request, oldest first, the newest EVENT_LIMIT of them."""
    out = []
    for row in rows[-EVENT_LIMIT:]:
        level, phrase = STATUS_EVENTS.get(row.get("status"), ("INFO", "ended"))
        out.append({"t": _clock(row.get("t")), "level": level, "text": f"A request from {_who(row.get('agent'))} {phrase}."})
    return out


def _requests(rows):
    """The page's request panel: newest-first rows, timeline bars, and the numbers of the newest request."""
    if not rows:
        return {"rows": [], "bars": [], "selected": None}
    return {"rows": request_math.view_rows(rows), "bars": request_math.timeline_bars(rows),
            "selected": request_math.inspector(rows[-1])}


def _request_lines(rows):
    """The speed and agent lines of the newest request. A reading the log does not hold leaves its line out."""
    if not rows:
        return []
    newest, out = rows[-1], []
    speed = request_math.speed(newest)
    if speed is not None:
        slow = speed < SLOW_TOKENS_PER_S
        out.append(_line("faster", "amber" if slow else "teal",
                         "Answers are slow right now." if slow else "Answers are coming at a steady pace.",
                         f"{speed:g} tokens per second, last request"))
    if newest.get("agent"):
        out.append(_line("agent", "violet", f"The last request came from {_who(newest['agent'])}.",
                         f"agent: {newest['agent']}"))
    return out


def _pass_station(port, in_flight):
    """The pass-through station: its port and how many requests it is answering, or "not running"."""
    if port is None:
        return {"id": "pass", "title": "Pass-through", "value": "not reported",
                "sub": "Not running in this build", "dot": "off"}
    sub = f"{in_flight} answering now" if in_flight else "waiting for a request"
    return {"id": "pass", "title": "Pass-through", "value": f"port {port}", "sub": sub, "dot": "ok"}


def _stations(state, name, model, countdown, vram, gpu, hot, spills, pass_station):
    up = state != "STOPPED"
    if not up:
        ollama_sub = "Nothing answers on its port"
    elif countdown is not None:
        ollama_sub = f"unloads in {countdown} if idle"
    elif model:
        ollama_sub = "unload time not reported"
    else:
        ollama_sub = "No model loaded"
    if not model:
        model_sub, model_dot = "Nothing in memory", ("warn" if state == "UNLOADED" else "off")
    else:
        model_sub = f"{_num(vram.get('gpu_pct'), '% on the graphics card')}"
        model_dot = "bad" if spills else "ok"
    temp, util, power = _real(gpu.get("temp_c")), _real(gpu.get("util_pct")), _real(gpu.get("power_w"))
    gpu_dot = "bad" if hot else ("off" if temp is None and util is None else "ok")
    return [
        {"id": "agents", "title": "Agents", "value": "not reported",
         "sub": "No agent list in this build", "dot": "off"},
        pass_station,
        {"id": "ollama", "title": "Ollama", "value": "running" if up else "not reachable",
         "sub": ollama_sub, "dot": "ok" if up else "bad"},
        {"id": "model", "title": name or "No model", "value": WORDS[state], "sub": model_sub, "dot": model_dot},
        {"id": "gpu", "title": "GPU", "value": _num(temp, " C"),
         "sub": f"load {_num(util, '%')}, power {_num(power, ' W')}", "dot": gpu_dot},
    ]


def _budget(model, vram, fill, ctx_len, alert_pct):
    has = bool(model)
    spills = bool(vram.get("spills")) and has
    vram_raw = f"{_gb(model.get('size_vram'))} on the card, of {_gb(model.get('size'))} in total" if has else ""
    context = None
    if fill is not None:
        context = {"label": "Notebook", "pct": fill, "tone": "red" if fill >= alert_pct else "amber",
                   "raw": f"{fill}% of {ctx_len} tokens" if ctx_len else f"{fill}%"}
    return {
        "vram": {"label": "Model on the graphics card", "pct": vram.get("gpu_pct") if has else 0,
                 "tone": "red" if spills else "teal", "raw": vram_raw},
        "context": context,
        "ram": None,
    }


def _needs(state, name, spills, fill, ctx_len, alert_pct, ctx_max=None):
    out = []
    if state == "STOPPED":
        out.append({"text": "Everything is stopped.", "action": _act("Start", "start")})
    if state == "UNLOADED":
        action = _act(f"Load {name}", f"switch {name}") if name else None
        out.append({"text": "No model is loaded. The next request waits a few seconds.", "action": action})
    if state not in ("STOPPED", "UNLOADED"):
        if spills:
            action = _act("Back to a smaller notebook", "context 32k") if ctx_len > 32768 else None
            out.append({"text": "Part of the model runs on the CPU, so answers are slower.", "action": action})
        if fill is not None and fill >= NOTEBOOK_NUDGE_PCT:
            out.append({"text": "The notebook is filling up, so the model may forget the start of a long chat.",
                        "action": _notebook_action(fill, ctx_len, alert_pct, ctx_max)})
    return out


def build(snapshot, now=None) -> dict:
    """The page's view of one snapshot: state, word, verdict, lines, stations, budget, needs,
    events, requests, tiles and refresh_s. JSON-safe. `now` makes the countdown testable."""
    now = _aware(now)
    state = snapshot.get("state") or "STOPPED"
    model = snapshot.get("model") or {}
    settings = snapshot.get("settings") or {}
    gpu = snapshot.get("gpu") or {}
    vram = snapshot.get("vram") or {}
    fill = snapshot.get("context_fill")
    alert_pct = settings.get("alert_context_pct", 85)
    hot_at = settings.get("alert_gpu_c", 84)
    name = model.get("name") or None
    ctx_len = model.get("context_length") or 0
    ctx_max = _real_max(snapshot)
    has_model = bool(model) and state != "UNLOADED" and state != "STOPPED"
    countdown = _countdown(model, now) if has_model else None
    temp = _real(gpu.get("temp_c"))
    hot = temp is not None and temp >= hot_at
    spills = bool(vram.get("spills")) and has_model

    rows = snapshot.get("requests") or []
    pass_station = _pass_station(snapshot.get("pass_port"), snapshot.get("in_flight") or 0)
    lines = [_workshop(state, name, countdown if state == "IDLE" else None)]
    if has_model:
        lines.append(_notebook(fill, ctx_len, alert_pct, ctx_max))
        lines.append(_card(spills, hot, ctx_len, gpu))
    lines.extend(_request_lines(rows))
    return {
        "state": state,
        "word": WORDS.get(state, state),
        "verdict": VERDICTS.get(state, "").replace("{name}", name or "The model"),
        "lines": lines,
        "stations": _stations(state, name, model or None, countdown, vram, gpu, hot, spills, pass_station),
        "budget": _budget(model, vram, fill if has_model else None, ctx_len, alert_pct),
        "needs": _needs(state, name, spills, fill, ctx_len, alert_pct, ctx_max),
        "events": _events(rows),
        "requests": _requests(rows),
        "commands": list(homeport_commands.COMMANDS),
        "tiles": homeport_tiles.build(snapshot),
        "choices": homeport_commands.choices(snapshot.get("installed") or [],
                                             [r["name"] for r in snapshot.get("agents") or []]
                                             or homeport_commands.REWIRABLE),
        "models": homeport_tiles.model_rows(snapshot.get("installed") or []),
        "log": snapshot.get("log"),
        "refresh_s": settings.get("refresh_s", 1),
        "header": homeport_screens.header(state, name),
        "live": _live(snapshot, now, model, gpu, rows, has_model, spills, hot, fill, alert_pct),
        "screens": _screens(snapshot, name if has_model else None, rows, state, spills if has_model else None,
                            None if temp is None else hot, has_model, model, vram),
    }
