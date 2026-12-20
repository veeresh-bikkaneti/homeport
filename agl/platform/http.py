"""The one HTTP helper: a single JSON entry point with a required timeout, the one place that
opens a request (open_url), and the same-host
redirect opener. The Layer contract in docs/ARCHITECTURE.md puts HTTP here; the timeout is a
keyword-only argument with no default so every caller keeps its own current default at the call site."""
import http.client
import ipaddress
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from agl.core import flags

# The most get_json and get_text will read. The biggest known reply, a Hugging Face search, is already capped
# at 3,000,000 bytes by agl/platform/hub.py.
MAX_BYTES = 16 * 1024 * 1024


class _SameHostOnly(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only when it stays on the host we asked and does not drop from https to http.
    Anything else is an error, not a new host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if new.netloc != old.netloc or (old.scheme == "https" and new.scheme == "http"):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def same_host_opener():
    """An opener that follows a redirect only while it stays on the host we asked."""
    return urllib.request.build_opener(_SameHostOnly)


_ORIG_URLOPEN = urllib.request.urlopen


def _urlopen(request, timeout):
    """Open through the same-host redirect opener by default, so callers passing no opener refuse cross-host
    redirects and https-to-http downgrades. If a test patched urllib.request.urlopen directly, honor that patch."""
    if urllib.request.urlopen is not _ORIG_URLOPEN:
        return urllib.request.urlopen(request, timeout=timeout)
    return same_host_opener().open(request, timeout=timeout)


# Error groups a caller may classify without importing the banned modules itself.
ANSWERED_ERRORS = (urllib.error.HTTPError, http.client.HTTPException)  # the server answered: 404, a cut-off reply
NETWORK_ERRORS = (urllib.error.URLError, OSError, TimeoutError)       # nothing answered: refused, down, timeout


class OfflineBlocked(urllib.error.URLError):
    """Offline is on and the host is not this PC. A URLError, so callers read it as "could not reach"."""


def _refuse_if_offline(url):
    """Raise before any socket opens when offline is on and the URL's host is not loopback."""
    if not flags.offline(os.environ):
        return
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise OfflineBlocked(f"offline: {host} was not contacted")


def open_with(opener, url, *, timeout):
    """open_url for a caller whose opener takes the bare url."""
    _refuse_if_offline(url)
    return opener.open(url, timeout=timeout)


def open_url(url, *, timeout, method=None, headers=None, data=None, opener=None):
    """The one place a request is opened. A plain GET (no data, method, headers or opener) keeps urlopen's
    exact old call shape, a bare url, so a test or caller that watches urlopen sees what it saw before; the
    Request is built only when data, method, headers or an opener need it. `opener` is None (urllib.request.urlopen),
    a urlopen-style callable, or an opener with .open. HTTP errors raise through; the caller decides what they mean.
    Only http and https URLs are opened; anything else is a ValueError."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("only http and https URLs are opened")
    _refuse_if_offline(url)
    if opener is None and data is None and method is None and not headers:
        return _urlopen(url, timeout=timeout)
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    if opener is None:
        return _urlopen(request, timeout=timeout)
    if callable(opener):
        return opener(request, timeout=timeout)
    return opener.open(request, timeout=timeout)


def _read_capped(resp):
    """The whole body, or ValueError past MAX_BYTES. A reader that takes no size (a wrapped reply that caps
    itself) is read whole and then checked."""
    try:
        body = resp.read(MAX_BYTES + 1)
    except TypeError:
        body = resp.read()
    if len(body) > MAX_BYTES:
        raise ValueError("reply bigger than MAX_BYTES: not trusted")
    left = getattr(resp, "length", None)
    if isinstance(left, int) and left > 0:  # read(size) returns a short body quietly; say it was cut
        raise http.client.IncompleteRead(body, left)
    return body


def get_json(url, *, timeout, headers=None, data=None, opener=None):
    """The parsed JSON of the reply. `timeout` has no default on purpose: the caller passes its own.
    `data` is a POST body (a GET when it is None); `opener` as in open_url."""
    with open_url(url, timeout=timeout, headers=headers, data=data, opener=opener) as resp:
        return json.loads(_read_capped(resp).decode("utf-8"))


def get_text(url, timeout):
    """Body text of a 200 reply, or None for anything else (refused, timeout, non-200)."""
    try:
        with open_url(url, timeout=timeout) as resp:
            if resp.status == 200:
                return _read_capped(resp).decode("utf-8")
    except Exception:
        pass
    return None

