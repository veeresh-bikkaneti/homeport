"""Homeport page server: a loopback HTTP server with a pure router. Standard library only.

route() decides every reply from plain values and never touches a socket, so the rules are testable.
serve() binds 127.0.0.1 and scans a few ports. make_handler() wires route() into http.server.
"""

import hmac
import json
import os
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agl.platform import page_codes, port_probe

HOST = "127.0.0.1"
MAX_BODY = 4096  # the run endpoint reads at most this many bytes; a bigger body is 413
CHAT_MAX_BODY = 512 * 1024  # the chat routes allow a longer body (a message plus a persona); a bigger one is 413
SECURITY = {
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
ASSET_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript",
               ".css": "text/css", ".svg": "image/svg+xml",
               ".glb": "model/gltf-binary"}
API_PATHS = {"/api/view": "view", "/api/snapshot": "snapshot", "/api/telemetry": "telemetry"}
SSE_TYPE = "text/event-stream"
ALLOW = "GET, HEAD, POST"
JSON_TYPE = "application/json"
STREAM_TYPE = "application/x-ndjson; charset=utf-8"
TEXT_TYPE = "text/plain; charset=utf-8"
REQUEST_TIMEOUT = 30  # seconds a connection may sit silent (the relay allows 600 for slow model replies)
REQUEST_DEADLINE = 30  # seconds to deliver a whole request; a trickle of bytes resets the timeout above
SAFE_ERROR_BODY = b"Something went wrong."
METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS")
PLACEHOLDER = (b"<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Homeport</title></head>"
               b"<body><p>Homeport is starting.</p></body></html>")


def new_token() -> str:
    """The per-run token: random, made at start, never written into the code or the tests."""
    return secrets.token_urlsafe(32)


def cached(fn, clock=time.monotonic, ttl=1.0):
    """A zero-argument getter that calls fn at most once per ttl seconds (by the injected clock)."""
    lock = threading.Lock()
    box = {}

    def get():
        with lock:
            now = clock()
            if "at" not in box or now - box["at"] >= ttl:
                box["value"] = fn()
                box["at"] = now
            return box["value"]

    return get


def load_assets(folder) -> dict:
    """{name: (bytes, content type)} for every web file under folder, subfolders included, keyed by its
    forward-slash path ("shell/main.js"). Only the web suffixes load. A missing folder is empty."""
    out = {}
    for root, _dirs, files in os.walk(folder):
        for fname in sorted(files):
            ext = os.path.splitext(fname)[1].lower()
            if ext not in ASSET_TYPES:
                continue
            path = os.path.join(root, fname)
            with open(path, "rb") as fh:
                out[os.path.relpath(path, folder).replace(os.sep, "/")] = (fh.read(), ASSET_TYPES[ext])
    return out


def _safe(name) -> bool:
    return ".." not in name and "\\" not in name and not name.startswith("/")


def _page(assets) -> bytes:
    """index.html (or the placeholder). It carries no token: any local program can ask for it."""
    return assets["index.html"][0] if "index.html" in assets else PLACEHOLDER


def _json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _own_origin(h, host):
    """True when Origin is absent (non-browser/same-origin) or matches this page, and Sec-Fetch-Site isn't cross-site."""
    origin = h.get("origin")
    if origin is not None and origin != f"http://{host}":
        return False
    return (h.get("sec-fetch-site") or "").strip().lower() != "cross-site"


def _get(path, host, headers, handlers, assets, token):
    if path in ("/", "/index.html"):
        return 200, "text/html; charset=utf-8", _page(assets)
    if path == "/healthz":
        return 200, JSON_TYPE, _json({"status": "ok", "app": "homeport"})
    if path in API_PATHS:
        h = {k.lower(): v for k, v in headers.items()}
        # these hold recent requests, usage history and settings, so like /api/events they need the run token
        if not _own_origin(h, host) or not _token_ok(h, token):
            return 403, TEXT_TYPE, b"Forbidden."
        return 200, JSON_TYPE, _json(handlers[API_PATHS[path]]())
    name = path[1:]
    if name in assets and _safe(name):
        data, ctype = assets[name]
        return 200, ctype, data
    return 404, TEXT_TYPE, b"Not found."


