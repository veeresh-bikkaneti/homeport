"""Which tool calls the coding agent may run without asking.

By default every shell command waits for a [y/N] answer. Only --autonomous
or AGL_AUTONOMOUS=1 lets the agent run every tool without asking.
"""

import os

from agl.app import scripted_input, step_shell
from agl.core import file_uri

# The SDK's file tools, split by whether a call with no path at all is still harmless.
FILE_TOOLS = ("view_file", "create_file", "edit_file")
BROWSE_TOOLS = ("list_directory", "search_directory", "find_file")
PATH_ARGUMENTS = ("path", "file_path", "directory_path", "TargetFile", "output_path", "AbsolutePath",
                  "DirectoryPath", "SearchPath", "SearchDirectory")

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


def terminal_asker(input_fn=None, out=print):
    """An SDK ask_user handler: show the command, read y or n. Closed input means no.

    With no input_fn the answer is read at call time: the --script file in a scripted run, else input() as it is then."""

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
            answer = (input_fn or scripted_input.chat_input())("Run it? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            return False
        return answer.strip().lower() in ("y", "yes")

    return ask


def _inside(path, roots):
    """True when `path`, with links, junctions and .. resolved, lands in one of `roots`. Relative paths start at
    the first root, as the agent's do."""
    if isinstance(path, str) and path.startswith("file:"):
        path = file_uri.local_path(path)
    if not isinstance(path, str) or path.startswith("~") or "://" in path:
        return False
    real = os.path.normcase(os.path.realpath(os.path.join(roots[0], path)))
    for root in roots:
        top = os.path.normcase(os.path.realpath(root))
        if real == top or real.startswith(os.path.join(top, "")):
            return True
    return False


def escapes(roots, need_path):
    """A policy predicate: does this tool call reach outside `roots`? With `need_path`, a call whose path we
    cannot read counts as outside."""

    def check(args):
        paths = [value for key, value in (args or {}).items() if key in PATH_ARGUMENTS and value]
        if not paths:
            return need_path
        return not all(_inside(path, roots) for path in paths)

    return check


def confinement(policy, roots):
    """Deny rules that keep the file tools in `roots`. The SDK leaves its own workspace_only rule to its native
    layer, so the path is checked here as well."""
    reason = "Outside the workspace. File tools only reach the workspace folder."
    rules = list(policy.workspace_only(roots))
    rules.append(policy.deny("run_workflow", name="no_workflows", reason="Workflows run scripts without asking."))
    for tools, need_path in ((FILE_TOOLS, True), (BROWSE_TOOLS, False)):
        rules += [policy.deny(tool, when=escapes(roots, need_path), name=f"workspace_{tool}", reason=reason)
                  for tool in tools]
    return rules


def policies_for(policy, environ, *, flag=False, ask=None, warn=None):
    """The policy list for one agent config. `policy` is the SDK's policy module."""
    if is_autonomous(environ, flag):
        if warn:
            warn(WARNING)
        return [policy.allow_all()]
    return policy.confirm_run_command(ask or terminal_asker())
