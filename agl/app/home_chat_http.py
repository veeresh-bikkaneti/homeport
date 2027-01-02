"""Home Chat HTTP routes as a pure app-layer handler: (method, path, body) -> (status, payload).

A use case over the persona store and the model port (both duck-typed, wired by the shell), so
it lives in agl/app. Reuses the Homeport server patterns (JSON in, JSON out, a header gate)
without adding a framework. The caller (homeport.py) wires this behind the Homeport server, which
answers only on this PC and checks the per-run token before a request gets here.
"""
import json
import time

from agl.app import home_chat as chat_app
from agl.core import home_chat as core


def _body(body):
    try:
        data = json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def handle(method, path, body, *, store, model_call, enabled=True, log=None, model_stream=None,
           window_of=None):
    """One Home Chat request. 404 when the feature is off. `log` (optional) hears one line per hidden failure.
    `window_of(model)` (optional) gives the loaded window in tokens, or None."""
    if not enabled:
        return 404, {"error": "not found"}
    clean = path.split("?", 1)[0]
    try:
        if method == "POST" and clean == "/api/chat/stream" and model_stream:
            data = _body(body)
            return 200, chat_app.stream_frames(store, model_stream, data.get("persona_id", ""),
                                               data.get("message", ""), time.monotonic, window_of,
                                               data.get("chat_id"))
        data = _body(body)
        return _new_chat(method, clean, data, store) or _route(method, clean, data, store, model_call, window_of)
    except core.NoSuchPersona:
        return 404, {"error": "no such persona"}
    except core.NoSuchChat:
        return 404, {"error": "no such chat"}
    except core.ModelError as exc:
        return 502, {"error": str(exc)}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - the last stop: a dropped connection and a traceback help nobody
        # Disk trouble (full disk, a Windows file lock) or a bug. The exception text can carry a file path,
        # so only its type and the route are logged.
        if log:
            log(f"Home Chat {method} {clean} failed: {type(exc).__name__}")
        return 500, {"error": "chat storage failed"}


def bound_handler(store, model_call, log=None, model_stream=None, window_of=None):
    """(method, path, headers, body) -> (status, payload) for the Homeport router. Headers are ignored here."""
    def handle_request(method, path, headers, body):
        return handle(method, path, body, store=store, model_call=model_call, log=log, model_stream=model_stream,
                      window_of=window_of)

    return handle_request


def _chat_response(store, model_call, data, window_of):
    info = {}
    chunks = list(chat_app.stream_chat(store, model_call, data.get("persona_id", ""), data.get("message", ""),
                                       window_of, data.get("chat_id"), info=info))
    chat_id = info.get("chat_id")
    thinking = next((getattr(c, "thinking", "") for c in chunks if getattr(c, "thinking", "")), "")
    payload = {"reply": "".join(str(c) for c in chunks), **info}  # one reply; no chunk list goes back
    if thinking:
        payload["thinking"] = thinking
    used = next((c for c in chunks if getattr(c, "prompt_tokens", None)), None)
    try:
        rows = len(core.clean_history(store.history(data.get("persona_id", ""), chat_id)))
    except core.NoSuchPersona:
        return 200, payload  # deleted while the model was answering; the reply still counts
    return 200, _noticed(payload, rows, getattr(used, "prompt_tokens", None), getattr(used, "context", None),
                         any(getattr(c, "trimmed", False) for c in chunks))


def _noticed(payload, *measures):
    notice = core.forget_notice(*measures)
    return {**payload, "notice": notice} if notice else payload


def _new_chat(method, path, data, store):
    """POST /api/chat/personas/{pid}/chats with {"action": "new"}. None for any other request."""
    parts = path.strip("/").split("/")
    if method == "POST" and parts[:3] == ["api", "chat", "personas"] and parts[4:] == ["chats"] \
            and data.get("action") == "new":
        return 201, {"chat": store.new_chat(parts[3])}
    return None


def _chat_id(text):
    """A chat id from the path. Ids are whole numbers; anything else is a chat that is not there."""
    try:
        return int(text)
    except ValueError:
        raise core.NoSuchChat(text) from None


def _detail(store, pid):
    """One persona's page: its newest open chat, its chat list, its notes, who answers, and what goes out."""
    chat_id = store.active_chat(pid)  # the newest open chat is the one on screen after a reload
    raw = store.history(pid, chat_id)
    history = core.clean_history(raw)
    persona, facts = store.get(pid), store.facts(pid)
    answering = chat_app.answering_of(store.answering(persona))
    return 200, _noticed({"persona": persona, "chat_id": chat_id, "history": history, "facts": facts,
                          "chats": store.list_chats(pid), "answering": answering,
                          "carry": core.carry_lines(persona, raw, facts), "limits": core.limits(facts)},
                         len(history))


def _one_chat(method, pid, cid, data, store):
    """GET one chat with its messages, or POST {"action": "archive" | "restore"} to hide it or bring it back."""
    if method == "GET":
        return 200, {"chat": store.chat(pid, cid), "history": core.clean_history(store.history(pid, cid))}
    if method == "POST":
        action = data.get("action")
        if action not in ("archive", "restore"):
            raise ValueError("say what to do with the chat: archive or restore")
        return 200, {"chat": store.set_archived(pid, cid, action == "archive")}
    return 404, {"error": "not found"}


def _route(method, path, data, store, model_call, window_of):
    if path == "/api/chat/personas" and method == "GET":
        return 200, {"personas": store.list()}
    if path == "/api/chat/personas" and method == "POST":
        persona = store.create(data.get("name", ""), data.get("system_prompt", ""), data.get("model", ""))
        return 201, {"persona": persona}
    if path == "/api/chat" and method == "POST":
        return _chat_response(store, model_call, data, window_of)
    if path == "/api/chat/reset" and method == "POST":
        store.hard_reset(data.get("persona_id", ""), confirm=data.get("confirm") is True)
        return 200, {"reset": data.get("persona_id", "")}
    parts = path.strip("/").split("/")
    if len(parts) == 6 and parts[:3] == ["api", "chat", "personas"] and parts[4] == "chats":
        return _one_chat(method, parts[3], _chat_id(parts[5]), data, store)
    if len(parts) == 4 and parts[:2] == ["api", "chat"] and parts[2] == "personas":
        return _persona(method, parts[3], data, store)
    return 404, {"error": "not found"}


def _persona(method, pid, data, store):
    """One persona: its page (GET), or a POST that deletes, remembers, forgets, or changes it."""
    if method == "GET":
        return _detail(store, pid)
    action = data.get("action")
    if action == "delete":
        store.delete(pid)
        return 200, {"deleted": pid}
    if action == "remember":
        return 200, {"facts": chat_app.remember(store, pid, data.get("fact"))}
    if action == "forget":
        store.get(pid)  # an unknown persona is a 404 whatever else is missing
        if not isinstance(data.get("fact"), str):
            raise ValueError("say which fact to forget (send its text with its place in the list)")
        return 200, {"facts": chat_app.forget(store, pid, data.get("index"), data.get("fact"))}
    if method == "POST":
        return 200, {"persona": store.update(pid, name=data.get("name"),
                                             system_prompt=data.get("system_prompt"), model=data.get("model"))}
    return 404, {"error": "not found"}