def _token_ok(h, token):
    """True when the request carries the per-run token (compared in constant time). `h` has lowercase keys."""
    sent = (h.get("x-homeport-token") or "").encode("utf-8")
    return hmac.compare_digest(sent, token.encode("utf-8"))


def _own_json_post(h, host):
    """True for a JSON request from this page's own origin. A cross-site form or fetch fails this."""
    return ((h.get("content-type") or "").split(";")[0].strip().lower() == JSON_TYPE
            and h.get("origin") == f"http://{host}")


def _size(h):
    try:
        return int(h.get("content-length") or 0)
    except ValueError:
        return 0


def _post(path, host, headers, body, handlers, token):
    """(status, content type, payload) for one POST. Only /api/run, and only with the JSON type, the page's own
    origin and the per-run token (compared in constant time). Anything else is 403; a big body is 413."""
    if path != "/api/run" or "run" not in handlers:
        return 404, TEXT_TYPE, b"Not found."
    h = {k.lower(): v for k, v in headers.items()}
    if not _own_json_post(h, host) or not _token_ok(h, token):
        return 403, TEXT_TYPE, b"Forbidden."
    if _size(h) > MAX_BODY:
        return 413, TEXT_TYPE, b"Too large."
    try:
        data = json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("line"), str):
        return 400, TEXT_TYPE, b"Bad request."
    return 200, JSON_TYPE, _json(handlers["run"](data["line"], data.get("confirm") is True))


def _pair(method, path, host, headers, body, handlers, token):
    """/api/code mints a single-use code for a caller that already holds the run token (a launcher);
    /api/token trades a live code for the token. Both are JSON POSTs from this page's own origin."""
    codes = handlers.get("codes")  # the server's own live codes; none means no pairing
    if codes is None:
        return 404, TEXT_TYPE, b"Not found."
    if method != "POST":
        return 405, TEXT_TYPE, b"Method not allowed."
    h = {k.lower(): v for k, v in headers.items()}
    if not _own_json_post(h, host) or (path == "/api/code" and not _token_ok(h, token)):
        return 403, TEXT_TYPE, b"Forbidden."
    if _size(h) > MAX_BODY:
        return 413, TEXT_TYPE, b"Too large."
    if path == "/api/code":
        return 200, JSON_TYPE, _json({"code": codes.mint()})
    try:
        data = json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not codes.take(data.get("code")):
        return 403, TEXT_TYPE, b"That link was already used or is too old. Open Homeport again."
    return 200, JSON_TYPE, _json({"token": token})


def _reply(status, ctype, payload, extra=None, head=False):
    length = {} if ctype in (STREAM_TYPE, SSE_TYPE) else {"Content-Length": str(len(payload))}
    headers = {"Content-Type": ctype, **length, **SECURITY, **(extra or {})}
    return status, headers, (b"" if head else payload)


def _events(view):
    """The deck's view again and again, as server-sent events. It ends if a reading fails, and the page polls."""
    while True:
        try:
            data = view()
            text = json.dumps(data)
        except Exception:  # noqa: BLE001 - headers are already sent; ending the stream is the only signal left
            return
        yield f"data: {text}\n\n"
        time.sleep(max(0.5, float(data.get("refresh_s") or 1)))


def _push(headers, host, handlers, token):
    h = {k.lower(): v for k, v in headers.items()}
    if "view" not in handlers or not _token_ok(h, token) or not _own_origin(h, host):
        return 403, TEXT_TYPE, b"Forbidden."
    return 200, SSE_TYPE, _events(handlers["view"])


