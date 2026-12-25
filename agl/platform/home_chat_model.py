"""Home Chat model adapter: one chat-completions call to the local model server (Ollama).

Reuses agl.platform.ollama.chat_json and the existing base-URL config; no new config, no tools.
"""
from http.client import HTTPException
import ipaddress
import json
import logging
import os
import re
import urllib.request
from urllib.parse import urlsplit

from agl.core import home_chat as core
from agl.platform import config, http, ollama

log = logging.getLogger(__name__)

TIMEOUT_S = 180  # a cold, partly offloaded model can take minutes to load
NO_ANSWER = "the model did not answer; check that it is running"
_AUTHORITY_RE = re.compile(r"^(?:\[([^\]]+)\]|([^:@/\[\]]+))(?::(\d+))?$")

# The default opener honours HTTP_PROXY, which could carry saved facts off this PC. This one never uses a proxy.
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def is_loopback_base(base):
    """True when the base URL names this PC only: localhost, 127.0.0.0/8 or ::1. Anything else, or no host, is False."""
    try:
        parsed = urlsplit(base)
        host = (parsed.hostname or "").lower()
    except ValueError:
        return False
    m = _AUTHORITY_RE.match(parsed.netloc or "")
    if not m or (m.group(1) or m.group(2) or "").lower() != host:
        return False
    if host == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_loopback


def through_relay(base, state, pid):
    """The pass-through this process (`pid`) recorded in its state file, so the request is logged; else `base`.

    A `base` that is not on this PC is returned unchanged, so ollama_model_call still refuses it."""
    port = state.get("pass_port") if state and state.get("pid") == pid else None
    return f"http://127.0.0.1:{port}" if port and is_loopback_base(base) else base


def relay_calls(resolved, read_state, pid):
    """(model call, streamed call). Each goes through this run's pass-through when there is one."""
    def base():
        return through_relay(resolved, read_state(), pid)

    return (lambda req: ollama_model_call(req, base())), (lambda req: ollama_stream_call(req, base()))


def _local_target(request, base_url, environ):
    """(request with its model, base URL), or ModelError when there is no model or the server is not on this PC."""
    env = os.environ if environ is None else environ
    model = (request.get("model") or env.get("LOCAL_LLM_MODEL") or "").strip()
    if not model:
        raise core.ModelError("this persona has no model yet: type one in the Preferred model box, or set LOCAL_LLM_MODEL")
    request = {**request, "model": model}
    base = (base_url or config.ollama_api_base()).rstrip("/")
    if not is_loopback_base(base):
        # Saved facts travel in this request, so they never leave this PC. The reason is logged without any
        # fact; the client gets a generic message with no address in it.
        # A malformed base such as http://[::1 makes urlsplit raise, so the host is read once, safely.
        try:
            host = urlsplit(base).hostname
        except ValueError:
            host = None
        log.warning("Home Chat refused a model server that is not on this PC (host %r); "
                    "set OLLAMA_API_BASE to localhost or 127.0.0.1", host)
        raise core.ModelError("Home Chat only talks to a model on this PC; the model address is not local")
    return request, base


def ollama_model_call(request, base_url=None, environ=None):
    """Send the no-tools request dict and return the reply text ("" when the reply has no text).

    A persona with no model of its own uses LOCAL_LLM_MODEL, like the rest of the tool. With neither,
    Ollama would answer "model is required", so say what to do instead."""
    request, base = _local_target(request, base_url, environ)
    try:
        data = ollama.chat_json(f"{base}/v1/chat/completions", request, timeout=TIMEOUT_S, opener=_NO_PROXY.open)
    except (OSError, ValueError, HTTPException):
        raise core.ModelError(NO_ANSWER) from None
    content, thinking = core.extract_reply(data)
    used = _prompt_tokens(data)
    if not (thinking or used):
        return content
    return core.ModelReply(content, thinking, used, _loaded_context(request["model"]) if used else None)


def ollama_stream_call(request, base_url=None, environ=None):
    """Ollama's native streamed chat: an iterator of message dicts, the last with "done" and the timings.

    The connection opens before this returns. Closing the iterator hangs up, which stops the model."""
    request, base = _local_target(request, base_url, environ)
    body = {"model": request["model"], "messages": request["messages"], "stream": True,
            "options": {"num_predict": request.get("max_tokens")}}
    try:
        resp = http.open_url(f"{base}/api/chat", timeout=TIMEOUT_S, method="POST", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"}, opener=_NO_PROXY.open)
    except (OSError, ValueError, HTTPException):
        raise core.ModelError(NO_ANSWER) from None
    return _pieces(resp, request["model"])


def _pieces(resp, model):
    with resp:
        try:
            for line in resp:
                piece = json.loads(line)
                if piece.get("error"):
                    raise core.ModelError(NO_ANSWER)
                if piece.get("done"):
                    piece["context"] = _loaded_context(model)
                yield piece
        except (OSError, ValueError, HTTPException, AttributeError):
            raise core.ModelError(NO_ANSWER) from None


def _prompt_tokens(data):
    usage = data.get("usage") if isinstance(data, dict) else None
    used = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    return used if isinstance(used, int) else None


def _loaded_context(model):
    """The context size Ollama loaded `model` with (/api/ps), or None. Never fails the chat.

    Asks Ollama itself, not the pass-through, which would put a row on the Timeline for every message."""
    base = config.ollama_api_base().rstrip("/")
    if not is_loopback_base(base):
        return None
    wanted = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
    try:
        rows = http.get_json(f"{base}/api/ps", timeout=3, opener=_NO_PROXY.open)["models"]
        length = next(row.get("context_length") for row in rows if row.get("name") == wanted)
    except (OSError, ValueError, HTTPException, LookupError, TypeError, AttributeError, StopIteration):
        return None
    return length if isinstance(length, int) else None
