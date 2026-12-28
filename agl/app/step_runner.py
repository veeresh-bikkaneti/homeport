"""Step runner: plan a task, run each step in a fresh chat, check it, and save the checkpoint after each step.

Standard library plus agl.core only. The shell owns the terminal; this module writes to `out` and asks through `input_fn`.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

from agl.app import recover
from agl.core import checkpoint, step_check, steps, task_report

PLAN_PROMPT = ("Split this task into 2 to 8 short steps, one per line, numbered 1. 2. 3.\n"
               "Reply with the numbered list only.\nTask: {task}\n")
CHUNK_SUMMARY_PROMPT = (
    "Summarize the concrete deliverables and file requirements in part {index} of {total} of a large task.\n"
    "Reply with at most 3 short bullet lines only.\nPart {index}:\n{chunk}\n"
)
PLAN_RESERVE = 1024
CHARS_PER_TOKEN = 3  # same as the relay: code and JSON run near 3 characters a token
TASK_REL_PATH = os.path.join(".agl", "task.md")
CHECK_PROMPT = step_check.CHECK_PROMPT
ACCEPT_QUESTION = "Accept this plan? [y/N] "
RETRY_QUESTION = "Retry, skip or stop? [r/s/q] "
PLAN_DROPPED = "Plan dropped. Nothing was written."
TOO_BIG = "This step does not fit the window. It was not sent."
NO_FILES = step_check.NO_FILES
NO_FILE_CHANGE = "No file was created or changed."
CHECK_TRIMMED = "Check prompt sent names only (file content did not fit the window)."
TEST_QUESTION = "Test command (empty skips it): "
MIN_STEPS, MAX_STEPS = 2, 8
_STEP_LINE = re.compile(r"^\s*\d+[.)]\s+(.+?)\s*$")


def parse_plan(reply: str) -> list[str]:
    """The step texts from a numbered reply, or [] unless 2 to 8 steps came back."""
    found = [m.group(1) for m in map(_STEP_LINE.match, reply.splitlines()) if m]
    return found if MIN_STEPS <= len(found) <= MAX_STEPS else []


def _file_news(created: list[str], changed: list[str]) -> str:
    """`a.html is new. b.py changed.` for the files a step touched, or "" when there are none."""
    parts = []
    if created:
        parts.append(f"{', '.join(created)} {'is' if len(created) == 1 else 'are'} new.")
    if changed:
        parts.append(f"{', '.join(changed)} changed.")
    return " ".join(parts)


@dataclass
class _Run:
    new_agent: Any
    read_ck: Any
    write_ck: Any
    snapshot: Any
    window: int
    system_tokens: int
    input_fn: Any
    out: Any
    now: Any
    checkpoint_path: str
    run_test: Any = None
    test_cmd: str = ""
    number: int = 0
    total: int = 0
    workspace: str = ""
    memory: Any = None  # memory(step) -> the workspace memory section, when --with-memory is on

    def say(self, line: str) -> None:
        self.out.write(line + "\n")

    def next_line(self, head: str) -> str:
        """`head`, plus where the run goes next when a step is still open."""
        pos = steps.position(self.read_ck())
        return head if pos is None else f"{head} Next is step {pos[0]}."


async def _ask(new_agent: Any, prompt: str, out: Any = None, notes: Any = None) -> str:
    """Send one prompt in a fresh chat and return the reply. Stream it to `out` when given."""
    async def turn(agent: Any, message: str) -> str:
        parts = []
        if out is not None:
            out.write("Agent > ")
        async for chunk in await agent.chat(message):
            parts.append(chunk)
            if out is not None:
                out.write(chunk)
        return "".join(parts)

    def say(attempt: int, limit: int) -> None:
        where = out or notes
        if where is not None:
            where.write(f"\n\033[2m  {recover.notice(attempt, limit)}\033[0m\n")

    async with recover.LiveAgent(new_agent) as agent:
        reply = await recover.send(agent, prompt, turn, environ=os.environ, say=say)
    if out is not None:
        out.write("\n")
    return reply


def _accepted(run: _Run) -> bool:
    try:
        answer = run.input_fn(ACCEPT_QUESTION)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def _tokens(text: str) -> int:
    """A careful token count for planning prompts (3 characters a token, like the relay), so chunks never overflow."""
    return len(text) // CHARS_PER_TOKEN


def _plan_budget_chars(window: int, system_tokens: int, template: str) -> int:
    """Maximum characters that fit inside `template` within `window` after system tokens and reply reserve."""
    overhead = system_tokens + _tokens(template) + PLAN_RESERVE
    room_tokens = max(256, window - overhead)
    return room_tokens * CHARS_PER_TOKEN


def _plan_fits(run: _Run, prompt: str) -> bool:
    return run.system_tokens + _tokens(prompt) + PLAN_RESERVE <= run.window


def _save_full_task(workspace: str, task: str) -> str:
    """Write the full task verbatim to `<workspace>/.agl/task.md` when `workspace` is set. Returns path or ""."""
    if not workspace:
        return ""
    ws_real = os.path.realpath(workspace)
    target = os.path.realpath(os.path.join(ws_real, TASK_REL_PATH))
    try:
        if os.path.commonpath([ws_real, target]) != ws_real:
            return ""
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(task)
    except OSError:
        return ""
    return target


def _fit_summary(parts: list[str], budget_chars: int, saved_path: str) -> str:
    """Combine chunk summaries so the result fits cleanly inside `budget_chars`."""
    header = (f"Full task ({saved_path}) is too large for one prompt; plan from these chunk summaries:\n"
              if saved_path else "Task is too large for one prompt; plan from these chunk summaries:\n")
    room = max(256, budget_chars - len(header))
    per_part = max(80, room // max(1, len(parts)))
    trimmed = [p.strip()[:per_part] for p in parts if p.strip()]
    body = "\n".join(trimmed)
    return (header + body)[:budget_chars]


async def _plan_prompt_for(run: _Run, task: str) -> tuple[str, str]:
    """Return `(plan_prompt, goal_note)`. Fits the task directly when possible; otherwise saves and chunks it."""
    direct = PLAN_PROMPT.format(task=task)
    if _plan_fits(run, direct):
        return direct, ""
    task_tokens = checkpoint.tokens(task)
    saved_path = _save_full_task(run.workspace, task)
    chunk_budget = _plan_budget_chars(run.window, run.system_tokens, CHUNK_SUMMARY_PROMPT.format(index=99, total=99, chunk=""))
    chunks = steps.chunk_text(task, chunk_budget)
    if saved_path:
        run.say(f"Task is about {task_tokens:,} tokens (window is {run.window:,}). "
                f"Saved full task to {saved_path} and planning from {len(chunks)} chunks.")
    else:
        run.say(f"Task is about {task_tokens:,} tokens (window is {run.window:,}). "
                f"Planning from {len(chunks)} chunks.")
    summaries = []
    for index, chunk in enumerate(chunks, 1):
        run.say(f"  Summarizing chunk {index} of {len(chunks)}...")
        prompt = CHUNK_SUMMARY_PROMPT.format(index=index, total=len(chunks), chunk=chunk)
        summaries.append(await _ask(run.new_agent, prompt, notes=run.out))
    plan_budget = _plan_budget_chars(run.window, run.system_tokens, PLAN_PROMPT.format(task=""))
    summary = _fit_summary(summaries, plan_budget, saved_path)
    goal_note = f"Full task saved at {TASK_REL_PATH} ({task_tokens:,} tokens)." if saved_path else ""
    return PLAN_PROMPT.format(task=summary), goal_note


async def _plan(run: _Run, task: str) -> bool:
    """Ask for a plan, show it, and save it only on a yes. False means declined, nothing written."""
    try:
        prompt, goal_note = await _plan_prompt_for(run, task)
        plan = parse_plan(await _ask(run.new_agent, prompt, notes=run.out))
    except KeyboardInterrupt:
        plan = []
        goal_note = ""
    if not plan:
        run.say(PLAN_DROPPED)
        return False
    for number, step in enumerate(plan, 1):
        run.say(f"  {number}. {step}")
    if not _accepted(run):
        run.say(PLAN_DROPPED)
        return False
    _ask_test(run)
    text = steps.with_plan(run.read_ck(), plan, run.now(), goal=goal_note or None)
    run.write_ck(text)
    run.say(f"Wrote {run.checkpoint_path} with {len(steps.open_steps(text))} open steps.")
    return True


def _read_workspace_contents(workspace: str, names: list[str]) -> dict[str, str]:
    """Read up to MAX_FILES created/changed files strictly inside `workspace`."""
    if not workspace or not names:
        return {}
    ws_real = os.path.realpath(workspace)
    contents: dict[str, str] = {}
    for name in names:
        if len(contents) >= step_check.MAX_FILES:
            break
        target = os.path.realpath(os.path.join(ws_real, name))
        try:
            inside = os.path.commonpath([ws_real, target]) == ws_real
        except ValueError:
            inside = False
        if not inside or not os.path.isfile(target):
            continue
        try:
            with open(target, encoding="utf-8", errors="replace") as fh:
                contents[name] = fh.read()
        except OSError:
            continue
    return contents


async def _check(run: _Run, step: str, before: dict, after: dict) -> tuple[bool, list[str], list[str], str]:
    """Check hard facts, then ask a fresh chat with file evidence. Returns (passed, created, changed, reason)."""
    created, changed = task_report.summarize(before, after)
    touched = created + changed
    evidence_names = list(dict.fromkeys(touched + [n for n in step_check.named_files(step) if n in after]))
    contents = _read_workspace_contents(run.workspace, evidence_names)
    reason = step_check.hard_fail_reason(step, created, changed, contents, existing=list(after))
    if reason is not None:
        return False, created, changed, reason
    prompt, trimmed = step_check.build_check_prompt(
        step, created, changed, contents, window=run.window, system_tokens=run.system_tokens
    )
    if trimmed:
        run.say(CHECK_TRIMMED)
    reply = await _ask(run.new_agent, prompt, notes=run.out)
    return step_check.parse_verdict(reply), created, changed, ""


async def _attempt(run: _Run, step: str) -> str:
    """Run one step once. Returns "ok", "failed" (check said no) or "too_big"."""
    prompt = steps.step_prompt(run.read_ck(), step, window=run.window,
                               system_tokens=run.system_tokens, workspace=run.workspace,
                               memory=run.memory(step) if run.memory else "")
    if prompt is None:
        run.say(TOO_BIG)
        return "too_big"
    before = run.snapshot()
    await _ask(run.new_agent, prompt, run.out)
    after = run.snapshot()
    passed, created, changed, reason = await _check(run, step, before, after)
    if not passed:
        nothing = not (created or changed)
        detail = reason or (NO_FILE_CHANGE if nothing else "")
        run.say("Check failed. " + detail if detail else "Check failed.")
        return "failed"
    if not _test_passed(run):
        return "failed"
    run.say(" ".join(line for line in ("Check passed.", _file_news(created, changed)) if line))
    run.write_ck(steps.mark_done(run.read_ck(), step, run.now()))
    run.say(run.next_line(f"Saved. Step {run.number} is done."))
    return "ok"


def _ask_test(run: _Run) -> None:
    """Ask once for the user's own test command. Kept for this run only, never written to a file."""
    if run.run_test is None:
        return
    try:
        run.test_cmd = run.input_fn(TEST_QUESTION).strip()
    except (EOFError, KeyboardInterrupt):
        run.test_cmd = ""


