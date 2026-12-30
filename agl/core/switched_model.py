"""The model last switched to on the page, held in memory only (D2).

It is set by a switch (or a switch to the model already loaded), and it stays until the next switch or until
Homeport stops. No file, no log, no request store.
"""
import threading

_lock = threading.Lock()
_name = None


def note(model):
    """Remember the model just switched to. None or blank forgets it."""
    global _name
    with _lock:
        _name = (model or "").strip() or None


def current():
    with _lock:
        return _name
