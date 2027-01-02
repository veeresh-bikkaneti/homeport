"""C2 relay: a small HTTP server on 127.0.0.1 that forwards a coding app's requests to Ollama. It refuses web
pages from other sites and anything off the allowlist (agl.core.relay_trim.refusal). It changes two things:
chat requests bigger than the window are trimmed (older turns dropped, long texts shortened, never refused), and
/api/show reports the real window. Replies stream back as they arrive, so NDJSON streaming and tool calls pass
through intact. It never changes Ollama's own settings.

The trim and /api/show decisions arrive as callables from the caller; this module holds only I/O.
The request hooks (`on_request`, `on_done`) get plain dicts; agl.core.requests turns them into log rows.
"""
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agl.core import flags, relay_trim, requests
from agl.platform import http, port_probe
from agl.platform.request_deadline import RequestDeadline

HOST = "127.0.0.1"   # loopback only: the relay is never reachable from another machine
TIMEOUT = 600        # a long answer from a big model can take minutes
CHUNK = 8192
TAIL_BYTES = 64 * 1024  # the most of a reply the relay keeps: enough for the final object, never the whole body
PORT_MAX = 65535
# Room for a long chat with tool results and a few base64 images: a 128k-token window is about 0.5 MiB of text
# at 4 characters a token (inferred).
MAX_BODY = 32 * 1024 * 1024
# Requests served at once. 16 rather than 8 because an app may ask /api/show for every model together (inferred).
MAX_ACTIVE = 16
READ_ERRORS = http.ANSWERED_ERRORS + http.NETWORK_ERRORS  # Ollama stopped mid-reply
DRAIN_TIMEOUT = 5  # how long a refused request may take to hand over the body we throw away
SKIP_HEADERS = {"host", "content-length", "connection", "accept-encoding"}


class Tail:
    """The last TAIL_BYTES of a reply. Enough to find the final JSON object, and no more."""

    def __init__(self, limit=TAIL_BYTES):
        self.limit = limit
        self.data = b""

    def feed(self, chunk):
        self.data = (self.data + chunk)[-self.limit:]


