"""Home Chat use case: one persona chats through an injected model-call port. No I/O of its own.

The model port is a callable taking the request dict from agl.core.home_chat.build_chat_request
(which never carries tools) and returning text, or an iterable of text chunks for streaming.
Every call names one chat (chat_id); with none, the newest open chat is used.
"""
from agl.app.memory import VECTOR_SIM_FLOOR
from agl.core import chat_stream
from agl.core import home_chat as core


def answering_of(persona):
    """{model, source} for who answers this persona. A store that does not say gets the persona's own model."""
    found = persona.get("answering")
    if isinstance(found, dict):
        return found
    model = persona.get("model", "")
    return {"model": model, "source": core.answer_source(model, None, model)}


def _run(store, model_call, persona_id, message, window_of=None, chat_id=None):
    """(clean message, model result, generation, whether older rows were left out, chat id, turn info).

    Only this chat's rows are read; nothing else reaches the model. The turn info is what the page shows:
    the chat id, who answered (D2) and what the request carried."""
    message = core.validate_message(message)
    persona = store.get(persona_id)
    generation = store.generation(persona_id)
    persona = store.answering(persona)
    cid = store.active_chat(persona_id, chat_id, make=True)
    facts = store.facts(persona_id)
    history = store.recall_rows(persona_id, message, VECTOR_SIM_FLOOR, cid)
    request = core.build_chat_request(persona, history, message, facts=facts,
                                      window=window_of(persona.get("model")) if window_of else None)
    info = {"chat_id": cid, "answering": answering_of(persona), "carried": core.carried(request, facts)}
    return message, model_call(request), generation, core.left_out(history, request), cid, info


def remember(store, persona_id, fact):
    """Save one fact the persona should know about the user. Returns the persona's facts."""
    return store.add_fact(persona_id, fact)


def forget(store, persona_id, index, expected=None):
    """Remove one fact by its index (and, when given, only if it still reads `expected`). Returns the facts left."""
    return store.forget_fact(persona_id, index, expected)


def _extract_thinking(result):
    value = getattr(result, "thinking", "")
    return value if isinstance(value, str) else ""


def chat(store, model_call, persona_id, message, window_of=None, chat_id=None):
    """Send one message, record both sides in that chat's history (never thinking), return the reply text."""
    message, result, generation, _, cid, _info = _run(store, model_call, persona_id, message, window_of, chat_id)
    thinking = _extract_thinking(result)
    reply = str(result) if isinstance(result, str) else "".join(result)
    store.append_exchange(persona_id, message, reply, generation, cid)
    return core.ModelReply(reply, thinking) if thinking else reply


def stream_chat(store, model_call, persona_id, message, window_of=None, chat_id=None, info=None):
    """Yield reply chunks as they come; history is recorded once the stream finishes (never thinking).

    `info` (a dict, optional) is filled with the turn info (chat id, answering, carried) before the first chunk."""
    message, result, generation, trimmed, cid, turn = _run(store, model_call, persona_id, message, window_of, chat_id)
    if info is not None:
        info.update(turn)
    thinking = _extract_thinking(result)
    used, context = getattr(result, "prompt_tokens", None), getattr(result, "context", None)
    parts = []
    for chunk in (result if not isinstance(result, str) else [result]):
        text = str(chunk)
        parts.append(text)
        first = len(parts) == 1 and (thinking or used or trimmed)
        yield core.ModelReply(text, thinking, used, context, trimmed) if first else text
    store.append_exchange(persona_id, message, "".join(parts), generation, cid)


def stream_frames(store, model_stream, persona_id, message, clock, window_of=None, chat_id=None):
    """Stream one reply as frames (agl.core.chat_stream).

    `model_stream(request)` yields Ollama's native chat messages. It is called here, before the first
    frame, so a bad message or a model that does not answer still raises to the caller.
    """
    started = clock()
    message, pieces, generation, trimmed, cid, turn = _run(store, model_stream, persona_id, message, window_of, chat_id)

    def save(text):
        store.append_exchange(persona_id, message, text, generation, cid)

    def notice(final):
        try:
            rows = len(core.clean_history(store.history(persona_id, cid)))
        except core.NoSuchPersona:
            return ""  # deleted while the model was answering
        return core.forget_notice(rows, final.get("prompt_eval_count"), final.get("context"), trimmed)

    offer = core.suggest_fact(message, store.facts(persona_id))
    return _frames(pieces, save, notice, offer, started, clock, turn)


def _frames(pieces, save, notice, offer, started, clock, turn=None):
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
                yield _done(piece, "".join(thinking).strip(), notice(piece), offer, clock() - started,
                            None if first_word is None else first_word - started,
                            None if first is None else first - started, turn or {})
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


def _done(final, thinking, notice, offer, total_s, first_word_s, ttft_s, turn):
    return chat_stream.frame("done", **chat_stream.timings(final), total_s=round(total_s, 1),
                             first_word_s=None if first_word_s is None else round(first_word_s, 1),
                             ttft_s=None if ttft_s is None else round(ttft_s, 1),
                             thinking=thinking, notice=notice, remember=offer, **turn)
