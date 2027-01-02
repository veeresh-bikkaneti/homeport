"""Which tool calls the coding agent may run without asking.

By default every shell command waits for a [y/N] answer. Only --autonomous
or AGL_AUTONOMOUS=1 lets the agent run every tool without asking.
"""

import os
import re

from agl.app import scripted_input, step_shell, turn_gate
from agl.core import paths

# The SDK's file tools, split by whether a call with no path at all is still harmless.
FILE_TOOLS = ("view_file", "create_file", "edit_file")
BROWSE_TOOLS = ("list_directory", "search_directory", "find_file")
PATH_ARGUMENTS = ("path", "file_path", "directory_path", "TargetFile", "output_path", "AbsolutePath",
                  "DirectoryPath", "SearchPath", "SearchDirectory")

# Names the model gives the file text instead of CodeContent, the only one write_to_file reads (#316 T11, T12).
MISNAMED_TEXT = ("Content", "content", "text", "ReplacementContent")
MISNAMED_REASON = ("Nothing was written. write_to_file reads the file text only from the argument CodeContent, so this "
                   "call would have left an empty file. Call write_to_file again with the whole file text in CodeContent.")
EMPTY_REASON = ("Nothing was written. This call has no file text and the file already has content. Call write_to_file "
                "again with the whole new file text in the argument CodeContent.")

_VIEW_PREFIX = re.compile(r"\d+: ")
PREFIX_REASON = ('Nothing was changed. Every line of TargetContent starts with a line number such as "12: ". The file '
                 "viewer adds those; they are not in the file. Send the same edit without them.")

AUTONOMOUS_ENV = "AGL_AUTONOMOUS"
WARNING = ("Autonomous mode: the agent runs shell commands without asking. They can read and change anything your "
           "account can, outside the project folder too.")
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


def _resolved(path, roots):
    """The file a tool argument names: `file://` URLs unwrapped, relative paths anchored at `roots[0]`. None for
    an empty or `~` home path."""
    plain = paths.from_file_url(path)
    if not plain or plain.startswith("~"):
        return None
    return os.path.join(roots[0], plain)


def _inside(path, roots):
    """True when `path`, with links, junctions and .. resolved, lands in one of `roots`.

    Differs from bare `paths.is_real_under` because tool arguments may be `file://` URLs,
    `~` home paths must be rejected, and relative paths anchor at `roots[0]`.
    """
    candidate = _resolved(path, roots)
    if candidate is None:
        return False
    return any(paths.is_real_under(candidate, root) for root in roots)


def escapes(roots, need_path):
    """A policy predicate: does this tool call reach outside `roots`? With `need_path`, a call whose path we
    cannot read counts as outside."""

    def check(args):
        paths = [value for key, value in (args or {}).items() if key in PATH_ARGUMENTS and value]
        if not paths:
            return need_path
        return not all(_inside(path, roots) for path in paths)

    return check


def _target(args, roots):
    """The first file the call's path arguments name, or None."""
    for key in PATH_ARGUMENTS:
        if args.get(key):
            return _resolved(args[key], roots)
    return None


def text_misnamed(args):
    """A write whose file text sits under a name the SDK ignores. It writes an empty file and reports success."""
    args = args or {}
    return not args.get("CodeContent") and any(args.get(name) for name in MISNAMED_TEXT)


def would_empty(roots):
    """A policy predicate: a write with no file text, aimed at a file that has some."""

    def check(args):
        args = args or {}
        blank = not str(args.get("CodeContent") or "").strip()
        target = _target(args, roots) if blank and not text_misnamed(args) else None
        return bool(target) and os.path.isfile(target) and os.path.getsize(target) > 0

    return check


def copied_line_numbers(roots):
    """A policy predicate: an edit whose target text is the viewer's output, "12: code" on every line, and is not
    in the file as written."""

    def check(args):
        args = args or {}
        wanted = str(args.get("TargetContent") or "")
        if not wanted or not all(_VIEW_PREFIX.match(line) for line in wanted.splitlines()):
            return False
        target = _target(args, roots)
        try:
            with open(target, encoding="utf-8", errors="replace") as handle:
                return wanted.replace("\r\n", "\n") not in handle.read()
        except (OSError, TypeError):
            return False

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
    return rules + write_guards(policy, roots)


def write_guards(policy, roots):
    """Deny rules for calls that would lose the user's text, and for every write in a turn whose request names
    nothing to work on (turn_gate). The call is refused and explained, never rewritten."""
    unasked = turn_gate.unanchored(roots)
    asks = [policy.deny(tool, when=unasked, name=f"ask_first_{tool}", reason=turn_gate.REASON)
            for tool in ("create_file", "edit_file")]
    return [policy.deny("create_file", when=text_misnamed, name="write_text_misnamed", reason=MISNAMED_REASON),
            policy.deny("create_file", when=would_empty(roots), name="write_would_empty", reason=EMPTY_REASON),
            policy.deny("edit_file", when=copied_line_numbers(roots), name="edit_line_numbers", reason=PREFIX_REASON),
            *asks]


def policies_for(policy, environ, *, flag=False, ask=None, warn=None):
    """The policy list for one agent config. `policy` is the SDK's policy module."""
    if is_autonomous(environ, flag):
        if warn:
            warn(WARNING)
        return [policy.allow_all()]
    return policy.confirm_run_command(ask or terminal_asker())
