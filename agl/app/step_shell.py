"""Step mode inside the built-in shell (C4 B3): `/steps <task>`, and the resume question at shell start.

The disk, git and test-command work arrives as `ports.step_io` (agl/platform/step_io.py), so this module stays
in the app layer. The test command lives only in memory for one run (agl/app/step_runner.py).
"""
from __future__ import annotations

import datetime
import os
from typing import Any

from agl.app import step_runner
from agl.core import prompt_fit, steps
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT

COMMAND = "/steps"
USAGE = "Usage: /steps <task>"
DEFAULT_WINDOW = 8192  # step mode's floor when stage 4 could not read the window (inferred)


class _Writer:
    """Turns the shell's print-style `out` into the `write` the step runner uses."""

    def __init__(self, out: Any):
        self._out = out

    def write(self, text: str) -> None:
        self._out(text, end="", flush=True)


def window_from(checked: Any) -> int:
    """The window stage 4 read, `(tokens, source)`, or the floor when it read nothing."""
    if isinstance(checked, tuple) and checked and isinstance(checked[0], int) and checked[0] > 0:
        return checked[0]
    return DEFAULT_WINDOW


def is_steps(line: str) -> bool:
    """True for `/steps` and `/steps <task>`, not for `/stepsx`."""
    return line == COMMAND or line.startswith(COMMAND + " ")


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def plain_text(text: str, *, keep_newlines: bool = False) -> str:
    """The text with control characters (ANSI escapes, bells, carriage returns) dropped. Tab and space stay; newlines stay when asked."""
    keep = {"\t", "\n"} if keep_newlines else {"\t"}
    return "".join(ch for ch in text if ch in keep or ch.isprintable())


_HIDE_THINKING = frozenset({"0", "false", "no", "off"})
THINK_OPEN, THINK_CLOSE = "<think>", "</think>"
THINK_MAX_LINES, THINK_MAX_CHARS = 8, 600


def show_thinking_enabled(environ: Any = None) -> bool:
    """True unless AGL_SHOW_THINKING is set to 0/false/no/off."""
    env = os.environ if environ is None else environ
    value = (env.get("AGL_SHOW_THINKING") or "").strip().lower()
    return value not in _HIDE_THINKING


def extract_chunk_thinking(chunk: Any) -> tuple[str, str]:
    """`(thinking, answer)` from one streamed chunk. Handles object attributes or plain text."""
    for key in ("thinking", "reasoning", "reasoning_content"):
        value = getattr(chunk, key, None)
        if isinstance(value, str) and value:
            answer = getattr(chunk, "content", None)
            if not isinstance(answer, str):
                answer = "" if type(chunk) is not str else str(chunk)
            return value, answer
    return "", str(chunk)


def format_thinking_block(text: str, *, color: bool = True, max_lines: int = THINK_MAX_LINES,
                          max_chars: int = THINK_MAX_CHARS) -> str:
    """A dim, short `Thinking:` block capped to `max_lines` / `max_chars`."""
    cleaned = plain_text((text or "").strip(), keep_newlines=True)
    if not cleaned:
        return ""
    lines = cleaned.splitlines()
    clipped = False
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        clipped = True
    body = "\n".join(lines)
    if len(body) > max_chars:
        body = body[:max_chars].rstrip()
        clipped = True
    indented = "\n".join(f"  {line}" for line in body.splitlines())
    if clipped:
        indented += "\n  ..."
    block = f"Thinking:\n{indented}\n"
    if color and not os.environ.get("NO_COLOR"):
        return f"\x1b[2m{block}\x1b[0m"
    return block


class ThinkStreamSplitter:
    """Splits streamed text chunks into `(thinking_parts, answer_parts)` across `<think>...</think>` tags."""

    def __init__(self) -> None:
        self._buf = ""
        self._in_think = False

    def feed(self, text: str) -> tuple[str, str]:
        self._buf += text
        think_out: list[str] = []
        ans_out: list[str] = []
        while self._buf:
            tag = THINK_CLOSE if self._in_think else THINK_OPEN
            pos = self._buf.find(tag)
            if pos >= 0:
                target = think_out if self._in_think else ans_out
                target.append(self._buf[:pos])
                self._buf = self._buf[pos + len(tag):]
                self._in_think = not self._in_think
                continue
            keep = len(tag) - 1
            if len(self._buf) > keep:
                target = think_out if self._in_think else ans_out
                target.append(self._buf[:-keep])
                self._buf = self._buf[-keep:]
            break
        return "".join(think_out), "".join(ans_out)

    def flush(self) -> tuple[str, str]:
        rest, self._buf = self._buf, ""
        return (rest, "") if self._in_think else ("", rest)


