"""Home Chat model adapter: one chat-completions call to the local model server (Ollama).

Reuses agl.platform.ollama.chat_json and the existing base-URL config; no new config, no tools.
"""
from http.client import HTTPException
import json
import logging
import os
import re
import urllib.request
from urllib.parse import urlsplit

from agl.core import context_guard, home_chat as core
from agl.core import switched_model
from agl.platform import config, embeddings, hardware, http, ollama

log = logging.getLogger(__name__)

TIMEOUT_S = 180  # a cold, partly offloaded model can take minutes to load
NO_ANSWER = "the model did not answer; check that it is running"
EMPTY_REPLY = "The model returned nothing; try again."

# The default opener honours HTTP_PROXY, which could carry saved facts off this PC. This one never uses a proxy.
_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


is_loopback_base = http.is_loopback_base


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


# Tells the pass-through a request is Home Chat's own, so its exact text can be shown on the page.
AGENT_HEADER = {"User-Agent": "homeport-home-chat"}


def _no_answer(exc, model):
    """What to tell the person. Ollama answers 404 for a model it does not have."""
    if getattr(exc, "code", None) != 404:
        return NO_ANSWER
    return (f"Ollama has no model named {model}: type an installed one in the Preferred model box, "
            "or set LOCAL_LLM_MODEL")


def _model_name(model, environ):
    env = os.environ if environ is None else environ
    return (model or env.get("LOCAL_LLM_MODEL") or "").strip()


_embedders = {}


def chat_embedder():
    """The memory index's Ollama embedder, on this PC only, or None. Looked for again until one is installed."""
    base = config.ollama_api_base().rstrip("/")
    if not is_loopback_base(base):
        return None
    found = _embedders.get(base)
    if found is None:
        found = embeddings.EmbeddingProvider(base, opener=_NO_PROXY.open)
        if not found.ollama_model:
            return None
        _embedders[base] = found
    return found


def loaded_window(model, environ=None):
    """The window, in tokens, of the model a persona's chat will use, or None when it is not loaded."""
    name = _model_name(model, environ)
    return _loaded_context(name) if name else None


def chat_window(model, environ=None):
    """The window, in tokens, a persona's chat is trimmed to and sent with, or None when Ollama can't say.

    Loaded: exactly the loaded window, so nothing reloads. Not loaded: what Ollama would pick (the model's own
    num_ctx, OLLAMA_CONTEXT_LENGTH, or its default for this card). Never bigger than that: a coding app loading
    the same model at another size would reload it."""
    name = _model_name(model, environ)
    if not name:
        return None
    loaded = loaded_window(name, environ)
    if loaded:
        return loaded
    env = os.environ if environ is None else environ
    shown = ollama.show(name, config.ollama_api_base().rstrip("/"))
    if shown is None:
        return None
    vram = hardware.get_hardware_profile()["vram_gb"]
    return context_guard.real_window([], name, env.get("OLLAMA_CONTEXT_LENGTH"), vram, shown)[0]


def _local_target(request, base_url, environ):
    """(request with its model, base URL), or ModelError when there is no model or the server is not on this PC."""
    model = _model_name(request.get("model"), environ)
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


def _native_body(request, environ, stream):
    """The /api/chat body. It carries the window, which /v1 has no way to take."""
    body = {"model": request["model"], "messages": request["messages"], "stream": stream,
            "options": {"num_predict": request.get("max_tokens")}}
    window = chat_window(request["model"], environ)
    if window:
        body["options"]["num_ctx"] = window
    return body


def ollama_model_call(request, base_url=None, environ=None):
    """Send the no-tools request dict and return the reply text ("" when the reply has no text).

    A persona with no model of its own uses LOCAL_LLM_MODEL, like the rest of the tool. With neither,
    Ollama would answer "model is required", so say what to do instead."""
    request, base = _local_target(request, base_url, environ)
    body = _native_body(request, environ, stream=False)
    try:
        data = ollama.chat_json(f"{base}/api/chat", body, timeout=TIMEOUT_S, opener=_NO_PROXY.open,
                                headers=AGENT_HEADER)
    except (OSError, ValueError, HTTPException) as exc:
        raise core.ModelError(_no_answer(exc, request["model"])) from None
    content, thinking = core.extract_reply({"choices": [data]})  # /api/chat: the reply is one "message"
    if not content.strip():
        raise core.ModelError(EMPTY_REPLY)
    used = _prompt_tokens(data)
    if not (thinking or used):
        return content
    return core.ModelReply(content, thinking, used, _loaded_context(request["model"]) if used else None)


def _check_fits(request):
    """Refuse a message the loaded window can't hold: Ollama would cut it without saying so.

    An unloaded model has no known window, so the message goes through. build_chat_request already fits the whole
    request when it knows the window; this is the last check before the message leaves."""
    size = sum(len(row["content"]) for row in request["messages"][-1:])
    if size <= core.FREE_MESSAGE:
        return
    window = _loaded_context(request["model"])
    if window and size > core.message_limit(window):
        raise ValueError(f"message is too long for this model's window: it has {size} characters and "
                         f"about {core.message_limit(window)} fit")


def ollama_stream_call(request, base_url=None, environ=None):
    """Ollama's native streamed chat: an iterator of message dicts, the last with "done" and the timings.

    The connection opens before this returns. Closing the iterator hangs up, which stops the model."""
    request, base = _local_target(request, base_url, environ)
    _check_fits(request)
    body = _native_body(request, environ, stream=True)
    try:
        resp = http.open_url(f"{base}/api/chat", timeout=TIMEOUT_S, method="POST", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json", **AGENT_HEADER}, opener=_NO_PROXY.open)
    except (OSError, ValueError, HTTPException) as exc:
        raise core.ModelError(_no_answer(exc, request["model"])) from None
    return _pieces(resp, request["model"])


def _pieces(resp, model):
    said = False
    with resp:
        try:
            for line in resp:
                piece = json.loads(line)
                if piece.get("error"):
                    raise core.ModelError(NO_ANSWER)
                said = said or bool(str((piece.get("message") or {}).get("content") or "").strip())
                if piece.get("done"):
                    if not said:
                        raise core.ModelError(EMPTY_REPLY)
                    piece["context"] = _loaded_context(model)
                yield piece
        except (OSError, ValueError, HTTPException, AttributeError):
            raise core.ModelError(NO_ANSWER) from None


def _prompt_tokens(data):
    used = data.get("prompt_eval_count") if isinstance(data, dict) else None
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


def _can_chat(row):
    """False for embedding models: recall loads them, and they cannot answer."""
    if not isinstance(row, dict) or not row.get("name"):
        return False
    family = str((row.get("details") or {}).get("family", ""))
    return "embed" not in row["name"] and not family.endswith("bert")


def loaded_model():
    """The model Ollama has loaded now (/api/ps), or None. Never fails the chat."""
    base = config.ollama_api_base().rstrip("/")
    if not is_loopback_base(base):
        return None
    try:
        rows = http.get_json(f"{base}/api/ps", timeout=3, opener=_NO_PROXY.open)["models"]
    except (OSError, ValueError, HTTPException, LookupError, TypeError, AttributeError):
        return None
    return next((row["name"] for row in rows if _can_chat(row)), None)


def answering(persona_model):
    """The model that answers this persona's chat (D2): switched on the page, then the persona's, then loaded, then env."""
    switched = switched_model.current()
    loaded = None if switched or persona_model else loaded_model()  # ask Ollama only when it decides
    return core.answering_model(switched, persona_model, loaded, _model_name(None, None))[0]
