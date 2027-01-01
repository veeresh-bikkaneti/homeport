"""Stop and say what you mean to do: the first write of a turn is refused once when the request names no file.

A deny rule sees only the tool's arguments, so the turn's message is kept here while the turn runs. Arm it once per
thing the user typed, outside any retry or re-ask, so one turn is refused at most once. Nothing is armed between
turns, and step mode (/steps) never arms it.
"""
import contextlib
import os
import re

REASON = ("Nothing was changed. The request names no file. Tell the user in one sentence what you assume they want "
          "and which files you would change, or ask them. Then you may call the tool again.")
NOT_PATHS = frozenset({"e.g", "i.e", "and/or", "i/o", "n/a", "a/b", "w/o"})
_FILE_NAME = re.compile(r"[\w.-]*\.[A-Za-z][A-Za-z0-9]{0,11}")

_message = None  # the turn's message until its first write, else None


@contextlib.contextmanager
def turn(message):
    global _message
    _message = str(message)
    try:
        yield
    finally:
        _message = None


def names_a_file(message, roots):
    """True when a word of `message` is a path, a file name with an extension, or a file in `roots`."""
    for word in message.split():
        token = word.lstrip("`'\"([{<*").rstrip("`'\")]}>,;:!?.*").removesuffix("'s")
        if not token or token.lower() in NOT_PATHS:
            continue
        if ("/" in token or "\\" in token) and any(char.isalpha() for char in token):
            return True
        if _FILE_NAME.fullmatch(token) or any(os.path.isfile(os.path.join(root, token)) for root in roots):
            return True
    return False


def first_write_unasked(roots):
    """A policy predicate, true at most once a turn: its first write, if the request names no file."""

    def check(args):
        global _message
        message, _message = _message, None
        return message is not None and not names_a_file(message, roots)

    return check
