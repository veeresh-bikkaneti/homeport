"""Clean uninstall use case: remove Homeport's own runtime state, keep the user's work.

Only Homeport's own files go: the venv, the .env copy, logs, the claim cache, the upgrade
state file, and Homeport's own files inside the per-user data folder (plus, through injected
callables, the running server and the Windows Startup entry). A data folder inside the repo is
Homeport's install tree and goes whole. A data folder outside the repo may hold anything, so
only the files Homeport writes go and the folder stays. workspace/ is never a target: it holds
the user's projects. Things Homeport did not create (the repo folder itself, other tools' files,
pulled models) are listed as exact manual commands instead of being deleted here.
"""
import os
import re
import shutil

from agl.core.paths import is_under

STATE_NAMES = ("venv", ".env", "logs", ".claim_cache.sqlite", ".antigravity_upgrade_state.json")
# The names the platform writers use in the data folder. app cannot import platform, so a test
# pins these to the writers' constants.
DATA_FILE_NAMES = ("ledger.jsonl", "homeport-requests.jsonl", "homeport.json")

MANUAL_LINES = (
    "When you are ready, these last bits are yours to remove by hand:",
    "  The repo folder itself:  rmdir /s /q homeport   (Windows)   or   rm -rf ~/homeport   (macOS / Linux)",
    "  The shared agent home:   rmdir /s /q %USERPROFILE%\\.claude-local   or   rm -rf ~/.claude-local",
    "  A pulled model, per tag: ollama rm qwen2.5-coder:14b",
    "  A global npm package:    npm uninstall -g <package-name>",
)


def _is_drive_or_fs_root(path):
    text = str(path).replace("\\", "/").rstrip("/")
    if text == "" or re.fullmatch(r"[A-Za-z]:", text) is not None:
        return True
    return re.fullmatch(r"//[^/]+(/[^/]+)?", text) is not None  # a network share root, \\server\share


def data_problem(data_dir, home=None):
    """Why this data folder must never be touched, or None. Plain string checks, any OS."""
    home = home if home is not None else os.path.expanduser("~")
    data = str(data_dir)
    if _is_drive_or_fs_root(data):
        return f"{data} is a drive or filesystem root."
    if is_under(home, data):
        if is_under(data, home):
            return f"{data} is your home folder."
        return f"{data} contains your home folder."
    return None


def _data_mode(project_dir, data):
    """'none' (inside the project or holding it: never a target), 'whole' (inside the repo) or 'files'."""
    root = os.path.abspath(str(project_dir))
    workspace = os.path.join(root, "workspace")
    if is_under(root, data) or is_under(workspace, data):
        return "none"
    if is_under(data, root) and _holds_only_homeport_files(data):
        return "whole"
    return "files"


def _holds_only_homeport_files(folder):
    """True when nothing else lives in the folder. A folder that does not exist has nothing to lose; one
    that exists but cannot be listed is treated as holding other files."""
    try:
        return set(os.listdir(folder)) <= set(DATA_FILE_NAMES)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def uninstall_targets(project_dir, data_dir=None):
    """The paths uninstall removes, in display order. workspace/ is never in this list."""
    targets = [os.path.join(str(project_dir), name) for name in STATE_NAMES]
    if data_dir:
        data = str(data_dir)
        mode = _data_mode(project_dir, data)
        if mode == "whole":
            targets.append(data)
        elif mode == "files":
            targets.extend(os.path.join(data, name) for name in DATA_FILE_NAMES)
    return targets


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.exists(path) or os.path.islink(path):
        os.remove(path)


def _preview(out, project_dir, data_dir, targets):
    out("Homeport uninstall: here is exactly what will be removed:")
    for path in targets:
        out(f"  {path}")
    if data_dir and _data_mode(project_dir, str(data_dir)) == "files":
        out(f"  Kept: the data folder {data_dir} (it may hold files "
            "Homeport did not make, so only Homeport's own files inside it go)")
    out(f"  Kept, always: {os.path.join(str(project_dir), 'workspace')} (your project files stay put)")


def _confirmed(input_fn, out):
    try:
        answer = input_fn("Remove the files above? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        return True
    out("Nothing was removed. Run it again whenever you are ready.")
    return False


def run_uninstall(*, project_dir, data_dir=None, yes=False, input_fn=input, out=print,
                  stop_server=None, remove_startup=None, home=None):
    """Preview, confirm (unless yes), then remove. Returns 0 when done, 1 when the user said no or refused."""
    problem = data_problem(data_dir, home) if data_dir else None
    if problem:
        out(f"Homeport uninstall refused: {problem}")
        out("Nothing was removed. Point HOMEPORT_HOME at Homeport's own folder and run it again.")
        return 1
    targets = uninstall_targets(project_dir, data_dir)
    _preview(out, project_dir, data_dir, targets)
    if not yes and not _confirmed(input_fn, out):
        return 1
    if stop_server is not None:
        stop_server()
    if remove_startup is not None:
        remove_startup()
    for path in targets:
        _remove(path)
    leftovers = [path for path in targets if os.path.exists(path) or os.path.islink(path)]
    if leftovers:
        out("Some of Homeport's own files could not be removed (a running program was holding them).")
        out("Close this terminal and any running Homeport, then remove these by hand:")
        for path in leftovers:
            out(f"  {path}")
    else:
        out("Homeport's own files are gone. Your workspace/ folder was kept.")
    for line in MANUAL_LINES:
        out(line)
    return 0
