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


def reading(value, unit=None, reason="This build does not report it."):
    """A value with its unit, or a not_reported reason when the value is missing."""
    if value is None or isinstance(value, bool):
        return {"not_reported": reason}
    out = {"value": value}
    if unit:
        out["unit"] = unit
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


def live(sample, at, gpu=None, speed=None, used=None, window=None, unload_s=None, keep=False, spills=None):
    """The live readings. `speed` and `used` describe the last finished request. `spills` is None with no model."""
    out = {"at": at, "keep": keep, "note": {"title": "", "text": ""},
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


def model_list(installed, loaded):
    """Installed models with their fit in words and the command that switches to each."""
    return [{"name": m["name"], "loaded": m["name"] == loaded, "cmd": f"switch {m['name']}",
             "can_switch": m["name"] != loaded and m.get("fit") != "too big",
             "fit_text": reading(FIT_TEXT.get(m.get("fit")), reason=NO_FIT)} for m in installed]


def _seconds(row, *keys):
    values = [row.get(key) for key in keys]
    return None if any(v is None for v in values) else round(sum(values), 1)


def request_row(row, speed, at):
    """One finished request. `speed` and the clock time `at` are worked out by the caller."""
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
            "total": reading(_seconds(row, "read_s", "write_s"), "s", NOT_GIVEN)}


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
        out.append({"name": agent["name"], "wired": bool(agent.get("wired")),
                    "through_text": "Goes through Homeport." if agent.get("wired") else "Does not go through Homeport.",
                    "last_request": reading(last, reason="No finished request from it yet."),
                    "connect_cmd": "" if agent.get("wired") else "rewire"})
    return out


def screens(name, events, port, models=(), requests=(), checks=(), agents=(), record_text=False):
    """The five screens. `requests` are newest first."""
    requests = list(requests)[:SHOWN_REQUESTS]
    return {
        "chat": {"switched_model": reading(None, reason="Nothing was switched on this page."),
                 "loaded_model": reading(name, reason=NO_MODEL)},
        "monitor": {"requests": requests, "health": list(checks)},
        "agents": {"list": agent_list(agents, requests), "record_text": record_text,
                   "passthrough": reading(port, reason="The pass-through is not running.")},
        "models": {"list": list(models)},
        "log": {"events": [{"at": e["t"], "level": e["level"], "text": e["text"]} for e in events]},
    }
