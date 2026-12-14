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
import sys

from agl.core.paths import is_link, is_under, remove_tree

STATE_NAMES = ("venv", ".env", "logs", ".claim_cache.sqlite", ".antigravity_upgrade_state.json")
# The names the platform writers use in the data folder. app cannot import platform, so a test
# pins these to the writers' constants.
DATA_FILE_NAMES = ("ledger.jsonl", "homeport-requests.jsonl", "homeport.json")
# The two folders userdata.data_dir() picks by default under home. Only these get the folder cleanup.
DEFAULT_FOLDER_NAMES = (".homeport", ".antigravity-local")
# Folders Homeport writes inside its data folder. A custom HOMEPORT_HOME keeps them.
DATA_SUBFOLDER_NAMES = ("personas", "cache")

MANUAL_LINES = (
    "When you are ready, these last bits are yours to remove by hand:",
    "  The repo folder itself:  rmdir /s /q homeport   (Windows)   or   rm -rf ~/homeport   (macOS / Linux)",
    "  The shared agent home:   rmdir /s /q %USERPROFILE%\\.claude-local   or   rm -rf ~/.claude-local",
    "  A pulled model:          ollama list   (to see the names), then   ollama rm <name>   for each one you no longer want",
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


def _home(home):
    return home if home is not None else os.path.expanduser("~")


def is_default_data_folder(data_dir, home=None):
    """True when data_dir is ~/.homeport or ~/.antigravity-local under home (the defaults, never a custom path)."""
    folder = os.path.normcase(os.path.abspath(str(data_dir)))
    return any(folder == os.path.normcase(os.path.abspath(os.path.join(_home(home), name)))
               for name in DEFAULT_FOLDER_NAMES)


def _data_mode(project_dir, data):
    """'none' (inside the project, holding it, or a link: never a target), 'whole' (inside the repo) or 'files'."""
    root = os.path.abspath(str(project_dir))
    workspace = os.path.join(root, "workspace")
    if is_under(root, data) or is_under(workspace, data) or is_link(data):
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


def _repo_caches(project_dir):
    """Every __pycache__ folder in the repo. workspace/ (the user's work), venv/ (listed on its own), .git
    and node_modules are never walked, and a link is never followed."""
    root = os.path.abspath(str(project_dir))
    found = []
    for folder, dirs, _files in os.walk(root):
        keep = []
        for name in dirs:
            path = os.path.join(folder, name)
            if name == "__pycache__":
                found.append(path)
            elif name in (".git", "node_modules") or (folder == root and name in ("workspace", "venv")):
                continue
            elif not is_link(path):
                keep.append(name)
        dirs[:] = keep
    return found


def uninstall_targets(project_dir, data_dir=None, home=None):
    """The paths uninstall removes, in display order. workspace/ is never in this list."""
    targets = [os.path.join(str(project_dir), name) for name in STATE_NAMES]
    targets.extend(_repo_caches(project_dir))
    if data_dir:
        data = str(data_dir)
        mode = _data_mode(project_dir, data)
        if mode == "whole":
            targets.append(data)
        elif mode == "files":
            targets.extend(os.path.join(data, name) for name in DATA_FILE_NAMES)
            if is_default_data_folder(data, home):
                targets.extend(os.path.join(data, name) for name in DATA_SUBFOLDER_NAMES)
    return targets


def _remove(path):
    """Remove one target without following a link. A failure is left for the leftover check to report."""
    try:
        remove_tree(path)
    except OSError:
        pass


def _default_folder_in_play(project_dir, data_dir, home):
    return bool(data_dir) and _data_mode(project_dir, str(data_dir)) == "files" \
        and is_default_data_folder(data_dir, home)


def _tidy_default_folder(data, out):
    """Remove the default data folder once it is empty. Anything Homeport did not make stays."""
    try:
        left = sorted(os.listdir(data))
    except OSError:
        return  # already gone, or not a folder
    if left:
        out(f"Kept in {data}: {', '.join(left)} (the folder goes only when it is empty)")
        return
    try:
        os.rmdir(data)
    except OSError:
        out(f"Could not remove the empty data folder {data}; remove it by hand.")


def _later_paths(project_dir, targets, after_exit, windows):
    """On Windows, the venv and __pycache__ folders in the repo wait until this process exits. Empty
    anywhere else, or when the caller gave no way to start the cleaner."""
    windows = sys.platform == "win32" if windows is None else windows
    if not (windows and after_exit is not None):
        return []
    return [path for path in targets
            if os.path.basename(path) in ("venv", "__pycache__") and is_under(path, project_dir)]


def _hand_off(after_exit, project_dir, later, out):
    """Start the cleaner for the deferred paths. Returns the paths it could not start for, so they are
    reported as leftovers."""
    try:
        after_exit(project_dir, later)
    except OSError:
        out("Could not start the background cleaner, so the paths below stay until you remove them.")
        return list(later)
    out("The venv and __pycache__ folders go when this window closes: a background cleaner with no window")
    out("waits for this program to exit, then retries for up to 60 seconds.")
    return []


def _preview(out, project_dir, data_dir, targets, home, later=()):
    out("Homeport uninstall: here is exactly what will be removed:")
    for path in targets:
        note = "  (after this program exits, by a background cleaner with no window)" if path in later else ""
        out(f"  {path}{note}")
    if later:
        out("  Windows locks the files a running program uses, so the venv and __pycache__ folders wait.")
    if _default_folder_in_play(project_dir, data_dir, home):
        out(f"  Then the data folder {data_dir} itself, but only if nothing else is left in it.")
        out("  Files Homeport did not make in that folder stay.")
    elif data_dir and _data_mode(project_dir, str(data_dir)) == "files":
        out(f"  Kept: the data folder {data_dir} (a custom HOMEPORT_HOME: only its known files go, "
            "and its personas and cache folders stay)")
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
                  stop_server=None, remove_startup=None, home=None, after_exit=None, windows=None):
    """Preview, confirm (unless yes), then remove. Returns 0 when done, 1 when the user said no or refused.

    after_exit(project_dir, paths) starts the detached cleaner for the Windows venv and __pycache__
    folders; windows defaults to this platform. Nothing is removed before the confirmation."""
    problem = data_problem(data_dir, home) if data_dir else None
    if problem:
        out(f"Homeport uninstall refused: {problem}")
        out("Nothing was removed. Point HOMEPORT_HOME at Homeport's own folder and run it again.")
        return 1
    targets = uninstall_targets(project_dir, data_dir, home=home)
    later = _later_paths(project_dir, targets, after_exit, windows)
    _preview(out, project_dir, data_dir, targets, home, later)
    if not yes and not _confirmed(input_fn, out):
        return 1
    if stop_server is not None:
        stop_server()
    if remove_startup is not None:
        remove_startup()
    for path in targets:
        if path not in later:
            _remove(path)
    if _default_folder_in_play(project_dir, data_dir, home):
        _tidy_default_folder(str(data_dir), out)
    stuck = _hand_off(after_exit, project_dir, later, out) if later else []
    leftovers = [path for path in targets
                 if path not in later and (os.path.exists(path) or os.path.islink(path))] + stuck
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
