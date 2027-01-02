"""C2 relay: pure decisions for the local relay that sits between a coding app and Ollama. No I/O.

When a chat request is bigger than the real window, the relay shrinks it until it fits and never refuses it
(a big prompt is allowed; the relay's job is to make it fit). In order:
  1. drop the oldest middle turns, keeping the system messages, the first user message (the goal), the latest
     user message and the last few messages;
  2. if that is still too big, drop older turns from the tail too, down to the latest user message;
  3. if it is still too big, cut the middle out of the longest texts and tool-call arguments: tool results first,
     then assistant text and calls, then the goal and older user messages, and the latest user message last.
     Each cut keeps the start and the end;
  4. images in messages older than the latest user message become a short marker before any of this; the images
     of the latest user message and later ones go only if the request still does not fit after every step.
An assistant turn and the tool results after it go together, so a tool call is never left without its result,
and a call keeps its name and id when its arguments are cut. Arguments that are JSON stay JSON (only the long strings
inside them are cut, and an object stays an object): Ollama refuses the whole request otherwise.
System messages and `tools` are never cut, so a request whose system messages and tools alone are over the
window goes out as small as it can get, not refused. The relay also reports the real window in
/api/show, so the app budgets for the window that is loaded, not the model's trained maximum (inferred root
cause, C2 doc).
"""

import json
import re

# Code and JSON run fewer characters per token than prose, so 4 undercounted them. 3 is a safer guess. It is
# inferred, not measured: no tokenizer is available here. agl.core.checkpoint keeps its own 4 on purpose: that
# count sizes a markdown file against a target, and sharing this one would move its cap and the step budgets.
CHARS_PER_TOKEN = 3
RESERVE = 1024       # room left for the answer
KEEP_LAST = 6        # the latest messages are kept as long as the request fits
CHAT_PATHS = ("/api/chat", "/v1/chat/completions")
NOTE = "(To fit the {window}-token window, the relay {what}. Read .agl/checkpoint.md for the plan and what is done.)"
CUT_MARK = "\n[... {n} characters cut by the relay to fit the window ...]\n"
CUT_SLACK = 80       # characters kept back for the cut marker
FLOORS = (1500, 120)  # characters a cut text keeps: a gentle pass first, then a hard one
IMAGE_MARK = "[image removed to fit the window]"
LAST_GROUP = 3       # cut order: 0 tool results, 1 assistant, 2 other user messages, 3 the latest user message


class Cut(int):
    """The messages dropped, as a number. `.shortened` is how many long messages lost their middle."""

    def __new__(cls, dropped=0, shortened=0, last=False):
        item = super().__new__(cls, dropped)
        item.shortened = shortened
        item.last = last  # True when the latest user message itself had to be cut
        return item


def tokens(value):
    """A rough token count of a message list or a request body."""
    return len(json.dumps(value, ensure_ascii=False)) // CHARS_PER_TOKEN


def _has_image(messages):
    return any(isinstance(m, dict) and (m.get("images") or (isinstance(m.get("content"), list) and any(
        not (isinstance(p, dict) and p.get("type") == "text") for p in m["content"]))) for m in messages)


def _bytes(value):
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8", "surrogatepass"))


class Measured:
    """Lets a request through untrimmed only when Ollama's own prompt counts prove it fits (#393).

    A token covers at least one byte, so a request that extends a counted one costs at most that count plus one
    per new byte, whatever the new text is. Only counts of requests proven to fit are kept: Ollama cuts an
    over-long prompt without saying so, and its count would then be too low. In memory, one chat per model."""

    def __init__(self):
        self._last = {}  # model -> (messages, tools, prompt tokens)
        self._room = {}  # model -> tokens the latest window leaves for a prompt

    def _bound(self, body):
        """The most tokens this chat request can be, or None when that can't be proven."""
        model, messages = body.get("model"), body.get("messages")
        if not (isinstance(model, str) and isinstance(messages, list)) or _has_image(messages):
            return None
        seen, tools, count = self._last.get(model, (None, None, 0))
        if seen is not None and tools == body.get("tools") and messages[:len(seen)] == seen:
            return count + _bytes(messages[len(seen):])
        return _bytes(body)

    def trim(self, body, window):
        if isinstance(body, dict):
            if isinstance(body.get("model"), str):
                self._room[body["model"]] = window - RESERVE
            bound = self._bound(body)
            if bound is not None and bound <= window - RESERVE:
                return body, Cut()
        return trim(body, window)

    def learn(self, data, final):
        """`data` is the request as it was sent, `final` the last JSON object of the reply."""
        try:
            body = json.loads(data.decode("utf-8"))
        except ValueError:
            return
        if not isinstance(body, dict) or not isinstance(final, dict):
            return
        usage = final.get("usage")
        count = usage.get("prompt_tokens") if isinstance(usage, dict) else final.get("prompt_eval_count")
        bound = self._bound(body)
        # Under a token per 8 bytes means Ollama counted only part of the prompt (the uncached tokens, say).
        if (isinstance(count, int) and count >= _bytes(body) // 8 and bound is not None
                and bound <= self._room.get(body["model"], 0)):
            self._last[body["model"]] = (body["messages"], body.get("tools"), count)


