"""Recover when the model sends a tool call Ollama can't parse (HTTP 500 "error parsing tool call").

The SDK never retries that 500, and the agent that got it is dead: later messages come back empty. So recovery
always opens a fresh agent. Whether the prompt is sent again is the caller's default
(on in normal chat, off in /steps); AGL_TOOLCALL_RECOVER=1 turns it on and =0 turns it off.

A caller that passes `progress` (see snapshot) also keeps the work: the fresh agent is told which files changed,
and an attempt that changed one doesn't count toward LIMIT. CEILING bounds the total.
"""
import hashlib
import os

from agl.app.agent_state import MAX_TOOL_CALLS

# Ollama's 500, and the harness's "model output error: invalid tool call error (...)". Both leave a dead agent.
PARSE_ERRORS = ("error parsing tool call", "invalid tool call error")
LIMIT = 4  # retries in a row that changed no file
CEILING = 5  # retries in all, however much each one did
SKIP_DIRS = frozenset({".agl", ".git", ".venv", "node_modules", "__pycache__"})
MAX_FILES, MAX_BYTES, MAX_NAMED = 2000, 1_000_000, 20
NOTE = "An earlier attempt may have changed some files. Read the files before you edit them."


LIMIT_LINE = (f"Stopped: this chat reached its limit of {MAX_TOOL_CALLS} tool calls, so the model may have been "
              "going round in circles. Files it already changed stay changed. Your next message starts a fresh chat.")


def notice(attempt, limit):
    return f"The model sent a tool call Ollama couldn't read. Trying again ({attempt} of {limit})."


def gave_up(changed):
    """The one line the user reads when the retries run out."""
    more = f" and {len(changed) - MAX_NAMED} more" if len(changed) > MAX_NAMED else ""
    kept = f"{', '.join(changed[:MAX_NAMED])}{more} (check them)" if changed else "no files changed"
    return (f"The model kept sending tool calls Ollama couldn't read, so I stopped. Kept: {kept}. "
            "To continue, send your request again, or a smaller piece of it.")


class GaveUp(RuntimeError):
    """The retries ran out. The parse error is its cause."""


def snapshot(root):
    """{relative path: (size, mtime_ns, path)} for the workspace's files. Nothing is opened: this runs on every
    turn, and only a turn that fails needs to look inside (see look)."""
    seen = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            if len(seen) >= MAX_FILES:
                return seen
            path = os.path.join(folder, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            seen[os.path.relpath(path, root).replace(os.sep, "/")] = (stat.st_size, stat.st_mtime_ns, path)
    return seen


def look(state):
    """(digest, lines) of one snapshot entry. Big or unreadable files are known by size and time, lines None."""
    size, mtime, path = state
    if size <= MAX_BYTES:
        try:
            with open(path, "rb") as handle:
                data = handle.read()
            return hashlib.sha256(data).hexdigest(), len(data.splitlines())
        except OSError:
            pass
    return f"{size}:{mtime}", None


def _changed(before, after):
    return sorted(path for path, state in after.items() if before.get(path) != state)


def _retry_message(prompt, changed, looks):
    """The task again, plus what earlier attempts left behind."""
    if not changed:
        return f"{prompt}\n\n{NOTE}"
    size = {path: ("empty" if looks[path][1] == 0 else "large" if looks[path][1] is None else f"{looks[path][1]} lines")
            for path in changed[:MAX_NAMED]}
    listed = ", ".join(f"{path} ({what})" for path, what in size.items())
    more = f" and {len(changed) - MAX_NAMED} more" if len(changed) > MAX_NAMED else ""
    return (f"{prompt}\n\nAn earlier attempt at this task stopped partway. Files it changed so far: {listed}{more}. "
            "They may be incomplete or wrong. Read them before you edit them, then do only what's still missing. "
            "Don't start over.")


class _Attempts:
    """Counts the retries and remembers what the files looked like."""

    def __init__(self, progress):
        self._progress = progress
        self.start = self.last = progress() if progress else {}
        self.looks = {}  # what the changed files held at the last failure
        self.total = self.stalled = 0
        self.kept = False
        self.changed = []  # every file changed since the task started

    def next(self, prompt):
        """(message to send, (n, limit) for the notice), or None when it is time to give up."""
        now = self._progress() if self._progress else {}
        changed = self.changed = _changed(self.start, now)
        looks = {path: look(now[path]) for path in changed}
        # Writing the same text again moves the time, not the digest.
        if any(looks[path][1] != 0 and looks[path] != self.looks.get(path) for path in _changed(self.last, now)):
            self.stalled, self.kept = 0, True
        self.last, self.looks = now, looks
        self.total += 1
        self.stalled += 1
        if self.stalled > LIMIT or self.total > CEILING:
            return None
        message = _retry_message(prompt, changed, looks)
        return message, (self.total, CEILING if self.kept else LIMIT)


class LiveAgent:
    """An agent that can be swapped for a fresh one, so whoever holds it never holds a dead one."""

    def __init__(self, new_agent):
        self._new_agent = new_agent
        self._context = None
        self._agent = None
        self.reply = None

    async def __aenter__(self):
        self._context = self._new_agent()
        self._agent = await self._context.__aenter__()
        return self

    async def __aexit__(self, *exc):
        return await self._context.__aexit__(*exc)

    async def renew(self):
        try:
            await self._context.__aexit__(None, None, None)
        except Exception:
            pass  # it is being thrown away because it already failed
        await self.__aenter__()

    async def chat(self, prompt):
        self.reply = await self._agent.chat(prompt)
        return self.reply

    async def renew_if_spent(self):
        """True after swapping out an agent whose tool calls ran out: it would only answer with nothing."""
        reply, self.reply = self.reply, None
        if getattr(getattr(reply, "stop_reason", None), "name", None) != "MAX_TOOL_CALLS_EXCEEDED":
            return False
        await self.renew()
        return True


async def send(agent, prompt, turn, *, environ, say, default_on=False, progress=None, first=None, tell=print):
    """Run `turn(agent, message)`, one full send and read. After the parse error the agent is renewed;
    with the switch on, the task `prompt` is also sent again. `first` replaces it for the first send only,
    for a follow-up that would mean nothing to a fresh agent."""
    message = prompt if first is None else first
    attempts = _Attempts(progress)
    while True:
        try:
            result = await turn(agent, message)
            if hasattr(agent, "renew_if_spent") and await agent.renew_if_spent():
                tell(LIMIT_LINE)
            return result
        except Exception as exc:
            if not (hasattr(agent, "renew") and any(known in str(exc).lower() for known in PARSE_ERRORS)):
                raise
            try:
                await agent.renew()
            except Exception as renew_error:
                raise exc from renew_error  # the parse error is the real cause
            if not {"1": True, "0": False}.get(environ.get("AGL_TOOLCALL_RECOVER"), default_on):
                raise
            following = attempts.next(prompt)
            if following is None:
                raise GaveUp(gave_up(attempts.changed)) from exc
            message, count = following
            say(*count)
