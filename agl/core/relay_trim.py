"""C2 relay: pure decisions for the local relay that sits between a coding app and Ollama. No I/O.

When a chat request is bigger than the real window, the relay shrinks it until it fits and never refuses it
(a big prompt is allowed; the relay's job is to make it fit). In order:
  1. drop the oldest middle turns, keeping the system messages, the first user message (the goal), the latest
     user message and the last few messages;
  2. if that is still too big, drop older turns from the tail too, down to the latest user message;
  3. if it is still too big, cut the middle out of the longest texts: tool results first, then assistant text,
     then the goal and older user messages, and the latest user message last. Each cut keeps the start and the end.
An assistant turn and the tool results after it go together, so a tool call is never left without its result.
System messages, `tools` and tool-call arguments are never cut, so a request whose system messages and tools alone
are over the window goes out as small as it can get, not refused. The relay also reports the real window in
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
LAST_GROUP = 3       # cut order: 0 tool results, 1 assistant, 2 other user messages, 3 the latest user message


class Cut(int):
    """The messages dropped, as a number. `.shortened` is how many long messages lost their middle."""

    def __new__(cls, dropped=0, shortened=0):
        item = super().__new__(cls, dropped)
        item.shortened = shortened
        return item


def tokens(value):
    """A rough token count of a message list or a request body."""
    return len(json.dumps(value, ensure_ascii=False)) // CHARS_PER_TOKEN


def describe(dropped, shortened):
    """What the relay did, in words: used by the note in the request and by the relay log line."""
    parts = []
    if dropped:
        parts.append(f"dropped {dropped} earlier message{'' if dropped == 1 else 's'}")
    if shortened:
        parts.append(f"shortened {shortened} long message{'' if shortened == 1 else 's'}")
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


def _note(dropped, shortened, window):
    return {"role": "system", "content": NOTE.format(window=window, what="has " + describe(dropped, shortened))}


def _drop_least(body, parts, window, limit):
    """How many of the droppable units, oldest first, must go for the request to fit (all of them if none is enough)."""
    head, units, order = parts
    count = {n: len(unit) for n, unit in enumerate(units)}

    def fits(k):
        gone = set(order[:k])
        note = _note(sum(count[n] for n in gone), 1, window) if gone else None
        return tokens({**body, "messages": _assemble(head, units, gone, note)}) <= limit

    low, high = 0, len(order)
    while low < high:  # fewer dropped units never makes the request bigger: bisect
        mid = (low + high) // 2
        low, high = (low, mid) if fits(mid) else (mid + 1, high)
    return low


def _texts(msg):
    """[(part, text)] for the text a message holds. `part` is None for a plain string, else the index in a list."""
    content = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(content, str):
        return [(None, content)]
    if isinstance(content, list):
        return [(i, p["text"]) for i, p in enumerate(content) if isinstance(p, dict) and isinstance(p.get("text"), str)]
    return []


def _with_text(msg, part, text):
    if part is None:
        return {**msg, "content": text}
    parts = list(msg["content"])
    parts[part] = {**parts[part], "text": text}
    return {**msg, "content": parts}


def _group(messages, index, latest):
    """Cut order of a message, or None when it is never cut (system messages and anything else)."""
    role = messages[index].get("role") if isinstance(messages[index], dict) else None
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


def _slots(messages, group):
    """(index, part, text) of every text in this cut group, longest first."""
    latest = max((i for i, m in enumerate(messages) if _is_user(m)), default=None)
    found = [(i, part, text) for i in range(len(messages)) if _group(messages, i, latest) == group
             for part, text in _texts(messages[i])]
    return sorted(found, key=lambda slot: -len(slot[2]))


def _shorten(body, messages, limit):
    """(messages, indexes): the same messages with the middle of long texts cut until the request fits."""
    out, changed = list(messages), set()
    for floor in FLOORS:
        for group in range(LAST_GROUP + 1):
            for i, part, text in _slots(out, group):
                if len(text) <= floor + len(CUT_MARK) + CUT_SLACK:
                    continue
                over = tokens({**body, "messages": out}) - limit
                if over <= 0:
                    return out, changed
                new = _cut_text(text, over * CHARS_PER_TOKEN, floor)
                if new is not None:
                    out[i] = _with_text(out[i], part, new)
                    changed.add(i)
    return out, changed


def trim(body, window, *, reserve=RESERVE):
    """(new_body, cut). `body` is a parsed chat request. `cut` is the number of messages dropped, with `.shortened`
    for the long ones that lost their middle. The body comes back as the same object when nothing was changed:
    that is how a caller tells. It is unchanged too when it fits or has no messages."""
    messages = body.get("messages") if isinstance(body, dict) else None
    limit = window - reserve
    if not isinstance(messages, list) or tokens(body) <= limit:
        return body, Cut()
    head, middle, tail = _split(messages)
    units = _units(middle) + _units(tail)
    order = _droppable(units, len(_units(middle)))
    k = _drop_least(body, (head, units, order), window, limit)
    gone = set(order[:k])
    dropped = sum(len(units[n]) for n in gone)
    kept = _assemble(head, units, gone, _note(dropped, len(messages), window))
    if tokens({**body, "messages": kept}) > limit:
        kept, changed = _shorten(body, kept, limit)
    else:
        changed = set()
    if not (dropped or changed):
        return body, Cut()
    kept[len(head)] = _note(dropped, len(changed), window)
    return {**body, "messages": kept}, Cut(dropped, len(changed))


LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


def loopback_host(value):
    """True when a Host header names this machine. Any other name may be a DNS-rebinding page in a browser."""
    host = (value or "").strip().lower()
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]  # [::1]:11435
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]  # localhost:11435
    return host in LOOPBACK_HOSTS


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
