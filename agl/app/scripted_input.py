"""--answers FILE: every question the setup would ask a person takes the next line of FILE, as if typed.

The app layer. The file is read once, up front, and refused whole when it is not a small plain-text
file, so nothing is answered from a file that was never valid. Running out of lines stops the run with
exit 3. Running out never means yes. Swapping builtins.input covers every prompt, because the prompts
look up input() at call time and the menu cursor already falls back to typed mode when input is swapped.
"""
import atexit
import builtins
import contextlib
import os
import re
import sys

MAX_BYTES = 1_000_000
MAX_LINES = 2000
REFUSED_EXIT = 2
RAN_OUT_EXIT = 3
# A line that names a token is echoed as this, never as the text itself.
SECRET_MARK = re.compile(r"HF_TOKEN=|Bearer\s", re.IGNORECASE)
YES_CONFLICT = ("--yes and --answers do opposite things: --yes skips the questions, "
                "--answers answers them. Pick one.")


class ScriptFileError(Exception):
    """A --answers file that is refused. The message says why in plain words."""


def load_lines(path, label, *, max_bytes=MAX_BYTES, max_lines=MAX_LINES):
    """Every line of a small UTF-8 text file, without its line ending. Refuses anything else before reading answers."""
    if not os.path.exists(path):
        raise ScriptFileError(f"{label}: there is no file at {path}. Check the path and run again.")
    if os.path.isdir(path):
        raise ScriptFileError(f"{label}: {path} is a folder. Give the path of a text file of answers.")
    size = os.path.getsize(path)
    if size > max_bytes:
        raise ScriptFileError(f"{label}: {path} is {size:,} bytes. The limit is {max_bytes:,} bytes (1 MB).")
    with open(path, "rb") as handle:
        raw = handle.read()
    if b"\0" in raw:
        raise ScriptFileError(f"{label}: {path} looks like a binary file, not plain text.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ScriptFileError(f"{label}: {path} is not UTF-8 text. Save it as plain UTF-8 and run again.") from None
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if len(lines) > max_lines:
        raise ScriptFileError(f"{label}: {path} has {len(lines):,} lines. The limit is {max_lines:,}.")
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def _shown(answer):
    return "*** (a token: hidden from the log)" if SECRET_MARK.search(answer) else answer


class LineReader:
    """Stands in for input(): hands out the next line and echoes it under its prompt, so the log shows which answer went to which question."""

    def __init__(self, lines, out, *, on_empty):
        self._lines = list(lines)
        self._out = out
        self._on_empty = on_empty
        self._next = 0

    def __call__(self, prompt=""):
        if self._next >= len(self._lines):
            self._on_empty(prompt)
        answer = self._lines[self._next]
        self._next += 1
        self._out(f"{prompt}{_shown(answer)}")
        return answer  # typed text only: never evaluated


def _ran_out(out):
    def stop(prompt):
        out(f"answers file ran out at: {prompt.strip() or '(a question with no text)'}")
        sys.exit(RAN_OUT_EXIT)
    return stop


def apply(args, out):
    """Swap builtins.input for the answers reader. Returns the restore function; no flag means nothing changes."""
    path = getattr(args, "answers", None)
    if path is None:
        return lambda: None
    if getattr(args, "yes", False):
        sys.stderr.write(YES_CONFLICT + "\n")
        sys.exit(REFUSED_EXIT)
    try:
        lines = load_lines(path, "--answers")
    except ScriptFileError as exc:
        sys.stderr.write(f"{exc}\n")
        sys.exit(REFUSED_EXIT)
    real = builtins.input
    builtins.input = LineReader(lines, out, on_empty=_ran_out(out))

    def restore():
        builtins.input = real

    atexit.register(restore)  # the run ends with the process, so this is its finally too
    return restore


@contextlib.contextmanager
def session(args, out):
    """apply() for the length of one run; builtins.input is put back when the block ends, however it ends."""
    restore = apply(args, out)
    try:
        yield
    finally:
        restore()
