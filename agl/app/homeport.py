"""Homeport snapshot: live Ollama, GPU and saved settings combined into one JSON-safe dict.

All hardware/service/file facts arrive through `ports` (see agl.core.homeport_ports), so this
module imports only agl.core and agl.app.homeport_facts and does no I/O itself.
"""

from agl.app import homeport_facts
from agl.core import homeport_settings, usage


def _context_fill(loaded, requests):
    """Percent of the loaded model's window the newest request for that model used, or None.
    No request log, or no request for this model, means the fill is not known."""
    if not loaded or requests is None:
        return None
    last = None
    for req in requests:
        if req.get("model") == loaded.get("name"):
            last = req
    if last is None:
        return None
    used = (last.get("prompt") or 0) + (last.get("answer") or 0)
    if not used:  # the request gave no counts, which is not the same as an empty window
        return None
    return usage.context_fill(used, loaded.get("context_length"))


def snapshot(ports, requests=None, in_flight=0, pass_port=None) -> dict:
    """Build the Homeport snapshot: state, service flag, loaded model, VRAM split, context fill,
    GPU readings, merged settings and plain-words captions. The result is JSON-safe.

    `requests` is the pass-through's request log (dicts with model, prompt, answer token counts,
    newest last) or None; `in_flight` is how many requests are being answered right now;
    `pass_port` is the port the pass-through listens on, or None when it is not running."""
    service_up = bool(ports.ollama.check_service())
    rows = ports.ollama.loaded_models()
    loaded = rows[0] if rows else None
    count = int(in_flight or 0)
    st = usage.state(service_up, loaded, count)
    vram = usage.vram_split((loaded or {}).get("size") or 0, (loaded or {}).get("size_vram") or 0)
    gpu = ports.gpu.read_gpu()
    settings = homeport_settings.merge(ports.store.load())
    result = {
        "state": st,
        "service_up": service_up,
        "model": loaded,
        "vram": vram,
        "context_fill": _context_fill(loaded, requests),
        "gpu": gpu,
        "settings": settings,
        "in_flight": count,
    }
    fits = homeport_facts.context_max(ports, loaded, gpu)
    if fits is not None:  # the biggest window the card can hold; absent when any reading is missing
        result["context_max"] = fits
    if requests is not None:
        result["requests"] = list(requests)
    if pass_port is not None:
        result["pass_port"] = pass_port
    result["captions"] = usage.captions(result)
    return result