def describe(dropped, shortened, last=False):
    """What the relay did, in words: used by the note in the request and by the relay log line."""
    parts = []
    if dropped:
        parts.append(f"dropped {dropped} earlier message{'' if dropped == 1 else 's'}")
    if shortened:
        tail = " (the latest user message too, as a last resort)" if last else ""
        parts.append(f"shortened {shortened} long message{'' if shortened == 1 else 's'}{tail}")
    return " and ".join(parts)


def _units(middle):
    """Group the middle messages so a tool result always stays with the turn before it."""
    units = []
    for msg in middle:
        if units and isinstance(msg, dict) and msg.get("role") == "tool":
            units[-1].append(msg)
        else:
            units.append([msg])
    return units


def _split(messages):
    """(head, middle, tail): head is every leading system message plus the first user message."""
    head_end = 0
    while head_end < len(messages) and isinstance(messages[head_end], dict) \
            and messages[head_end].get("role") == "system":
        head_end += 1
    if head_end < len(messages):
        head_end += 1  # the goal: the first message that is not a system message
    while head_end < len(messages) and isinstance(messages[head_end], dict) \
            and messages[head_end].get("role") == "tool":
        head_end += 1  # tool results right after the goal stay with it
    tail_start = max(head_end, len(messages) - KEEP_LAST)
    while tail_start > head_end and isinstance(messages[tail_start], dict) \
            and messages[tail_start].get("role") == "tool":
        tail_start -= 1  # never start the tail on a tool result
    return messages[:head_end], messages[head_end:tail_start], messages[tail_start:]


def _is_user(msg):
    return isinstance(msg, dict) and msg.get("role") == "user"


def _droppable(units, middle_count):
    """Unit numbers that may be dropped, oldest first. The latest user message and what follows it in the tail stay."""
    latest = next((n for n in range(len(units) - 1, -1, -1) if any(_is_user(m) for m in units[n])), None)
    if latest is not None and latest >= middle_count:
        keep_from = latest  # the latest user message is in the tail: it and every turn after it stay
    else:
        keep_from = len(units) - 1  # it is in the middle (or there is none): the last turn stays
    return [n for n in range(len(units)) if n != latest and (n < middle_count or n < keep_from)]


def _assemble(head, units, dropped, note):
    kept = [m for n, unit in enumerate(units) if n not in dropped for m in unit]
    return head + ([note] if note else []) + kept


def _note(dropped, shortened, window, last=False):
    return {"role": "system", "content": NOTE.format(window=window, what="has " + describe(dropped, shortened, last))}


def _fit_note(dropped, window):
    """The note as the fit checks size it: the longest it can get, so the final note is never bigger."""
    return _note(dropped, 10 ** 6, window, True)


def _drop_least(body, parts, window, limit):
    """How many of the droppable units, oldest first, must go for the request to fit (all of them if none is enough)."""
    head, units, order = parts
    count = {n: len(unit) for n, unit in enumerate(units)}

    def fits(k):
        gone = set(order[:k])
        note = _fit_note(sum(count[n] for n in gone), window) if gone else None
        return tokens({**body, "messages": _assemble(head, units, gone, note)}) <= limit

    low, high = 0, len(order)
    while low < high:  # fewer dropped units never makes the request bigger: bisect
        mid = (low + high) // 2
        low, high = (low, mid) if fits(mid) else (mid + 1, high)
    return low


