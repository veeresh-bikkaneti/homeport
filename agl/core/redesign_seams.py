"""What the redesign lanes share while Homeport runs: the switched model, exact requests and raw error text.

Memory only. Nothing here touches disk or a log, and it is all gone when Homeport stops (D2, D3 in
docs/redesign/contract.md). Lane B writes it from Home Chat and switch; lane A reads it and serves it.
"""

import copy
import json
import secrets
import threading
from collections import OrderedDict

KEEP = 20
ENTRY_LIMIT = 1024 * 1024  # bytes of one held request
TOTAL_LIMIT = 8 * ENTRY_LIMIT  # bytes of all held requests together, markers included
CUT_MARKER = b"\n... [cut at 1 MB: Homeport holds only the start of this request]"
ERROR_LIMIT = 2000  # characters of one upstream error
HOME_CHAT = "home_chat"
AGENT = "agent"


class Session:
    def __init__(self):
        self._lock = threading.Lock()
        self._switched = None
        self._capture_agents = False  # off by default: Homeport promises not to hold prompt text
        self._exact = OrderedDict()
        self._errors = OrderedDict()

    @staticmethod
    def new_id():
        return secrets.token_hex(6)

    def note_switch(self, model):
        """A model was switched to on the page. It stays until the next switch or until Homeport stops."""
        self._switched = model or None

    def switched_model(self):
        return self._switched

    def agent_capture(self):
        return self._capture_agents

    def set_agent_capture(self, on):
        """Turn agent request text on or off. Off also drops every agent request and real agent error held."""
        with self._lock:
            self._capture_agents = on is True
            if not self._capture_agents:
                for rid in [key for key, entry in self._exact.items() if entry["source"] == AGENT]:
                    del self._exact[rid]
                for rid, (message, plain) in list(self._errors.items()):
                    if plain is not None:
                        self._errors[rid] = (plain, plain)

    def record(self, request_id, source, request):
        """Hold one exact request, newest last. An agent's is held only while the switch is on."""
        with self._lock:
            if source != HOME_CHAT and not (source == AGENT and self._capture_agents):
                return
            raw = request if isinstance(request, bytes) else json.dumps(request, ensure_ascii=False).encode("utf-8")
            size = len(raw)
            if size > ENTRY_LIMIT:
                request = raw[:ENTRY_LIMIT] + CUT_MARKER
                size = len(request)
            self._exact[request_id] = {"id": request_id, "source": source, "request": copy.deepcopy(request),
                                       "size": size}
            self._exact.move_to_end(request_id)
            while len(self._exact) > KEEP or sum(e["size"] for e in self._exact.values()) > TOTAL_LIMIT:
                self._exact.popitem(last=False)

    def record_error(self, request_id, message, source=AGENT, status=None):
        """Hold one upstream error. It can quote prompt text, so it stays here: never a log or a view.
        An agent's real message is held only while the switch is on; otherwise just the HTTP status."""
        plain = None if source == HOME_CHAT else f"The model service answered HTTP {status}."
        with self._lock:
            if plain is not None and not self._capture_agents:
                message = plain
            self._errors[request_id] = (str(message)[:ERROR_LIMIT], plain)
            self._errors.move_to_end(request_id)
            while len(self._errors) > KEEP:
                self._errors.popitem(last=False)

    def error(self, request_id):
        with self._lock:
            held = self._errors.get(request_id)
            return held[0] if held else None

    def exact(self, request_id):
        """A copy of the held entry, or None."""
        with self._lock:
            entry = self._exact.get(request_id)
            if entry is None:
                return None
            return {key: copy.deepcopy(entry[key]) for key in ("id", "source", "request")}

    def held(self, request_id):
        with self._lock:
            return request_id in self._exact

    def held_ids(self):
        with self._lock:
            return list(self._exact)

    def error_ids(self):
        with self._lock:
            return list(self._errors)


SESSION = Session()
