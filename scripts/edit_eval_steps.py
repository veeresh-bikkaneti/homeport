"""Arm S of the edit eval: drive Homeport's coding shell through /steps, answering each question by its text.

Answering by text, not from a queue: a dropped plan never turns a leftover "y" into a chat message.
"""
import builtins
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agl.app import step_runner  # noqa: E402

SHELL_PROMPT = "CodeAgent [You]"


def answerer(task, out=print):
    """An input() stand-in: the task once, yes to the plan, no test command, no retries, then exit."""
    replies = {step_runner.ACCEPT_QUESTION: "y", step_runner.TEST_QUESTION: "", step_runner.RETRY_QUESTION: "q"}
    sent = []

    def answer(prompt=""):
        if prompt.startswith(SHELL_PROMPT):
            reply = "exit" if sent else "/steps " + task
            sent.append(True)
        else:
            reply = replies.get(prompt, "n")
        out(f"[eval] {prompt!r} -> {reply[:6]!r}")
        return reply

    return answer


def main(argv):
    """argv: the task file, then code_agent.py's own arguments."""
    import code_agent  # noqa: PLC0415  needs the SDK, which the tests do not

    builtins.input = answerer(Path(argv[0]).read_text(encoding="utf-8"))
    sys.argv = ["code_agent.py", *argv[1:]]
    code_agent.main()


if __name__ == "__main__":
    main(sys.argv[1:])
