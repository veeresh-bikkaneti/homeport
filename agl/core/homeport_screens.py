"""The page's new view keys: header, live and screens (docs/redesign/contract.md section 3).

Pure: a snapshot in, JSON-safe dicts out. Every reading is {"value", "unit"?} or {"not_reported": reason}. Never
null, never an invented zero. Sentences come from here, not from the page.
"""

GB = 1e9
STATUS_LINES = {
    "STOPPED": "Nothing is running.",
    "UNLOADED": "No model is in memory.",
    "LOADING": "Moving the model into memory.",
    "IDLE": "Loaded and waiting.",
    "GEN": "Writing an answer right now.",
}
CPU_NOT_READ = "The first CPU reading needs a second sample."
RAM_NOT_READ = "This PC did not report its memory."
NO_MODEL = "No model is named right now."
NO_CARD = "No graphics card tool gave this."
NO_REQUEST = "No finished request has reported it yet."
NO_WINDOW = "No model is loaded."
KEPT = "The model is set to stay loaded."
NO_COUNTDOWN = "No unload time was given."
FITS = "The model fits on your graphics card."
SPILLS = "Part of the model runs on the processor, so answers are slower."


def reading(value, unit=None, reason="This build does not report it.", about=False):
    """A value with its unit, or a not_reported reason when the value is missing. `about` marks an estimate."""
    if value is None or isinstance(value, bool):
        return {"not_reported": reason}
    out = {"value": value}
    if unit:
        out["unit"] = unit
    if about:
        out["about"] = True
    return out


def _gb(num_bytes):
    return None if num_bytes is None else round(num_bytes / GB, 1)


def sysload_readings(sample):
    """CPU load in percent and RAM in use and total in GB, from agl/platform/sysload.Sampler.sample()."""
    cpu = sample.get("cpu_pct")
    used, total = _gb(sample.get("ram_used")), _gb(sample.get("ram_total"))
    return {
        "cpu_load": reading(cpu, "%", CPU_NOT_READ),
        "ram_used": reading(used, "GB", RAM_NOT_READ),
        "ram_total": reading(total, "GB", RAM_NOT_READ),
    }


def header(state, name):
    """The header: the server's state word, a one-line status, the model name and what the page may offer."""
    return {
        "state": state,
        "status_line": STATUS_LINES.get(state, ""),
        "model": reading(name, reason=NO_MODEL),
        "can_switch": state in ("IDLE", "UNLOADED", "GEN"),
        "can_unload": state in ("IDLE", "GEN"),
    }


def card_readings(gpu):
    keys = (("gpu_load", "util_pct", "%"), ("gpu_temp", "temp_c", "C"), ("gpu_power", "power_w", "W"),
            ("gpu_mem_used", "vram_used_mb", "MB"), ("gpu_mem_total", "vram_total_mb", "MB"))
    return {out: reading(gpu.get(key), unit, NO_CARD) for out, key, unit in keys}


def live(sample, at, gpu=None, speed=None, used=None, window=None, unload_s=None, keep=False, spills=None, note=None):
    """The live readings. `speed` and `used` describe the last finished request. `spills` is None with no model.
    `note` is the advice card, {title, text}; both empty hides it."""
    out = {"at": at, "keep": keep, "note": note or {"title": "", "text": ""},
           "speed": reading(speed, "tok/s", NO_REQUEST), "context_used": reading(used, "tokens", NO_REQUEST),
           "context_total": reading(window or None, "tokens", NO_WINDOW),
           "unload_in": reading(unload_s, "s", KEPT if keep else NO_COUNTDOWN),
           "fit_text": reading(None if spills is None else SPILLS if spills else FITS, reason=NO_WINDOW)}
    out.update(card_readings(gpu or {}))
    out.update(sysload_readings(sample))
    return out


FIT_TEXT = {"gpu": "Fits on your graphics card.", "split": "Runs partly on the processor, so it will be slow.",
            "too big": "Too big for this PC."}
NO_FIT = "Homeport could not work out whether it fits."
FAILED = {"Error": "The request failed.", "Cut": "The app cut the request off."}
NO_ERROR = "This request had no error."
NO_EDIT = "Homeport can't see whether the edit worked."
NOT_GIVEN = "The app did not report it."
SHOWN_REQUESTS = 20


NO_SIZE = "Homeport did not read this model's size."
OLDER = "Looked up from saved history when they matter"
FIT_WORDS = ("gpu", "split", "too big")


def model_list(installed, loaded):
    """Installed models with their size, their fit and the command that switches to each."""
    return [{"name": m["name"], "fit": m.get("fit") if m.get("fit") in FIT_WORDS else reading(None, reason=NO_FIT),
             "loaded": m["name"] == loaded, "cmd": f"switch {m['name']}",
             "can_switch": m["name"] != loaded and m.get("fit") != "too big",
             "size": reading(_size_text(m.get("size_gb")), reason=NO_SIZE),
             "fit_text": reading(FIT_TEXT.get(m.get("fit")), reason=NO_FIT)} for m in installed]


