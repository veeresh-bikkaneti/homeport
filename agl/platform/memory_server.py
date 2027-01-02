"""Memory web server: a loopback HTTP server with a pure router. Standard library only.

route() decides every reply from plain values and never touches a socket, so the rules are testable.
bind() wires route() into http.server. The Host rule is the one Homeport and the relay use
(agl.core.relay_trim.loopback_host): a DNS-rebinding page sends its own Host, so it gets 403.
"""

import json
import os
import re
import sys
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from agl.core.relay_trim import loopback_host
from agl.platform.request_deadline import RequestDeadline

MAX_QUERY_CHARS = 500
MAX_BODY = 4096  # the server reads at most this much of any request body
DIAGRAM_NAME = re.compile(r"^[\w.-]+\.html$")
SECURITY = {
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
# A diagram runs in an opaque origin: its script cannot read /api/search as this site. It may save a file
# (export buttons) and open a link in a new tab; those tabs are not sandboxed. No allow-same-origin, ever.
DIAGRAM_CSP = ("frame-ancestors 'none'; sandbox allow-scripts allow-downloads allow-popups "
               "allow-popups-to-escape-sandbox")
# The default for a site that names no page policy: the page may run nothing. The app passes its real one.
NO_SCRIPT_CSP = "default-src 'none'; frame-ancestors 'none'"
JSON_TYPE = "application/json; charset=utf-8"
TEXT_TYPE = "text/plain; charset=utf-8"
HTML_TYPE = "text/html; charset=utf-8"
READ_METHODS = ("GET", "HEAD")


@dataclass(frozen=True)
class Site:
    """What the router needs from the app: plain callables and the result cap, so a test can pass fakes."""
    health: Callable[[], dict]
    search: Callable[[str, int], list]
    diagram: Callable[[str], bytes | None]
    index: Callable[[], str]
    max_limit: int
    index_csp: str = NO_SCRIPT_CSP  # the policy for the search page at /, which names its own script's hash


def search_params(qs, max_limit):
    """Parse ?q=&limit= into (q, limit, err). On a bad request q and limit are None and err is the 400 body."""
    q = (qs.get("q") or [""])[0].strip()
    if not q or len(q) > MAX_QUERY_CHARS:
        return None, None, f"q must be 1-{MAX_QUERY_CHARS} characters"
    try:
        limit = int((qs.get("limit") or ["5"])[0])
    except ValueError:
        return None, None, "limit must be an integer"
    if limit < 1:
        return None, None, "limit must be >= 1"
    return q, min(limit, max_limit), None


def read_diagram(root, name):
    """The bytes of root/<name>, or None. Only a plain *.html name whose real path stays inside root."""
    f = root / name
    if DIAGRAM_NAME.match(name) and f.is_file() and f.resolve().is_relative_to(root.resolve()):
        return f.read_bytes()
    return None


def diagram_names(root):
    """The *.html file names in root, sorted: the links on the search page."""
    return sorted(p.name for p in root.glob("*.html"))


def _json(obj):
    return json.dumps(obj).encode("utf-8")


def _reply(status, ctype, payload, extra=None, head=False):
    headers = {"Content-Type": ctype, "Content-Length": str(len(payload)), **SECURITY, **(extra or {})}
    return status, headers, (b"" if head else payload)


def _header(headers, name):
    return next((v for k, v in headers.items() if k.lower() == name.lower()), None)


def _get(url, site):
    """(status, content type, payload) for a GET or HEAD on a loopback host."""
    if url.path == "/healthz":
        return 200, JSON_TYPE, _json(site.health())
    if url.path == "/api/search":
        q, limit, err = search_params(parse_qs(url.query, keep_blank_values=True), site.max_limit)  # blank limit= must 400
        if err:
            return 400, JSON_TYPE, _json({"error": err})
        return 200, JSON_TYPE, _json({"query": q, "results": site.search(q, limit)})
    if url.path.startswith("/diagrams/"):
        data = site.diagram(url.path[len("/diagrams/"):])
        if data is None:
            return 404, JSON_TYPE, _json({"error": "not found"})
        return 200, HTML_TYPE, data
    if url.path == "/":
        return 200, HTML_TYPE, site.index().encode("utf-8")
    return 404, JSON_TYPE, _json({"error": "not found"})


def route(method, target, host, headers, body=None, *, site, loopback_host):
    """(status, headers, body bytes) for one request. Pure: no socket, no clock.

    A foreign Host is 403. A write (any method but GET and HEAD) whose Origin is not this host is 403.
    GET and HEAD serve the page, the API, the health check and diagrams; other same-origin methods are 405."""
    if not loopback_host(host):
        return _reply(403, TEXT_TYPE, b"Forbidden: this server answers only on localhost.")
    if method not in READ_METHODS:
        origin = _header(headers, "Origin")
        if origin is not None and origin != f"http://{host}":
            return _reply(403, TEXT_TYPE, b"Forbidden: cross-site write.")
        return _reply(405, TEXT_TYPE, b"Method not allowed.", {"Allow": ", ".join(READ_METHODS)})
    url = urlparse(target)
    status, ctype, payload = _get(url, site)
    return _reply(status, ctype, payload, _page_csp(url, status, site), head=method == "HEAD")


def _page_csp(url, status, site):
    """The policy a 200 page needs beyond SECURITY: a diagram is sandboxed, the search page names its own script."""
    if status != 200:
        return None
    if url.path.startswith("/diagrams/"):
        return {"Content-Security-Policy": DIAGRAM_CSP}
    if url.path == "/":
        return {"Content-Security-Policy": site.index_csp}
    return None


def make_handler(site):
    """A BaseHTTPRequestHandler subclass that sends every request through route()."""

    class Handler(RequestDeadline, BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            sys.stderr.write("[serve] " + fmt % args + "\n")

        def _dispatch(self):
            try:
                length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
            except ValueError:
                length = 0
            body = self.rfile.read(length) if length > 0 else None
            if not self.body_received():
                return
            status, reply_headers, payload = route(
                self.command, self.path, self.headers.get("Host"), dict(self.headers.items()), body,
                site=site, loopback_host=loopback_host)
            self.send_response(status)
            for key, value in reply_headers.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(payload)

    for method in ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
        setattr(Handler, f"do_{method}", Handler._dispatch)
    return Handler


class _Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second socket bind a port that is already taken (silent hijack).
    allow_reuse_address = os.name != "nt"


def bind(host, port, site):
    """A server on (host, port); port 0 lets the OS pick one. Bound but not yet serving."""
    return _Server((host, port), make_handler(site))