def _io(ports: Any, workspace: Any) -> Any:
    """The step I/O port, or None when step mode can't run here (no port, or no workspace)."""
    io = getattr(ports, "step_io", None)
    return io if workspace and io is not None else None


def _open_position(io: Any, workspace: Any) -> tuple[int, int] | None:
    text = io.read_checkpoint(workspace)
    return steps.position(text) if isinstance(text, str) else None


async def _run(task: str, *, io: Any, new_agent: Any, workspace: Any, window: int, ports: Any, out: Any,
               input_fn: Any, memory: Any = None) -> str:
    if io.is_tracked(workspace):
        path = io.checkpoint_path(workspace)
        out(f"Not changed: {path} is already tracked by git, so notes in it would be committed. "
            "Run `git rm --cached .agl/checkpoint.md` (this keeps your file), add .agl/ to .gitignore, "
            "then run this again. Nothing was written.")
        return "tracked"
    if io.leaves_project(workspace):
        out(f"Not changed: {io.checkpoint_path(workspace)} points outside the project folder. Nothing was written.")
        return "outside"
    out(f"Step mode. Window: {window} tokens. Each step is a fresh chat.")
    if task and _open_position(io, workspace) is None:
        out("Planning. Nothing runs until you type y.")
    elif task:
        out("Open steps are already in the checkpoint. Finishing those first; the new task was not planned.")
    return await step_runner.run_steps(
        task, new_agent=new_agent,
        read_ck=lambda: io.read_checkpoint(workspace),
        write_ck=lambda text: io.write_checkpoint(workspace, text),
        snapshot=lambda: ports.task_report.snapshot(workspace),
        window=window, system_tokens=prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT),
        input_fn=input_fn, out=_Writer(out), now=_now,
        checkpoint_path=str(io.checkpoint_path(workspace)),
        run_test=lambda cmd: io.run_test(cmd, workspace),
        workspace=os.path.abspath(str(workspace)), memory=memory)


async def handle(line: str, *, new_agent: Any, workspace: Any, window: int, ports: Any, out: Any,
                 input_fn: Any, memory: Any = None) -> str:
    """Run `/steps <task>` typed at the shell. Returns the runner's outcome, or "usage" / "unavailable"."""
    task = line[len(COMMAND):].strip()
    if not task:
        out(USAGE)
        return "usage"
    io = _io(ports, workspace)
    if io is None:
        out("Step mode needs the workspace folder, so it can't run here.")
        return "unavailable"
    return await _run(task, io=io, new_agent=new_agent, workspace=workspace, window=window, ports=ports,
                      out=out, input_fn=input_fn, memory=memory)


async def offer_resume(*, new_agent: Any, workspace: Any, window: int, ports: Any, out: Any,
                       input_fn: Any, memory: Any = None) -> str:
    """Before the first prompt: when the checkpoint has open steps, ask once. Only y or yes resumes."""
    io = _io(ports, workspace)
    if io is None:
        return "none"
    try:
        text = io.read_checkpoint(workspace)
        pos = steps.position(text) if isinstance(text, str) else None
    except Exception as exc:  # e.g. UnicodeDecodeError: PowerShell `>` writes UTF-16. Never stop the shell here.
        out(f"Could not read {io.checkpoint_path(workspace)} ({type(exc).__name__}), so there is nothing to resume. "
            "Save it as UTF-8, or delete it to start fresh.")
        return "none"
    if pos is None:
        return "none"
    for number, step in enumerate(steps.open_steps(text), start=pos[0]):
        out(f"  Step {number} of {pos[1]}: {plain_text(step)}")
    try:
        answer = input_fn(f"Resume at step {pos[0]} of {pos[1]}? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return "no"
    if answer.strip().lower() not in ("y", "yes"):
        return "no"
    return await _run("", io=io, new_agent=new_agent, workspace=workspace, window=window, ports=ports,
                      out=out, input_fn=input_fn, memory=memory)
