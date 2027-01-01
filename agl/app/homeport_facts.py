"""Homeport facts: what the deck, the page and the command engine read. Nothing here changes a thing.

Platform work arrives through `host` (the adapters the shell wires in) and `ports` (the snapshot reads). This
module imports only agl.core and the standard library.
"""

import functools
import os
import pathlib
import threading
import time

from agl.core import agent_config, context_guard, homeport_commands, homeport_tiles, pull_gate, usage, window_fit

HISTORY_KEEP = 50  # request rows the page and the deck read on each refresh
FAILED_SHOW_RETRY_S = 30.0  # retry a failed /api/show read after this many seconds; successes stay cached


class Live:
    """The running pass-through as the snapshot sees it: its tracker, the rows logged before this run, its port."""

    def __init__(self, tracker, history):
        self.tracker = tracker
        self.history = history
        self.port = None

    def rows(self):
        """Logged rows from earlier runs plus this run's finished ones, oldest first."""
        return (self.history + self.tracker.recent(HISTORY_KEEP))[-HISTORY_KEEP:]


class Control:
    """What one running Homeport remembers for its stop path: that a stop was asked for, and the model it loaded."""

    def __init__(self, project=None):
        self.stopping = threading.Event()
        self.loaded = None
        self.cut = False  # `stop now`: do not wait for an answer being written
        self.no_save = False  # `stop uninstall`: the memory index is not saved, the uninstall removes it
        self.project = project  # --project: whose memory index the stop path saves


def saved_state(host):
    """The state file, with owns_ollama cleared when the Ollama pid it records is gone."""
    saved = host.life.read_state() or {}
    if saved.get("owns_ollama") and not host.life.pid_alive(saved.get("ollama_pid")):
        saved = dict(saved, owns_ollama=False)
    return saved


def vram_gb(total_mb):
    return total_mb / 1024 if isinstance(total_mb, (int, float)) and not isinstance(total_mb, bool) else None


_KV_SEEN = {}  # (name, size, window env, cache env) -> GiB or (None, failed_at): retry failures after FAILED_SHOW_RETRY_S
_SHAPE_SEEN = {}  # (name, cache env) -> (KV bytes a token, trained window) or (None, failed_at)


def _fresh_miss(cache, key, now):
    """True when `key` is missing or holds a failed reading whose retry window has elapsed."""
    if key not in cache:
        return True
    value = cache[key]
    return isinstance(value, tuple) and len(value) == 2 and value[0] is None and now - value[1] >= FAILED_SHOW_RETRY_S


def _cached_value(cache, key):
    value = cache.get(key)
    if isinstance(value, tuple) and len(value) == 2 and value[0] is None:
        return None
    return value


def _kv_gib(ports, name, size_gb, shows, clock=time.monotonic):
    """The cache the model menu counts for an installed model (window_fit.kv_gib_for), or None: ports cannot show a
    model, the call failed, or the shape is missing. Failed reads retry after FAILED_SHOW_RETRY_S; successes stay
    cached. `shows` is how many reads this pass may still make."""
    show = getattr(ports.ollama, "show", None)
    if show is None:
        return None
    key = (name, size_gb, os.environ.get("OLLAMA_CONTEXT_LENGTH"), os.environ.get("OLLAMA_KV_CACHE_TYPE"))
    now = clock()
    if _fresh_miss(_KV_SEEN, key, now):
        if shows[0] <= 0:
            return None
        shows[0] -= 1
        try:
            found = window_fit.kv_gib_for(name, show(name), os.environ.get)
            _KV_SEEN[key] = (None, now) if found is None else found
        except Exception:
            _KV_SEEN[key] = (None, now)
            return None
    return _cached_value(_KV_SEEN, key)


def _shape(ports, name, clock=time.monotonic):
    """The loaded model's KV bytes a token and trained window. Successes stay cached; failures (None or exception)
    retry after FAILED_SHOW_RETRY_S so a deck recovers after an Ollama restart."""
    show = getattr(ports.ollama, "show", None)
    if show is None:
        return None
    kv_type = os.environ.get("OLLAMA_KV_CACHE_TYPE")
    key = (name, kv_type)
    now = clock()
    if _fresh_miss(_SHAPE_SEEN, key, now):
        try:
            shown = show(name)
            per_token = window_fit.kv_bytes_per_token((shown or {}).get("model_info"), kv_type)
            _SHAPE_SEEN[key] = (per_token, context_guard.trained_max(shown)) if per_token else (None, now)
        except Exception:
            _SHAPE_SEEN[key] = (None, now)
    return _cached_value(_SHAPE_SEEN, key)


def context_max(ports, loaded, gpu):
    """The largest context window (a `context` command's tokens) the card can hold for the loaded model, or None when
    any reading is missing. 0 means not even 16K. The same sum the model menu uses: free memory plus the model's own
    share, less its weights x headroom, against the cache the window needs (window_fit.room_gib, largest_window)."""
    name = (loaded or {}).get("name")
    shape = _shape(ports, name) if name else None
    if shape is None:
        return None
    per_token, trained = shape
    size, now = loaded.get("size"), loaded.get("context_length")
    total, used = (gpu or {}).get("vram_total_mb"), (gpu or {}).get("vram_used_mb")
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in (size, now, total, used)):
        return None
    room = window_fit.room_gib((total - used) / 1024, size - per_token * now, loaded.get("size_vram"))
    return window_fit.largest_window(room, per_token, trained)


