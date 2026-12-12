"""Which tool calls the coding agent may run without asking.

By default every shell command waits for a [y/N] answer. Only --autonomous
or AGL_AUTONOMOUS=1 lets the agent run every tool without asking.
"""

AUTONOMOUS_ENV = "AGL_AUTONOMOUS"
WARNING = "Autonomous mode: the agent runs shell commands without asking."


def is_autonomous(environ, flag=False):
    return bool(flag) or environ.get(AUTONOMOUS_ENV, "") == "1"


def terminal_asker(input_fn=input, out=print):
    """An SDK ask_user handler: show the command, read y or n. Closed input means no."""

    def ask(tool_call, reason=""):
        command = (tool_call.args or {}).get("CommandLine", "")
        out(f"\nThe agent wants to run a shell command:\n  {command}")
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
