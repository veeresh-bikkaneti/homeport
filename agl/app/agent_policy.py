"""Which tool calls the coding agent may run without asking.

By default every shell command waits for a [y/N] answer. Only --autonomous
or AGL_AUTONOMOUS=1 lets the agent run every tool without asking.
"""

from agl.app import step_shell

AUTONOMOUS_ENV = "AGL_AUTONOMOUS"
WARNING = "Autonomous mode: the agent runs shell commands without asking."
_shown = False


def is_autonomous(environ, flag=False):
    return bool(flag) or environ.get(AUTONOMOUS_ENV, "") == "1"


def announce(text, out=print):
    """Print the autonomous warning the first time in this run; a config is built more than once."""
    global _shown
    if not _shown:
        _shown = True
        out(text)


def reset_warning():
    global _shown
    _shown = False


def terminal_asker(input_fn=input, out=print):
    """An SDK ask_user handler: show the command, read y or n. Closed input means no."""

    def ask(tool_call, reason=""):
        command = (tool_call.args or {}).get("CommandLine", "")
        # The model wrote this text. Strip control codes so it cannot repaint what you are approving,
        # and quote every line so a fake "Run it? [y/N]" inside the command cannot pass for the real one.
        shown = step_shell.plain_text(str(command), keep_newlines=True)
        out("\nThe agent wants to run a shell command:")
        for line in shown.split("\n"):
            out(f"  | {line}")
        if shown != str(command):
            out(f"  ! The command also holds control characters, hidden above. As written: {ascii(str(command))}")
        try:
            answer = input_fn("Run it? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            return False
        return answer.strip().lower() in ("y", "yes")

    return ask


def policies_for(policy, environ, *, flag=False, ask=None, warn=None):
    """The policy list for one agent config. `policy` is the SDK's policy module."""
    if is_autonomous(environ, flag):
        if warn:
            warn(WARNING)
        return [policy.allow_all()]
    return policy.confirm_run_command(ask or terminal_asker())
