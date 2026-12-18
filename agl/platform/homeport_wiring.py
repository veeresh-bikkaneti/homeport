"""Homeport wiring: the platform reads one snapshot needs, run once per refresh.

This module is the only place Homeport's platform facts are wired. It points Ollama at 127.0.0.1 (a `localhost`
lookup costs about two seconds on Windows), asks Ollama once per refresh (GET /api/ps answers both "is the service
up" and "what is loaded"), and runs that read and the GPU read side by side. The root homeport.py calls begin()
before each snapshot and builds the ports namespace from wire().
"""
import concurrent.futures
import functools
import os
import threading
import time
import types
from urllib.parse import urlsplit, urlunsplit

from agl.platform import config, gpu, homeport_store, http, ollama, ollama_live

GPU_TTL = 5.0  # seconds a GPU reading stays fresh: nvidia-smi takes about 1.7 s to answer
TIMEOUT = 3
LOOPBACK = "127.0.0.1"


def loopback_base(base):
    """The same base with a `localhost` host swapped for 127.0.0.1. The port and the rest stay as they are.
    A base whose port will not parse comes back unchanged: `stop` builds this too, and the Ollama read reports it."""
    try:
        parts = urlsplit(base)
        if (parts.hostname or "").lower() != "localhost":
            return base
        port = parts.port
    except ValueError:
        return base
    netloc = LOOPBACK + (f":{port}" if port else "")
    return urlunsplit(parts._replace(netloc=netloc))


def ollama_base():
    """Where the Homeport reads and the pass-through point: Ollama's API base, loopback-named."""
    return loopback_base(config.ollama_api_base())


def configured_model():
    """LOCAL_LLM_MODEL from the environment (the .env file is loaded there at start), or None."""
    return os.environ.get("LOCAL_LLM_MODEL") or None


class Wiring:
    """The reads for one Homeport process. begin() starts them; the readers return what they produced."""

    def __init__(self, *, base=None, get_json=None, read_gpu=None, clock=None, gpu_ttl=None, timeout=TIMEOUT):
        self.base = loopback_base(base if base is not None else config.ollama_api_base())
        self._get_json = get_json if get_json is not None else http.get_json
        self._read_gpu = read_gpu if read_gpu is not None else gpu.read_gpu
        self._clock = clock if clock is not None else time.monotonic
        self._gpu_ttl = GPU_TTL if gpu_ttl is None else gpu_ttl
        self._timeout = timeout
        self._lock = threading.Lock()
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=2, thread_name_prefix="homeport-read")
        self._ps = None
        self._gpu = None
        self._gpu_value = None
        self._gpu_at = None

    def begin(self):
        """Start this refresh's two reads side by side. The readers below wait for them."""
        self._ps = self._pool.submit(self._fetch_ps)
        self._gpu = self._pool.submit(self._gpu_reading)

    def _fetch_ps(self):
        """One GET of /api/ps: (service answered, payload). Any failure is (False, None)."""
        try:
            return True, self._get_json(f"{self.base.rstrip('/')}/api/ps", timeout=self._timeout)
        except Exception:
            return False, None

    def _gpu_reading(self):
        """nvidia-smi through the read_gpu callable, reused for a few seconds on the injected clock."""
        with self._lock:
            now = self._clock()
            if self._gpu_at is None or now - self._gpu_at >= self._gpu_ttl:
                self._gpu_value = self._read_gpu()
                self._gpu_at = now
            return self._gpu_value

    def check_service(self):
        if self._ps is None:
            self.begin()
        return self._ps.result()[0]

    def loaded_models(self):
        if self._ps is None:
            self.begin()
        _up, payload = self._ps.result()
        return ollama_live.loaded_models(self.base, get_json=lambda *args, **kwargs: payload)

    def read_gpu(self):
        if self._gpu is None:
            self.begin()
        return self._gpu.result()


def _show(base, tag):
    """The /api/show dict for one installed model, read from this process's Ollama, or None."""
    return ollama.show(tag, base)


def wire(*, base=None, get_json=None, read_gpu=None, store=None, clock=None, gpu_ttl=None):
    """The `ports` namespace the snapshot reads. Call ports.begin() before each snapshot."""
    w = Wiring(base=base, get_json=get_json, read_gpu=read_gpu, clock=clock, gpu_ttl=gpu_ttl)
    saved = store if store is not None else homeport_store
    return types.SimpleNamespace(
        ollama=types.SimpleNamespace(check_service=w.check_service,
                                     installed_details=functools.partial(ollama.installed_details, w.base),
                                     show=functools.partial(_show, w.base),
                                     loaded_models=w.loaded_models),
        gpu=types.SimpleNamespace(read_gpu=w.read_gpu),
        store=types.SimpleNamespace(load=saved.load, save=saved.save),
        begin=w.begin,
    )