def installed(ports, gb, fits=True):
    """The installed models. `fits=False` skips the fit and its per-model /api/show reads: names only."""
    shows = [window_fit.MAX_KV_SHOWS]
    return [{"name": d["name"], "fit": homeport_commands.fit_of(d.get("size_gb"), gb,
                                                                kv_gb=_kv_gib(ports, d["name"], d.get("size_gb"), shows))
             if fits else None, "size_gb": d.get("size_gb")}
            for d in ports.ollama.installed_details().values()]


def vram_after(host, loaded, total_mb, tokens):
    """The "VRAM after" raw line for a window of `tokens`: the loaded model's weights (its size less the cache it
    holds now) plus the cache for the new window, from the model's own shape. "not reported" when any part is missing."""
    shown = host.ollama.show(loaded["name"], host.base) if loaded else None
    per_token = window_fit.kv_bytes_per_token((shown or {}).get("model_info"))
    size, now = (loaded or {}).get("size"), (loaded or {}).get("context_length")
    weights = size - per_token * now if per_token and isinstance(size, int) and isinstance(now, int) else None
    return homeport_commands.vram_line(weights, per_token, tokens, total_mb)


def pass_port(host, live, state):
    """This process's pass-through, else the one a running Homeport recorded (the deck has none of its own)."""
    if live:
        return live.port
    pid = state.get("pid")
    return state.get("pass_port") if pid and host.life.pid_alive(pid) else None


def pull_plan(host, tag, resolve=None, disk=None):
    """Size and free disk for the question `get` asks, through the same disk rule the download gate uses."""
    found = (resolve or host.resolve_size)(tag, None)
    free, total = (disk or host.life.disk_gb)()
    if free is None:
        return {"ok": False, "why": "The free disk space could not be read, so nothing is downloaded.", "raw": ""}
    ok, _after = pull_gate.check_disk({"free_disk_gb": free, "disk_total_gb": total, "size_gb": found and found["gb"]})
    size = pull_gate.size_line(found["gb"], found["source"]) if found else "not reported"
    return {"ok": ok, "why": "There isn't enough free disk space for that model, so nothing is downloaded.",
            "raw": f"size: {size}; free disk: {free:.0f} GB"}


def facts(ports, host, live, state=None, fits=True):
    """What the command engine decides from: state, requests in flight, the loaded model, installed models and
    their fit on this card, and whether run.py (or Homeport) started the Ollama that is running."""
    state = state or {}
    ports.begin()
    rows = ports.ollama.loaded_models()
    loaded = rows[0] if rows else None
    in_flight = live.tracker.in_flight if live else 0
    total_mb = ports.gpu.read_gpu().get("vram_total_mb")
    owns = bool(state.get("owns_ollama"))
    return {"state": usage.state(ports.ollama.check_service(), loaded, in_flight), "in_flight": in_flight,
            "loaded": loaded.get("name") if loaded else None, "owns_ollama": owns,
            "ollama_pid": state.get("ollama_pid") if owns else None,
            "installed": installed(ports, vram_gb(total_mb), fits),
            "vram_after": functools.partial(vram_after, host, loaded, total_mb),
            "pass_port": pass_port(host, live, state), "plan": functools.partial(pull_plan, host)}


def read_log(host):
    path = host.log_path(str(host.life.ROOT / "logs"))
    return homeport_tiles.log_tail(path, host.life.read_text(path), os.path.expanduser("~"))


def agent_texts(host):
    home = pathlib.Path.home()
    return {name: [host.life.read_text(path) for path, _merge in agent_config.targets(
        name, home, None, host.opencode_schema, None)] for name in homeport_commands.REWIRABLE}


def rewirable(host):
    """The agents already set up for a local model, else every agent Homeport can set up."""
    found = homeport_tiles.agent_rows(host.agent_texts(), None)
    return [row["name"] for row in found] or homeport_commands.REWIRABLE


def extras(ports, host, snap, project, pass_port_value):
    """What the tiles, the completion lists and the log tab draw, read fresh for each snapshot. Read-only."""
    saved = host.life.read_text(os.path.join(project, ".agl", "checkpoint.md")) if project else None
    return dict(snap, installed=installed(ports, vram_gb((snap.get("gpu") or {}).get("vram_total_mb"))),
                window=(snap.get("model") or {}).get("context_length"), log=read_log(host),
                checkpoint=homeport_tiles.progress(saved) if saved else None,
                agents=homeport_tiles.agent_rows(host.agent_texts(), pass_port_value))


def login_view(host):
    now = host.life.login_state()
    return {"label": "Start at login", "available": now["available"], "on": now["on"], "reason": now["reason"] or ""}