def _calls(msg):
    """[(index, function dict)] of the tool calls an assistant message holds."""
    calls = msg.get("tool_calls") if isinstance(msg, dict) else None
    if not isinstance(calls, list):
        return []
    return [(j, c["function"]) for j, c in enumerate(calls) if isinstance(c, dict) and isinstance(c.get("function"), dict)]


def _arguments(fn):
    """The arguments of a call as text: a string as it is, an Ollama object or list serialised. None otherwise."""
    args = fn.get("arguments")
    if isinstance(args, (dict, list)):
        return json.dumps(args, ensure_ascii=False)
    return args if isinstance(args, str) else None


def _texts(msg):
    """[(part, text)] for what a message holds that can be cut. `part` is None for a plain string, an index for a
    text in a content list, or ("call", n) for the arguments of tool call n."""
    content = msg.get("content") if isinstance(msg, dict) else None
    found = []
    if isinstance(content, str):
        found.append((None, content))
    elif isinstance(content, list):
        found += [(i, p["text"]) for i, p in enumerate(content) if isinstance(p, dict) and isinstance(p.get("text"), str)]
    found += [(("call", j), text) for j, fn in _calls(msg) if (text := _arguments(fn)) is not None]
    return found


def _with_text(msg, part, text):
    if part is None:
        return {**msg, "content": text}
    if isinstance(part, tuple):
        calls = list(msg["tool_calls"])
        fn = calls[part[1]]["function"]
        if isinstance(fn.get("arguments"), (dict, list)):
            text = json.loads(text)  # it came in as an object, so it goes out as one
        calls[part[1]] = {**calls[part[1]], "function": {**fn, "arguments": text}}
        return {**msg, "tool_calls": calls}
    parts = list(msg["content"])
    parts[part] = {**parts[part], "text": text}
    return {**msg, "content": parts}


def _is_image(part):
    return isinstance(part, dict) and (part.get("type") in ("image_url", "image", "input_image") or "image_url" in part)


def _without_images(msg):
    """(message, changed): the message with each image replaced by IMAGE_MARK. An Ollama `images` entry is
    removed from the list and the marker goes into the text instead, because a marker is not valid image data."""
    content = msg.get("content") if isinstance(msg, dict) else None
    images = msg.get("images") if isinstance(msg, dict) else None
    out = msg
    if isinstance(content, list) and any(_is_image(p) for p in content):
        out = {**out, "content": [{"type": "text", "text": IMAGE_MARK} if _is_image(p) else p for p in content]}
    if isinstance(images, list) and images:
        out = {k: v for k, v in out.items() if k != "images"}
        marks = "\n".join([IMAGE_MARK] * len(images))
        text = out.get("content")
        out["content"] = [*text, {"type": "text", "text": marks}] if isinstance(text, list) else f"{text or ''}\n{marks}".strip()
    return out, out is not msg


def _strip_images(messages, before=None):
    """(messages, count): images removed from the messages before index `before` (all when None)."""
    out, count = list(messages), 0
    for i in range(len(out) if before is None else before):
        out[i], gone = _without_images(out[i])
        count += gone
    return out, count


def _group(messages, index, latest):
    """Cut order of a message, or None when it is never cut (system messages and anything else)."""
    role = messages[index].get("role") if isinstance(messages[index], dict) else None
    if not isinstance(role, str):
        return None  # an unknown role is never cut
    if role == "user":
        return LAST_GROUP if index == latest else 2
    return {"tool": 0, "assistant": 1}.get(role)