def _test_passed(run: _Run) -> bool:
    """Run the user's test command, when there is one. True when it exits 0 or there is none."""
    if not run.test_cmd:
        return True
    code, tail = run.run_test(run.test_cmd)
    if code == 0:
        return True
    run.say("Test timed out after 120 seconds." if code is None else f"Test failed (exit {code}).")
    for line in tail:
        run.say("  " + line)
    return False


def _retry_choice(run: _Run) -> str:
    try:
        return run.input_fn(RETRY_QUESTION).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return "q"


async def _run_step(run: _Run, step: str) -> str:
    """Run a step until it passes, is skipped, does not fit, or the user stops. Returns the outcome."""
    while True:
        run.say(f"--- step {run.number} of {run.total} ---")
        run.say(step)
        result = await _attempt(run, step)
        if result != "failed":
            return result
        choice = _retry_choice(run)
        if choice == "r":
            continue
        if choice == "s":
            run.write_ck(steps.mark_done(run.read_ck(), step, run.now(), skipped=True))
            run.say(run.next_line(f"Skipped step {run.number}."))
            return "ok"
        run.say(f"Stopped. Step {run.number} is still open.")
        return "stopped"


async def _drive(run: _Run) -> str:
    """Run open steps in order until none are left or one stops the run."""
    while True:
        pos = steps.position(run.read_ck())
        if pos is None:
            run.say(f"All {run.total} steps are done.")
            return "done"
        run.number, run.total = pos
        result = await _run_step(run, steps.open_steps(run.read_ck())[0])
        if result != "ok":
            return result


