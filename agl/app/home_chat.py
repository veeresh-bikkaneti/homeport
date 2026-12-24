"""Home Chat use case: one persona chats through an injected model-call port. No I/O of its own.

The model port is a callable taking the request dict from agl.core.home_chat.build_chat_request
(which never carries tools) and returning text, or an iterable of text chunks for streaming.
"""
from agl.core import home_chat as core


def _run(store, model_call, persona_id, message):
    """(clean message, model result, generation). Only this persona's own folder is read; nothing else reaches the model."""
    message = core.validate_message(message)
    persona = store.get(persona_id)
    generation = store.generation(persona_id)
    request = core.build_chat_request(persona, store.history(persona_id), message,
                                      facts=store.facts(persona_id))
    return message, model_call(request), generation


def remember(store, persona_id, fact):
    """Save one fact the persona should know about the user. Returns the persona's facts."""
    return store.add_fact(persona_id, fact)


def forget(store, persona_id, index, expected=None):
    """Remove one fact by its index (and, when given, only if it still reads `expected`). Returns the facts left."""
    return store.forget_fact(persona_id, index, expected)


def _extract_thinking(result):
    value = getattr(result, "thinking", "")
    return value if isinstance(value, str) else ""


def chat(store, model_call, persona_id, message):
    """Send one message, record both sides in this persona's history (never thinking), return the reply text."""
    message, result, generation = _run(store, model_call, persona_id, message)
    thinking = _extract_thinking(result)
    reply = str(result) if isinstance(result, str) else "".join(result)
    store.append_exchange(persona_id, message, reply, generation)
    return core.ModelReply(reply, thinking) if thinking else reply


def stream_chat(store, model_call, persona_id, message):
    """Yield reply chunks as they come; history is recorded once the stream finishes (never thinking)."""
    message, result, generation = _run(store, model_call, persona_id, message)
    thinking = _extract_thinking(result)
    used, context = getattr(result, "prompt_tokens", None), getattr(result, "context", None)
    parts = []
    for chunk in (result if not isinstance(result, str) else [result]):
        text = str(chunk)
        parts.append(text)
        first = len(parts) == 1 and (thinking or used)
        yield core.ModelReply(text, thinking, used, context) if first else text
    store.append_exchange(persona_id, message, "".join(parts), generation)