def _chat(method, path, host, headers, body, handlers, token):
    """Home Chat routes, only when a "chat" handler is wired (the feature is on unless
    AGL_HOME_CHAT=0).

    Every call carries the per-run token. A POST must also be JSON from the page's own origin, and a
    big body is 413, like /api/run. route() has already refused any Host that is not this PC."""
    if "chat" not in handlers:
        return 404, TEXT_TYPE, b"Not found."
    h = {k.lower(): v for k, v in headers.items()}
    if not _token_ok(h, token) or not _own_origin(h, host) or (method != "GET" and not _own_json_post(h, host)):
        return 403, TEXT_TYPE, b"Forbidden."
    if _size(h) > CHAT_MAX_BODY:
        return 413, TEXT_TYPE, b"Too large."
    status, payload = handlers["chat"](method, path, headers, body)
    if hasattr(payload, "__next__"):
        return status, STREAM_TYPE, payload  # a reply that is still being written
    return status, JSON_TYPE, _json(payload)


def _exact(method, path, host, headers, body, handlers, token):
    """Exact requests and real errors. They hold prompt text, so every call needs the token and this page's
    origin, and a POST must also be JSON. They are never part of API_PATHS or the push stream."""
    if "exact" not in handlers:
        return 404, TEXT_TYPE, b"Not found."
    h = {k.lower(): v for k, v in headers.items()}
    if method not in ("GET", "POST"):
        return 405, TEXT_TYPE, b"Method not allowed."
    if not _token_ok(h, token) or not _own_origin(h, host) or (method == "POST" and not _own_json_post(h, host)):
        return 403, TEXT_TYPE, b"Forbidden."
    if _size(h) > MAX_BODY:
        return 413, TEXT_TYPE, b"Too large."
    try:
        data = json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        data = None
    status, payload = handlers["exact"](method, path, data)
    return status, JSON_TYPE, _json(payload)


def route(method, path, host, headers, body, *, handlers, assets, token, loopback_host):
    """(status, headers, body bytes) for one request. Pure: no socket, no clock.

    Foreign Host is 403, always: no argument relaxes it. GET and HEAD serve the page, the API, the
    health check and allowlisted assets. POST works only on /api/run (see _post) and the chat routes
    when Home Chat is on. Other methods are 405."""
    if not loopback_host(host):
        return _reply(403, TEXT_TYPE, b"Forbidden: Homeport answers only on localhost.")
    clean = path.split("?", 1)[0]
    if clean in ("/api/code", "/api/token"):
        return _reply(*_pair(method, clean, host, headers, body, handlers, token))
    if clean.startswith("/api/chat"):
        return _reply(*_chat(method, clean, host, headers, body, handlers, token))
    if clean.startswith(("/api/exact", "/api/error/")):
        return _reply(*_exact(method, clean, host, headers, body, handlers, token))
    if method == "POST":
        return _reply(*_post(clean, host, headers, body, handlers, token))
    if method not in ("GET", "HEAD"):
        return _reply(405, TEXT_TYPE, b"Method not allowed.", {"Allow": ALLOW})
    if clean == "/api/events" and method == "GET":
        return _reply(*_push(headers, host, handlers, token))
    status, ctype, payload = _get(clean, host, headers, handlers, assets, token)
    return _reply(status, ctype, payload, head=method == "HEAD")


def send_safe_error(handler, exc, *, label="homeport"):
    """Log the failure to stderr and answer a short 500 with no traceback or internal detail."""
    sys.stderr.write(f"{label}: {handler.command!a} {handler.path!a} failed: {exc!a}\n")
    status, reply_headers, payload = _reply(500, TEXT_TYPE, SAFE_ERROR_BODY)
    handler.send_response(status)
    for key, value in reply_headers.items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(payload)


