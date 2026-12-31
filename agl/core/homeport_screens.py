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


def screens(name, events, port):
    """The five screens. Monitor requests and the agent and model lists are empty until their readings are wired."""
    return {
        "chat": {"switched_model": reading(None, reason="Nothing was switched on this page."),
                 "loaded_model": reading(name, reason=NO_MODEL)},
        "monitor": {"requests": [], "spill": {}, "health": []},
        "agents": {"list": [], "record_text": False, "passthrough": reading(port, reason="Not running in this build.")},
        "models": {"list": []},
        "log": {"events": [{"at": e["t"], "level": e["level"], "text": e["text"]} for e in events]},
    }