def _cut_text(text, over, floor):
    """`text` with its middle replaced by a marker, `over` characters shorter if it can. None if it cannot shrink."""
    keep = max(floor, len(text) - over - CUT_SLACK)
    mark = CUT_MARK.format(n=len(text) - keep)
    if keep + len(mark) >= len(text):
        return None
    front = keep - keep // 2
    return text[:front] + mark + text[len(text) - keep // 2:]


def _cut_strings(value, over, floor):
    """(value, characters saved): the strings inside a parsed JSON value cut until `over` characters are gone."""
    if isinstance(value, str):
        cut = _cut_text(value, over, floor)
        return (value, 0) if cut is None else (cut, len(value) - len(cut))
    if not isinstance(value, (dict, list)):
        return value, 0
    out, saved = value.copy(), 0
    for key, item in value.items() if isinstance(value, dict) else enumerate(value):
        if saved >= over:
            break
        out[key], gained = _cut_strings(item, over - saved, floor)
        saved += gained
    return out, saved


def _cut_arguments(text, over, floor):
    """Like _cut_text for tool-call arguments, but JSON stays JSON. Text that never was JSON is cut as plain text."""
    try:
        value = json.loads(text)
    except ValueError:
        return _cut_text(text, over, floor)
    value, saved = _cut_strings(value, over, floor)
    return json.dumps(value, ensure_ascii=False) if saved else None


def _slots(messages, group):
    """(index, part, text) of every text in this cut group, longest first."""
    latest = max((i for i, m in enumerate(messages) if _is_user(m)), default=None)
    found = [(i, part, text) for i in range(len(messages)) if _group(messages, i, latest) == group
             for part, text in _texts(messages[i])]
    return sorted(found, key=lambda slot: -len(slot[2]))


def _shorten(body, messages, limit):
    """(messages, indexes, last): the same messages with the middle of long texts cut until the request fits.
    `last` is True when the latest user message had to be cut."""
    out, changed, last = list(messages), set(), False
    for floor in FLOORS:
        for group in range(LAST_GROUP + 1):
            for i, part, text in _slots(out, group):
                if len(text) <= floor + len(CUT_MARK) + CUT_SLACK:
                    continue
                over = tokens({**body, "messages": out}) - limit
                if over <= 0:
                    return out, changed, last
                cut = _cut_arguments if isinstance(part, tuple) else _cut_text
                new = cut(text, over * CHARS_PER_TOKEN, floor)
                if new is not None:
                    out[i] = _with_text(out[i], part, new)
                    changed.add(i)
                    last = last or group == LAST_GROUP
    return out, changed, last


def _squeeze(body, kept, limit):
    """(messages, shortened, last): `kept` made to fit by cutting texts, then by dropping the images that are left."""
    if tokens({**body, "messages": kept}) <= limit:
        return kept, 0, False
    kept, changed, last = _shorten(body, kept, limit)
    gone = 0
    if tokens({**body, "messages": kept}) > limit:
        kept, gone = _strip_images(kept)
    return kept, len(changed) + gone, last


def trim(body, window, *, reserve=RESERVE):
    """(new_body, cut). `body` is a parsed chat request. `cut` is the number of messages dropped, with `.shortened`
    for the long ones that lost their middle (or their images) and `.last` for the latest user message cut as the
    last step. The body comes back as the same object when nothing was changed: that is how a caller tells. It is
    unchanged too when it fits or has no messages. A request is never refused for its size."""
    messages = body.get("messages") if isinstance(body, dict) else None
    limit = window - reserve
    if not isinstance(messages, list) or tokens(body) <= limit:
        return body, Cut()
    latest = max((i for i, m in enumerate(messages) if _is_user(m)), default=0)
    messages, pictures = _strip_images(messages, latest)
    head, middle, tail = _split(messages)
    units = _units(middle) + _units(tail)
    order = _droppable(units, len(_units(middle)))
    k = _drop_least(body, (head, units, order), window, limit)
    gone = set(order[:k])
    dropped = sum(len(units[n]) for n in gone)
    kept = _assemble(head, units, gone, _fit_note(dropped, window))
    kept, shortened, last = _squeeze(body, kept, limit)
    shortened += pictures
    if not (dropped or shortened):
        return body, Cut()
    kept[len(head)] = _note(dropped, shortened, window, last)
    return {**body, "messages": kept}, Cut(dropped, shortened, last)


LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


_HOST_HEADER = re.compile(r"(\[::1\]|[a-z0-9.]+)(?::[0-9]{1,5})?")


def loopback_host(value):
    """True when a Host header names this machine. Any other name may be a DNS-rebinding page in a browser."""
    host = (value or "").strip().lower()
    if host in LOOPBACK_HOSTS:
        return True
    found = _HOST_HEADER.fullmatch(host)  # the whole value: nothing may trail the name or the port
    return bool(found) and found.group(1).strip("[]") in LOOPBACK_HOSTS


# What a coding app may ask through the relay. Anything else stays on Ollama's own port. Where each path is
# used is listed in docs/TECH_DEBT.md (row RC-23).
_READ = ("/", "/api/tags", "/api/version", "/api/ps", "/v1/models")
ALLOWED = {
    "GET": _READ,
    "HEAD": _READ,
    "POST": CHAT_PATHS + ("/api/generate", "/api/show", "/api/embed", "/api/embeddings", "/v1/completions",
                          "/v1/embeddings", "/v1/messages"),
}
MODEL_PREFIX = "/v1/models/"  # GET one model: the id may itself hold slashes (hf.co/user/repo:quant)
SIMPLE_TYPES = ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data")
_LOCAL_ORIGIN = re.compile(r"http://(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?", re.IGNORECASE)
_CONTROL = re.compile(r"[\x00-\x20\x7f]")


def _cross_site(headers):
    """True when a browser says this request comes from a page that is not on this machine."""
    origin = headers.get("Origin")
    if origin is not None:  # a loopback page wins: browsers call localhost and 127.0.0.1 different sites
        return not _LOCAL_ORIGIN.fullmatch(origin.strip())
    return (headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site"


def _bad_target(target):
    """True when the request target could change who we talk to once it is appended to the upstream URL."""
    return not target.startswith("/") or target.startswith("//") or bool(_CONTROL.search(target))


def _listed(method, path):
    if path in ALLOWED.get(method, ()):
        return True
    return method in ("GET", "HEAD") and path.startswith(MODEL_PREFIX) and ".." not in path


def _simple_type(method, headers):
    kind = (headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
    return method == "POST" and kind in SIMPLE_TYPES


def refusal(method, target, headers):
    """(status, reason) when the relay must not forward this request, else None. Decided before the body is read."""
    if _cross_site(headers):
        return 403, "The relay does not answer web pages from other sites"
    if _bad_target(target):
        return 400, "The relay needs a plain path that starts with one slash"
    if not _listed(method, target.split("?", 1)[0]):
        return 403, "The relay does not forward this request: use Ollama's own port for model management"
    if _simple_type(method, headers):
        return 415, "Send the body as application/json"
    return None


_STREAM_DONE_PATHS = ("/v1/chat/completions", "/v1/completions")


class Ending:
    """Watches a streamed reply for its last line: "done": true (Ollama) or data: [DONE] (OpenAI style).
    Other reply types have no such line, so they are never reported as missing one."""

    LINE_MAX = 4 * 1024 * 1024  # a final /api/generate line carries the whole context; longer is not kept

    def __init__(self, path, content_type):
        kind = (content_type or "").lower()
        self.check = None
        if "x-ndjson" in kind:
            self.check = self._native
        elif "event-stream" in kind and path in _STREAM_DONE_PATHS:
            self.check = self._openai
        self.line = b""
        self.seen = False

    @staticmethod
    def _native(line):
        if b'"done"' not in line:
            return False
        try:
            obj = json.loads(line)
        except ValueError:
            return False
        return isinstance(obj, dict) and obj.get("done") is True

    @staticmethod
    def _openai(line):
        return line.startswith(b"data:") and line[5:].strip() == b"[DONE]"

    def feed(self, chunk):
        if self.check is None or self.seen:
            return
        *lines, rest = (self.line + chunk).split(b"\n")
        self.seen = any(self.check(line.strip()) or self._long_done(line) for line in lines)
        self.line = rest[:self.LINE_MAX]

    def _long_done(self, line):
        """A whole line longer than what is kept cannot be parsed: look for the flag in the kept start."""
        return self.check == self._native and len(line) >= self.LINE_MAX and b'"done":true' in line

    def missing(self):
        """True when this reply should have ended with a final line and did not."""
        return self.check is not None and not (self.seen or self.check(self.line.strip()))


def patch_show(reply, window):
    """An /api/show reply with every `*.context_length` in model_info capped at the real window."""
    info = reply.get("model_info") if isinstance(reply, dict) else None
    if not isinstance(info, dict):
        return reply
    fixed = {k: (min(v, window) if k.endswith(".context_length") and isinstance(v, int) else v)
             for k, v in info.items()}
    return {**reply, "model_info": fixed}
