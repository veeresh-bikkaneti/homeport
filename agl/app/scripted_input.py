"""--answers FILE, --script FILE, --transcript FILE: a file stands in for the person at the keyboard.

--answers: every question the setup would ask a person takes the next line of FILE, as if typed.

The app layer. The file is read once, up front, and refused whole when it is not a small plain-text
file, so nothing is answered from a file that was never valid. Running out of lines stops the run with
exit 3. Running out never means yes. Swapping builtins.input covers every prompt, because the prompts
look up input() at call time and the menu cursor already falls back to typed mode when input is swapped.

--script: the lines typed at the chat's `You >` prompt (and /steps questions), in order. The end of the file is
the end of input, which the chat already treats as goodbye. --transcript: every line the run prints, with a
timestamp and the same token masking, written only to the path given. guard() wraps the whole run, so input()
and stdout are put back in a finally, and the exit code says whether the script ran to its end.
"""
import builtins
import contextlib
import os
import re
import sys
import time

MAX_BYTES = 1_000_000
MAX_LINES = 2000
REFUSED_EXIT = 2
RAN_OUT_EXIT = 3
# A line that names a token is echoed as this, never as the text itself.
SECRET_MARK = re.compile(r"HF_TOKEN=|Bearer\s", re.IGNORECASE)
YES_CONFLICT = ("--yes and --answers do opposite things: --yes skips the questions, "
                "--answers answers them. Pick one.")
YES_SCRIPT = ("--yes and --script do opposite things: --yes skips the questions, "
              "--script types the chat for you. Pick one.")
NO_TERMINAL = ("--script needs a terminal for the setup questions when there is no --answers FILE. "
               "Add --answers FILE, or run it from a terminal.")
NEEDS_SCRIPT = "--transcript needs --script: it logs a scripted chat. Add --script FILE."
NEEDS_DECK = "--commands needs --deck: it types commands into the terminal deck. Add --deck."
CHAT_PROMPT = "You >"
SCRIPT_FAILED_EXIT = 1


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


def _end_of_script(prompt):
    raise EOFError


class ScriptReader(LineReader):
    """The chat's input: the next script line, echoed. Counts what the exit code needs: typed exit, failed turns, lines left."""
    EXIT_WORDS = ("exit", "quit", "q")

    def __init__(self, lines, out):
        super().__init__(lines, out, on_empty=_end_of_script)
        self.exited = False
        self.failures = 0

    def __call__(self, prompt=""):
        answer = super().__call__(prompt)
        if prompt.strip() == CHAT_PROMPT and answer.strip().lower() in self.EXIT_WORDS:
            self.exited = True
        return answer

    def failed(self):
        """The chat calls this when a turn raised."""
        self.failures += 1

    def exit_code(self):
        unread = len(self._lines) - self._next
        return SCRIPT_FAILED_EXIT if self.failures or (unread and not self.exited) else 0


class _Tee:
    """sys.stdout while --transcript is on: everything still prints, and each whole line is also stamped into the file."""

    def __init__(self, real, handle):
        self.real = real
        self._handle = handle
        self._pending = ""

    def write(self, text):
        *whole, self._pending = (self._pending + text).split("\n")
        for line in whole:
            self._stamp(line)
        return self.real.write(text)

    def _stamp(self, line):
        self._handle.write(f"[{time.strftime('%Y-%m-%dT%H:%M:%S')}] {_shown(line)}\n")
        self._handle.flush()

    def close(self):
        if self._pending:
            self._stamp(self._pending)
        self._handle.close()

    def __getattr__(self, name):
        return getattr(self.real, name)


_ACTIVE = {"reader": None, "tee": None}


def _refuse(message):
    sys.stderr.write(message + "\n")
    sys.exit(REFUSED_EXIT)


def _has_terminal():
    return all(getattr(stream, "isatty", lambda: False)() for stream in (sys.stdin, sys.stdout))


def _check_flags(args):
    answers, script = getattr(args, "answers", None), getattr(args, "script", None)
    yes = getattr(args, "yes", False)
    if getattr(args, "transcript", None) is not None and script is None:
        _refuse(NEEDS_SCRIPT)
    if yes and answers is not None:
        _refuse(YES_CONFLICT)
    if yes and script is not None:
        _refuse(YES_SCRIPT)
    if script is not None and answers is None and not _has_terminal():
        _refuse(NO_TERMINAL)


def _load_or_refuse(path, label):
    if path is None:
        return None
    try:
        return load_lines(path, label)
    except ScriptFileError as exc:
        _refuse(str(exc))


def deck_commands(args):
    """--commands FILE for --deck: hand over every line on the first call, then end the deck cleanly (KeyboardInterrupt)
    on the next refresh so an unattended file without a closing `stop` never hangs. None when the flag is off."""
    path = getattr(args, "commands", None)
    if path is None:
        return None
    if not getattr(args, "deck", False):
        _refuse(NEEDS_DECK)
    waiting = _load_or_refuse(path, "--commands")
    sent = []

    def next_batch():
        if sent:
            raise KeyboardInterrupt
        sent.append(True)
        batch = list(waiting)
        waiting.clear()
        return batch

    return next_batch


def _open_transcript(path):
    if path is None:
        return None
    try:
        handle = open(path, "w", encoding="utf-8")  # only the path the person gave
    except OSError as exc:
        _refuse(f"--transcript: cannot write {path}: {exc.strerror or exc}")
    return _Tee(sys.stdout, handle)


def apply(args, out):
    """Swap builtins.input for the answers reader, and set up --script and --transcript. Returns the restore function; no flag means nothing changes."""
    _check_flags(args)
    answers = _load_or_refuse(getattr(args, "answers", None), "--answers")
    script = _load_or_refuse(getattr(args, "script", None), "--script")
    tee = _open_transcript(getattr(args, "transcript", None))
    real = builtins.input
    if answers is not None:
        builtins.input = LineReader(answers, out, on_empty=_ran_out(out))
    if tee is not None:
        sys.stdout = tee
        _ACTIVE["tee"] = tee
    if script is not None:
        _ACTIVE["reader"] = ScriptReader(script, out)

    def restore():
        builtins.input = real
        _close_run()
    return restore


def _close_run():
    tee, _ACTIVE["tee"], _ACTIVE["reader"] = _ACTIVE["tee"], None, None
    if tee is not None:
        if sys.stdout is tee:
            sys.stdout = tee.real
        tee.close()


def hand_off():
    """A relaunched run read the script, so its exit code is the verdict; this process must not add its own."""
    _ACTIVE["reader"] = None


def chat_input():
    """What the chat reads `You >` from: the --script reader when there is one, else input() as it is right now."""
    return _ACTIVE["reader"] or builtins.input


def _script_code():
    reader = _ACTIVE["reader"]
    return reader.exit_code() if reader is not None else 0


@contextlib.contextmanager
def guard():
    """Wrap one whole run. However it ends, input() and stdout are put back; a --script run exits non-zero when it did not finish clean."""
    real = builtins.input
    try:
        yield
    except SystemExit as stop:
        code = _script_code()
        if stop.code in (0, None) and code:
            raise SystemExit(code) from None
        raise
    else:
        code = _script_code()
        if code:
            raise SystemExit(code)
    finally:
        builtins.input = real
        _close_run()


@contextlib.contextmanager
def session(args, out):
    """guard() plus apply() for one run, for callers that hold the args already."""
    with guard():
        apply(args, out)
        yield