def safe_handler(handler_cls, *, label="homeport"):
    """Wrap a BaseHTTPRequestHandler subclass so silent clients time out at REQUEST_TIMEOUT (30 s)
    and any uncaught error inside _dispatch answers a short 500 with no traceback."""
    base_dispatch = handler_cls._dispatch

    class SafeHandler(handler_cls):
        timeout = REQUEST_TIMEOUT

        def _dispatch(self):
            try:
                base_dispatch(self)
            except Exception as exc:  # a handler bug must not drop the connection or show a stack to the client
                send_safe_error(self, exc, label=label)

    for method in METHODS:
        if hasattr(SafeHandler, f"do_{method}"):
            setattr(SafeHandler, f"do_{method}", SafeHandler._dispatch)
    return SafeHandler


def write_stream(wfile, frames):
    """Send each frame as it arrives. A reader that hangs up closes `frames`, which stops the model."""
    try:
        for text in frames:
            wfile.write(text.encode("utf-8"))
            wfile.flush()
    except OSError:
        pass  # Stop, or the tab closed
    finally:
        frames.close()


def _hang_up(connection):
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # already gone


def make_handler(*, handlers, assets, token, loopback_host):
    """A BaseHTTPRequestHandler subclass that sends every request through route()."""
    handlers = {**handlers, "codes": page_codes.Codes()}

    class Handler(BaseHTTPRequestHandler):
        timeout = REQUEST_TIMEOUT  # a client that stalls frees its thread instead of holding it

        request_deadline = REQUEST_DEADLINE
        _late = None  # the deadline timer of the request being read

        def log_message(self, *args):  # quiet: nothing is logged per request
            pass

        def handle_one_request(self):
            self._late = threading.Timer(self.request_deadline, _hang_up, (self.connection,))
            self._late.daemon = True
            self._late.start()
            try:
                super().handle_one_request()
            finally:
                self._late.cancel()

        def _dispatch(self):
            try:
                length = min(int(self.headers.get("Content-Length") or 0), CHAT_MAX_BODY)
            except ValueError:
                length = 0
            body = self.rfile.read(length) if length > 0 else None
            if self._late:  # the request is in: a long stream back must not be cut
                self._late.cancel()
            try:
                status, reply_headers, payload = route(
                    self.command, self.path, self.headers.get("Host"), dict(self.headers.items()), body,
                    handlers=handlers, assets=assets, token=token, loopback_host=loopback_host)
            except Exception as exc:  # a handler bug must not drop the connection or show a stack to the client
                send_safe_error(self, exc, label="homeport")
                return
            self.send_response(status)
            for key, value in reply_headers.items():
                self.send_header(key, value)
            self.end_headers()
            if hasattr(payload, "__next__"):
                write_stream(self.wfile, payload)
            else:
                self.wfile.write(payload)

    for method in METHODS:
        setattr(Handler, f"do_{method}", Handler._dispatch)
    return Handler


class _LoopbackServer(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second socket bind a port that is already taken, so the scan
    # would never skip it. Off there; on elsewhere it lets a restart reuse a port in TIME_WAIT.
    allow_reuse_address = os.name != "nt"
    # A reload asks for dozens of files at once. The default line of 5 turned the rest away: a blank page.
    request_queue_size = 128

    def server_bind(self):
        # Windows also lets 127.0.0.1 bind a port another program holds on all interfaces; ask first.
        port_probe.refuse_if_taken(getattr(self, "server_address", None))
        super().server_bind()


def serve(port, *, scan, handler, make_server=_LoopbackServer):
    """Bind 127.0.0.1 on port, or the next `scan` ports on OSError. Returns (server, port actually bound).

    The server runs serve_forever on a daemon thread. Raises the last OSError when no port is free."""
    last = None
    for candidate in range(port, min(port + scan, 65535) + 1):
        try:
            server = make_server((HOST, candidate), handler)
        except OSError as exc:
            last = exc
            continue
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server, candidate
    raise last or OSError(f"no port free from {port}")
