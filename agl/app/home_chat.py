"""Home Chat use case: one persona chats through an injected model-call port. No I/O of its own.

The model port is a callable taking the request dict from agl.core.home_chat.build_chat_request
(which never carries tools) and returning text, or an iterable of text chunks for streaming.
"""
from agl.core import chat_stream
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


def stream_frames(store, model_stream, persona_id, message, clock):
    """Stream one reply as frames (agl.core.chat_stream).

    `model_stream(request)` yields Ollama's native chat messages. It is called here, before the first
    frame, so a bad message or a model that does not answer still raises to the caller.
    """
    started = clock()
    message, pieces, generation = _run(store, model_stream, persona_id, message)

    def save(text):
        store.append_exchange(persona_id, message, text, generation)

    offer = core.suggest_fact(message, store.facts(persona_id))
    return _frames(pieces, save, lambda: core.clean_history(store.history(persona_id)), offer, started, clock)


def _frames(pieces, save, rows, offer, started, clock):
    """The frames for `pieces`. Closing this generator (Stop) closes `pieces` and keeps the partial reply."""
    text, thinking, tokens, first, first_word, saved = [], [], 0, None, None, False
    try:
        for piece in pieces:
            said = piece.get("message") or {}
            word, thought = said.get("content") or "", said.get("thinking") or ""
            if word or thought:
                now = clock()
                first = now if first is None else first
                tokens += 1
                thinking.append(thought)
                if word:
                    first_word = now if first_word is None else first_word
                    text.append(word)
                    yield chat_stream.frame("delta", text=word)
                yield chat_stream.live_stats(tokens, now - first)
            if piece.get("done"):
                saved = True
                save("".join(text))
                yield _done(piece, "".join(thinking).strip(), rows, offer, clock() - started,
                            None if first_word is None else first_word - started)
                return
        yield chat_stream.frame("error", error="the model stopped before it finished")
    except core.ModelError as exc:
        yield chat_stream.frame("error", error=str(exc))
    except OSError:
        yield chat_stream.frame("error", error="chat storage failed")
    finally:
        pieces.close()
        if not saved and tokens:  # stopped or cut off: keep the question and what was written
            save("".join(text))


def _done(final, thinking, rows, offer, total_s, first_word_s):
    try:
        notice = core.forget_notice(len(rows()), final.get("prompt_eval_count"), final.get("context"))
    except core.NoSuchPersona:
        notice = ""  # deleted while the model was answering
    return chat_stream.frame("done", **chat_stream.timings(final), total_s=round(total_s, 1),
                             first_word_s=None if first_word_s is None else round(first_word_s, 1),
                             thinking=thinking, notice=notice, remember=offer)
