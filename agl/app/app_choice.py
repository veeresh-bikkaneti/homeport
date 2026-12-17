"""Which coding app setup lands in, when run.bat, run.ps1 or run.sh starts with no --agent.

The first setup run that can ask shows the apps and saves the answer in .env as HOMEPORT_CODING_APP, so later runs
go straight to it. A run with --agent uses that app and saves nothing. A run that cannot ask (--yes, or no terminal)
uses the saved app, or Homeport's own shell. The app installs afterwards through agent_install, under the
launcher's setup record, so uninstall removes what this choice installed.
"""

CHOICE_KEY = "HOMEPORT_CODING_APP"
CHOICES = (
    ("shell", "Homeport's own shell (nothing to install)"),
    ("pi", "pi (needs Node 22.19 or newer)"),
    ("opencode", "opencode"),
    ("codex", "codex"),
    ("claude", "Claude Code"),
)
NAMES = tuple(name for name, _ in CHOICES)


def chosen_app(flag, saved, interactive, *, input_fn=None, out=print, save=None):
    """The app to land in. flag is --agent (None when not given), saved is the .env value (or None)."""
    if flag:
        return flag
    saved = saved.strip().lower() if isinstance(saved, str) else ""
    if saved in NAMES:
        return saved
    if not interactive:
        return "shell"
    name = ask(input_fn or input, out)
    if save is not None:
        save(CHOICE_KEY, name)
    out(f"  Saved as {CHOICE_KEY}={name} in .env. Delete that line to be asked again.")
    return name


def ask(input_fn, out):
    """Show the list and read one answer: a number or a name. Enter, or anything off the list, is the shell."""
    out("\n  Which coding app should Homeport set up for you?")
    for number, (_, label) in enumerate(CHOICES, 1):
        out(f"    {number}. {label}")
    try:
        answer = input_fn(f"  Pick 1-{len(CHOICES)} [Enter = 1]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.isdigit() and 1 <= int(answer) <= len(CHOICES):
        return CHOICES[int(answer) - 1][0]
    if answer in NAMES:
        return answer
    if answer:
        out(f"  '{answer}' is not on the list, so Homeport's own shell it is.")
    return "shell"