class Relay(RequestDeadline, BaseHTTPRequestHandler):
    """One request. serve() binds upstream, window and the decisions on a subclass."""
    timeout = TIMEOUT  # a client that stalls gives its slot back in the end
    slots = threading.BoundedSemaphore(MAX_ACTIVE)
    upstream = window = chat_paths = None
    trim = patch_show = loopback_host = log = learn = None  # staticmethods set by serve()
    on_request = on_done = on_sent = None           # staticmethods set by serve(), or None

    def log_message(self, *args):  # quiet: our own log line says what matters
        pass

    def _forward(self, method):
        if not self.loopback_host(self.headers.get("Host")):
            self.send_error(403, "The relay answers only requests addressed to localhost or 127.0.0.1")
            return
        refused = relay_trim.refusal(method, self.path, self.headers)
        if refused:
            self.send_error(*refused)
            return
        if "chunked" in self.headers.get("Transfer-Encoding", "").lower():
            self.send_error(411, "Send a Content-Length: the relay does not read chunked requests")
            return
        size = self._body_size()
        if size is None:
            return
        if not self.slots.acquire(blocking=False):
            self._drain(size)
            self.send_error(503, "The relay is busy: try again in a moment")
            return
        try:
            self._pass_on(method, size)
        except RecursionError:  # JSON nested past the parser's stack; nothing was sent yet
            self.send_error(400, "The request is nested too deeply")
        finally:
            self.slots.release()

    def _body_size(self):
        """The declared body length, or None after answering 400 (not a number) or 413 (too big)."""
        raw = (self.headers.get("Content-Length") or "0").strip()
        if not re.fullmatch(r"[0-9]+", raw):
            self.send_error(400, "Content-Length must be a whole number")
        elif len(raw) > len(str(MAX_BODY)) or int(raw) > MAX_BODY:
            self._drain(MAX_BODY)
            self.send_error(413, f"The request is bigger than the relay's {MAX_BODY}-byte limit")
        else:
            return int(raw)
        return None

    def _drain(self, size):
        """Read and drop up to `size` bytes, so closing the connection does not reset it before the client
        has read our answer. A bigger body than that may still see a reset."""
        if getattr(self, "connection", None):
            self.connection.settimeout(DRAIN_TIMEOUT)
        try:
            while size > 0 and (chunk := self.rfile.read(min(CHUNK, size))):
                size -= len(chunk)
        except OSError:
            pass  # the client stalled or left: answer anyway

    def _pass_on(self, method, size):
        data = self.rfile.read(size) if size else None
        if not self.body_received():
            return
        path = self.path.split("?", 1)[0]
        meta = requests.meta_for(path, data, self.headers.get("User-Agent"), time.monotonic())
        if data and path in self.chat_paths:
            data = self._trimmed(data)
        if data and (path in self.chat_paths or path == "/api/generate"):
            data = self._with_cpu_option(data)
        if data and (path in self.chat_paths or path == "/api/generate"):
            meta["settings"] = requests.settings_for(data)  # numbers only, from the bytes the model is about to get
            self._notify(self.on_sent, meta, data)  # after trimming: the bytes the model is about to get
        headers = {k: v for k, v in self.headers.items() if k.lower() not in SKIP_HEADERS}
        tail = Tail()
        self._notify(self.on_request, meta)
        try:
            self._relay_reply(method, path, headers, data, meta, tail)
        finally:
            meta["end"] = time.monotonic()
            final = requests.last_object(tail.data)
            if data and path in self.chat_paths:
                self._notify(self.learn, data, final)
            self._notify(self.on_done, meta, final)

    def _relay_reply(self, method, path, headers, data, meta, tail):
        try:
            resp = http.open_url(self.upstream + self.path, timeout=TIMEOUT, method=method, headers=headers,
                                 data=data, opener=http.same_host_opener())
        except http.ANSWERED_ERRORS as exc:
            resp = exc  # Ollama answered with an error: pass it through as it is
        except (*http.NETWORK_ERRORS, ValueError) as exc:  # ValueError: an --upstream that is not http(s)
            self._bad_gateway(meta, exc)
            return
        with resp:
            status = getattr(resp, "status", None) or getattr(resp, "code", 502)
            meta["http_status"] = status
            if path == "/api/show" and status == 200:
                self._show(resp, status, meta, tail)
                return
            ending = relay_trim.Ending(path, resp.headers.get("Content-Type") if status == 200 else None)
            self._client_may_close(meta, self._stream, resp, status, tail, meta, ending)

    def _show(self, resp, status, meta, tail):
        try:
            body = resp.read()
        except READ_ERRORS as exc:
            meta["cut"] = True
            self._bad_gateway(meta, exc)
            return
        tail.feed(body)
        meta["first"] = time.monotonic()
        self._client_may_close(meta, self._send, status, resp.headers, self._shown(body))

    def _bad_gateway(self, meta, exc):
        meta["http_status"] = 502
        self.send_error(502, f"Ollama did not answer at {self.upstream}: {exc.__class__.__name__}")

    def _client_may_close(self, meta, fn, *args):
        """A client that hangs up early is a Cut, not an error."""
        try:
            fn(*args)
        except ConnectionError:
            meta["cut"] = True

    def _stream(self, resp, status, tail, meta, ending):
        self.send_response(status)
        for k, v in resp.headers.items():
            if k.lower() not in ("content-length", "connection", "transfer-encoding"):
                self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        while True:
            try:
                chunk = resp.read1(CHUNK) if hasattr(resp, "read1") else resp.read(CHUNK)
            except READ_ERRORS:
                meta["cut"] = True
                return
            if not chunk:
                break
            if meta["first"] is None:
                meta["first"] = time.monotonic()
            tail.feed(chunk)
            ending.feed(chunk)
            self.wfile.write(chunk)
            self.wfile.flush()
        if ending.missing() or getattr(resp, "length", None):  # no final line, or fewer bytes than promised
            meta["cut"] = True

    def _notify(self, hook, *args):
        if hook is None:
            return
        try:
            hook(*args)
        except Exception as exc:  # a broken log must never break the pass-through
            self.log(f"[relay] hook failed: {exc.__class__.__name__}")

    def _window(self):
        """The window for this request: serve() takes a number, or a callable that is read each time."""
        return self.window() if callable(self.window) else self.window

    def _trimmed(self, data):
        try:
            body = json.loads(data.decode("utf-8"))
        except ValueError:
            return data  # not JSON: forward it as it is and let Ollama answer
        window = self._window()
        new, cut = self.trim(body, window)
        if new is body:  # nothing dropped and nothing shortened: forward the bytes as they came
            return data
        what = relay_trim.describe(cut, getattr(cut, "shortened", 0), getattr(cut, "last", False))
        self.log(f"[relay] trimmed the request to fit the {window}-token window: {what}")
        return json.dumps(new, ensure_ascii=False).encode("utf-8")

    def _with_cpu_option(self, data):
        if not flags.cpu_only(os.environ):
            return data
        try:
            body = json.loads(data.decode("utf-8"))
        except ValueError:
            return data
        updated = flags.apply_cpu_option(body, os.environ)
        return json.dumps(updated, ensure_ascii=False).encode("utf-8")

    def _shown(self, raw):
        try:
            return json.dumps(self.patch_show(json.loads(raw.decode("utf-8")), self._window())).encode("utf-8")
        except ValueError:
            return raw

    def _send(self, status, headers, payload):
        self.send_response(status)
        self.send_header("Content-Type", headers.get("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self._forward("GET")

    def do_POST(self):
        self._forward("POST")

    def do_HEAD(self):
        self._forward("HEAD")

    def do_DELETE(self):
        self._forward("DELETE")


class _Server(ThreadingHTTPServer):
    def server_bind(self):
        self.allow_reuse_address = os.name != "nt"  # on Windows, reuse lets a second process share the port
        port_probe.refuse_if_taken(getattr(self, "server_address", None))  # and 127.0.0.1 can bind over 0.0.0.0
        super().server_bind()


def _bind(port, scan, handler):
    """The first free port from `port` to `port + scan` (capped at the last port). Raises the last OSError when none is free."""
    last = OSError(f"no free port from {port} to {port + scan}")
    for candidate in range(port, min(port + scan, PORT_MAX) + 1):
        try:
            return _Server((HOST, candidate), handler)
        except OSError as exc:
            last = exc
    raise last


def serve(port, upstream, window, *, trim, patch_show, chat_paths, loopback_host, log=print,
          on_request=None, on_done=None, learn=None, on_sent=None, scan=0):
    """Start the relay in a daemon thread. Returns (server, port): the port it got, which may be a later one than `port`.

    `window` is an int, or a zero-argument callable read on each request.

    on_request(meta) fires when a request starts; on_done(meta, final) fires when it ends, with the last JSON
    object of the reply (or None). Call server.shutdown() to stop it.
    """
    bound = type("BoundRelay", (Relay,), {
        "upstream": upstream.rstrip("/"), "window": staticmethod(window) if callable(window) else window,
        "chat_paths": tuple(chat_paths), "slots": threading.BoundedSemaphore(MAX_ACTIVE),
        "trim": staticmethod(trim), "patch_show": staticmethod(patch_show),
        "loopback_host": staticmethod(loopback_host), "log": staticmethod(log),
        "on_request": staticmethod(on_request) if on_request else None,
        "on_done": staticmethod(on_done) if on_done else None,
        "learn": staticmethod(learn) if learn else None,
        "on_sent": staticmethod(on_sent) if on_sent else None})
    server = _bind(port, scan, bound)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]
