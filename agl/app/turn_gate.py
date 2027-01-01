"""Stop and say what you mean to do: no file changes in a turn whose request names nothing to work on.

A deny rule sees only the tool's arguments, so the turn's message is kept here while the turn runs. Arm it once per
thing the user typed, outside any retry or re-ask, so those stay blocked too. Nothing is armed between turns, and
step mode (/steps) never arms it. A follow-up ("yes, do that") leans on its chat's Session: what the user asked
before, the model's last reply, and whether an earlier turn was already let through.
"""
import contextlib
import os
import re

from agl.app import recover

REASON = ("Nothing was changed. The request names no file or code name, so don't change files in this turn. Reply to "
          "the user: say what you assume they want and which files you'd change, or ask them. They'll answer in "
          "their next message.")
NOT_PATHS = frozenset({"e.g", "i.e", "and/or", "i/o", "n/a", "a/b", "w/o"})
_FILE_NAME = re.compile(r"[\w.-]*\.[A-Za-z][A-Za-z0-9]{0,11}")
_BACKTICKED = re.compile(r"`([^`\s]+)`")
_WORD = re.compile(r"\w+")

_message = None  # the turn's message, None between turns
_session = None  # the turn's chat
_blocked = None  # the turn's verdict, decided at its first write (before any file could have changed)


class Session:
    """What one chat has said so far. The chat loop owns it, so a new chat starts empty."""

    def __init__(self):
        self.asked, self.reply, self.let_through = [], "", False

    def context(self, message):
        return "\n".join([*self.asked, self.reply, message])


@contextlib.contextmanager
def turn(message, session=None):
    """Arm the block for one typed message. The caller sets `session.reply` once the model has answered."""
    global _message, _session, _blocked
    chat = session or Session()
    _message, _session, _blocked = str(message), chat, None
    try:
        yield
    finally:
        chat.let_through = chat.let_through or _blocked is False
        chat.asked.append(_message)
        _message = _session = _blocked = None


def _words(message):
    for word in message.split():
        token = word.lstrip("`'\"([{<*").rstrip("`'\")]}>,;:!?.*").removesuffix("'s")
        if token and token.lower() not in NOT_PATHS:
            yield token


def _code_names(message):
    """Backticked words, and words with an underscore or mixed case (calc_total, ShopCart)."""
    odd = (word for word in _WORD.findall(message)
           if "_" in word or (any(c.islower() for c in word) and any(c.isupper() for c in word[1:])))
    return {name.removesuffix("()") for name in _BACKTICKED.findall(message)} | set(odd)


def _patterns(message, words):
    """What a file must hold to anchor the request: a code name of the message, or a definition that one of its
    words names ("totals" names `def total`)."""
    patterns = [rf"(?<!\w){re.escape(name)}(?!\w)" for name in _code_names(message)]
    plain = {form for w in words if len(w) >= 4 and w.isalpha() for form in (w, w.removesuffix("s"))}
    if plain:
        patterns.append(rf"\b(?:def|class|function)\s+(?i:{'|'.join(sorted(plain))})\b")
    return patterns


def _found_in(patterns, files):
    if not patterns:
        return False
    pattern = re.compile("|".join(patterns))
    for _, _, path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                if pattern.search(handle.read(recover.MAX_BYTES)):
                    return True
        except OSError:
            pass
    return False


def anchored(message, roots):
    """True when `message` holds a path, a file name with an extension, the stem of a file in `roots`, a code name
    used in one of them, or a word naming a function or class one of them defines."""
    words = list(_words(message))
    if any(_FILE_NAME.fullmatch(w) or (("/" in w or "\\" in w) and any(c.isalpha() for c in w)) for w in words):
        return True
    files = {name: state for root in roots for name, state in recover.snapshot(root).items()}
    known = set()
    for name in files:
        base = os.path.basename(name).lower()
        known |= {base, os.path.splitext(base)[0]}
    return any(w.lower() in known for w in words) or _found_in(_patterns(message, words), files.values())


def unanchored(roots):
    """A policy predicate: true for every write of a turn where neither the request nor its chat anchors on
    anything."""

    def check(args):
        global _blocked
        if _message is None:
            return False
        if _blocked is None:
            _blocked = not (_session.let_through or anchored(_session.context(_message), roots))
        return _blocked

    return check
