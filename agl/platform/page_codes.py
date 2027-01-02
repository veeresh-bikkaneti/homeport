"""Single-use codes that let a page collect the run token. Standard library only."""

import secrets
import threading
import time

TTL = 120  # seconds a code stays good


class Codes:
    """The live codes of one page server. Each works once, and only for TTL seconds."""

    def __init__(self, clock=time.monotonic, ttl=TTL):
        self._clock, self._ttl = clock, ttl
        self._lock = threading.Lock()
        self._live = {}  # code -> the time it stops working

    def mint(self) -> str:
        code = secrets.token_urlsafe(24)
        with self._lock:
            now = self._clock()
            self._live = {key: end for key, end in self._live.items() if end > now}
            self._live[code] = now + self._ttl
        return code

    def take(self, code) -> bool:
        """True once for a live code. The lock and the pop make two callers unable to both win."""
        if not isinstance(code, str):
            return False
        with self._lock:
            end = self._live.pop(code, None)
            return end is not None and self._clock() < end