def _size_text(gb):
    """A size in GB as "4.7 GB", or None when the size is not a number."""
    if isinstance(gb, bool) or not isinstance(gb, (int, float)):
        return None
    return f"{gb:.1f} GB"


def _seconds(row, *keys):
    values = [row.get(key) for key in keys]
    return None if any(v is None for v in values) else round(sum(values), 1)


def request_row(row, speed, at, window=None):
    """One finished request. `speed` and the clock time `at` are worked out by the caller; `window` is the
    context window the request ran with, or None when it is not known."""
    status = row.get("status") or "Done"
    return {"at": at, "from": row.get("agent") or "other", "status": status,
            "model": reading(row.get("model"), reason=NOT_GIVEN),
            "error": reading(FAILED.get(status), reason=NO_ERROR),
            "edit_result": reading(None, reason=NO_EDIT),
            "prompt_tokens": reading(row.get("prompt"), "tokens", NOT_GIVEN),
            "answer_tokens": reading(row.get("answer"), "tokens", NOT_GIVEN),
            "reused_tokens": reading(row.get("reused"), "tokens", NOT_GIVEN),
            "speed": reading(None if speed is None else round(speed, 1), "tok/s", NOT_GIVEN),
            "read": reading(_seconds(row, "read_s"), "s", NOT_GIVEN),
            "write": reading(_seconds(row, "write_s"), "s", NOT_GIVEN),
            "total": reading(_seconds(row, "read_s", "write_s"), "s", NOT_GIVEN),
            **request_facts(row, speed, window)}


SETTING_KEYS = ("temperature", "top_p", "max_tokens", "num_ctx")
CHAT_ENDPOINTS = ("/api/chat", "/v1/chat/completions", "/api/generate")
FAST_TOKENS_PER_S = 10  # from this speed an answer is faster than most people read
SPEED_SLOW = "Slow: you wait a moment between words."
SPEED_MIDDLING = "Steady, about as fast as most people read."
SPEED_FAST = "Steady, and faster than most people read."
NOT_SENT = "This request did not send settings."
SETTINGS_LEFT_OUT = "Homeport did not keep the settings for this request."
NOT_SPLIT = "Only Home Chat splits its request into notes and chat."
NO_SPLIT = "Home Chat did not report this part of the split."
NO_FIRST = "No first word was timed for this request."
NO_LOAD = "Ollama did not report a load time for this request."
NO_ROOM_ROW = "The window size was not reported for this request."
NO_TOKENS = "The token counts were not reported, so the room is not known."
FULL_WINDOW = "This exchange fills the whole window."


