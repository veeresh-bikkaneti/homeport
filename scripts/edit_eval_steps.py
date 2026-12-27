"""The /steps arms of the edit eval: drive Homeport's coding shell through /steps, answering by question text.

S and S2/CK2 stop at the first question about a failed step, R1 retries each failed step once, SKIP skips it.
Every check's verdict goes to checks.jsonl, next to the task file.

Answering by text, not from a queue: a dropped plan never turns a leftover "y" into a chat message.
"""
import builtins
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agl.app import step_runner  # noqa: E402
from agl.core import step_check  # noqa: E402

SHELL_PROMPT = "CodeAgent [You]"


def recorder(log):
    """Wrap the two step_check calls so each check leaves one line. Returns the current step, as a dict."""
    current = {"step": ""}
    hard, verdict = step_check.hard_fail_reason, step_check.parse_verdict

    def write(**row):
        with log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"step": current["step"], **row}) + "\n")

    def hard_fail_reason(step, *args, **kwargs):
        current["step"] = step
        reason = hard(step, *args, **kwargs)
        if reason is not None:
            write(passed=False, hard=reason)
        return reason

    def parse_verdict(reply):
        passed = verdict(reply)
        write(passed=passed, reply=reply[:200])
        return passed

    step_check.hard_fail_reason, step_check.parse_verdict = hard_fail_reason, parse_verdict
    return current


def answerer(task, out=print, arm="S", current=None):
    """An input() stand-in: the task once, yes to the plan, no test command, then exit."""
    replies = {step_runner.ACCEPT_QUESTION: "y", step_runner.TEST_QUESTION: ""}
    sent, retried = [], set()

    def on_failed_step():
        if arm == "SKIP":
            return "s"
        step = (current or {}).get("step", "")
        if arm == "R1" and step not in retried:
            retried.add(step)
            return "r"
        return "q"

    def answer(prompt=""):
        if prompt.startswith(SHELL_PROMPT):
            reply = "exit" if sent else "/steps " + task
            sent.append(True)
        elif prompt == step_runner.RETRY_QUESTION:
            reply = on_failed_step()
        else:
            reply = replies.get(prompt, "n")
        out(f"[eval] {prompt!r} -> {reply[:6]!r}")
        return reply

    return answer


def main(argv):
    """argv: the arm, the task file, then code_agent.py's own arguments."""
    import code_agent  # noqa: PLC0415  needs the SDK, which the tests do not

    arm, task_file = argv[0], Path(argv[1])
    current = recorder(task_file.with_name("checks.jsonl"))
    builtins.input = answerer(task_file.read_text(encoding="utf-8"), arm=arm, current=current)
    sys.argv = ["code_agent.py", *argv[2:]]
    code_agent.main()


if __name__ == "__main__":
    main(sys.argv[1:])