def _interrupted(number: int) -> str:
    head = f"Interrupted on step {number}."
    saved = [str(n) for n in range(1, number)]
    if not saved:
        return f"{head} Nothing is saved yet."
    if len(saved) == 1:
        return f"{head} Step 1 is saved."
    return f"{head} Steps {', '.join(saved[:-1])} and {saved[-1]} are saved."


async def run_steps(
    task: str,
    *,
    new_agent: Any,
    read_ck: Any,
    write_ck: Any,
    snapshot: Any,
    window: int,
    system_tokens: int,
    input_fn: Any,
    out: Any,
    now: Any,
    checkpoint_path: str,
    run_test: Any = None,
    workspace: str = "",
    memory: Any = None,
) -> str:
    """Plan if nothing is open, then run the open steps.

    Returns "done", "stopped", "declined" or "too_big". `run_test(cmd) -> (exit_code, last_lines)` runs the
    user's own test command after a passed check; exit_code None means it timed out.
    """
    run = _Run(new_agent, read_ck, write_ck, snapshot, window, system_tokens, input_fn, out, now,
               checkpoint_path, run_test, workspace=workspace, memory=memory)
    try:
        if steps.position(read_ck()) is None:
            if not await _plan(run, task):
                return "declined"
        else:
            _ask_test(run)
        return await _drive(run)
    except KeyboardInterrupt:
        run.out.write("\n")
        run.say(_interrupted(run.number))
        return "stopped"