def _int(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def settings_of(row):
    """The four settings. An unset one reads "model default"; a request that sent no settings says so."""
    if row.get("endpoint") not in CHAT_ENDPOINTS:
        return {key: reading(None, reason=NOT_SENT) for key in SETTING_KEYS}
    if all(row.get(key) is None for key in ("first_word_s", "load_s") + SETTING_KEYS):
        return {key: reading(None, reason=SETTINGS_LEFT_OUT) for key in SETTING_KEYS}  # an earlier build's row
    return {key: {"value": row[key]} if row.get(key) is not None else {"value": "model default"}
            for key in SETTING_KEYS}


def split_of(row):
    """Home Chat's request in three parts. The notes and chat parts are estimates, so they say about."""
    if row.get("agent") != "home-chat":
        return {key: reading(None, reason=NOT_SPLIT) for key in ("notes", "chat", "answer")}
    return {"notes": reading(row.get("notes_tokens"), "tokens", NO_SPLIT, about=True),
            "chat": reading(row.get("chat_tokens"), "tokens", NO_SPLIT, about=True),
            "answer": reading(row.get("answer"), "tokens", NOT_GIVEN, about=True)}


def speed_note(speed):
    """The sentence under Speed, from the request's own speed."""
    if speed is None:
        return reading(None, reason=NOT_GIVEN)
    if speed < SLOW_TOKENS:
        return {"value": SPEED_SLOW}
    return {"value": SPEED_FAST if speed >= FAST_TOKENS_PER_S else SPEED_MIDDLING}


def context_note(row, window):
    """How many more exchanges this size fit in the window: window // (prompt + answer)."""
    prompt, answer = _int(row.get("prompt")), _int(row.get("answer"))
    if window is None:
        return reading(None, reason=NO_ROOM_ROW)
    if prompt is None or answer is None or prompt + answer <= 0:
        return reading(None, reason=NO_TOKENS)
    room = window // (prompt + answer)
    if room == 0:
        return {"value": FULL_WINDOW}
    return {"value": f"Room for about {room} more {'exchange' if room == 1 else 'exchanges'} this size."}


def request_facts(row, speed, window):
    """The facts the Monitor shows for one request beyond the basics: the first word, the load, the settings,
    the split and the two sentences. Each is a reading, so an old or partial row says what is missing."""
    return {"first_word": reading(row.get("first_word_s"), "s", NO_FIRST),
            "load": reading(row.get("load_s"), "s", NO_LOAD),
            "settings": settings_of(row),
            "split": split_of(row),
            "speed_note": speed_note(speed),
            "context_note": context_note(row, window)}


ADVICE = {"hot": ("The graphics card is running hot.", "Check the laptop's vents."),
          "spill": ("Part of the model runs on the processor.",
                    "Answers are slower. A smaller notebook may let the model fit on the card."),
          "full": ("The notebook is nearly full.", "The model may forget the start of the chat.")}
SLOW_TOKENS = 5  # under this many tokens a second, an answer is slow (agl/core/homeport_view.py uses the same line)


def advice(spills, hot, fill, alert_pct):
    """The one advice card: a hot card first, then a spill, then a nearly full notebook. Empty when none applies."""
    full = fill is not None and fill >= alert_pct
    for showing, key in ((hot, "hot"), (spills, "spill"), (full, "full")):
        if showing:
            title, text = ADVICE[key]
            return {"title": title, "text": text}
    return {"title": "", "text": ""}


NO_SPILL_SHARE = "The share of the model on the graphics card was not reported."
NO_MODEL_SPILL = "No model is loaded, so nothing spills."


def spill(gpu_pct, size_gb, has_model):
    """Where the model sits: the card's share, the processor's share and the size. Missing readings say why."""
    if not has_model:
        return {key: reading(None, reason=NO_MODEL_SPILL) for key in ("gpu_pct", "cpu_pct", "size")}
    gpu = gpu_pct if isinstance(gpu_pct, (int, float)) and not isinstance(gpu_pct, bool) else None
    return {"gpu_pct": reading(gpu, "%", NO_SPILL_SHARE),
            "cpu_pct": reading(None if gpu is None else 100 - gpu, "%", NO_SPILL_SHARE),
            "size": reading(None if isinstance(size_gb, bool) or not isinstance(size_gb, (int, float)) else size_gb,
                            "GB", "The model size was not reported.")}


def health(state, spills, hot, port):
    """Plain checks with a level each. A check that cannot be made says so with level unknown."""
    up = state != "STOPPED"
    out = [{"id": "service", "level": "ok" if up else "bad",
            "text": "The model service answers." if up else "The model service does not answer."}]
    if spills is None:
        out.append({"id": "fit", "level": "unknown", "text": "No model is loaded, so there is no fit to check."})
    else:
        out.append({"id": "fit", "level": "warn" if spills else "ok", "text": SPILLS if spills else FITS})
    if hot is None:
        out.append({"id": "heat", "level": "unknown", "text": "The card temperature is not reported."})
    else:
        out.append({"id": "heat", "level": "warn" if hot else "ok",
                    "text": "The graphics card is running hot." if hot else "The graphics card temperature is fine."})
    out.append({"id": "pass", "level": "ok" if port else "warn",
                "text": "The pass-through is listening." if port else "The pass-through is not running."})
    return out


def agent_list(agents, requests):
    """Configured agents: whether each goes through Homeport and when it last asked for something."""
    out = []
    for agent in agents:
        last = next((r["at"] for r in requests if r["from"] == agent["name"]), None)
        out.append({"name": agent["name"], "through_homeport": {"value": bool(agent.get("wired"))},
                    "last_request": reading(last, reason="No finished request from it yet."),
                    "connect_cmd": "" if agent.get("wired") else f"rewire {agent['name']}"})
    return out


def screens(name, events, port, models=(), requests=(), checks=(), agents=(), record_text=False, switched=None,
            spill_=None):
    """The five screens. `requests` are newest first. `switched` is the model switched on this page, or None."""
    requests = list(requests)[:SHOWN_REQUESTS]
    return {
        "chat": {"switched_model": reading(switched, reason="Nothing was switched on this page."),
                 "loaded_model": reading(name, reason=NO_MODEL)},
        "monitor": {"requests": requests, "health": list(checks),
                    "spill": spill_ or spill(None, None, False)},
        "agents": {"list": agent_list(agents, requests), "record_text": record_text,
                   "passthrough": reading(port, reason="The pass-through is not running.")},
        "models": {"list": list(models), "older": OLDER},
        "log": {"events": [{"at": e["t"], "level": e["level"], "text": e["text"]} for e in events]},
    }
