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

from agl.app import uninstall_extras as extras
from agl.core.paths import clear_repo, is_link, is_under, remove_tree, workspace_has_work

STATE_NAMES = ("venv", ".env", "logs", ".claim_cache.sqlite", ".antigravity_upgrade_state.json")
# The names the platform writers use in the data folder. app cannot import platform, so a test
# pins these to the writers' constants.
DATA_FILE_NAMES = ("ledger.jsonl", "homeport-requests.jsonl", "homeport.json")
# The setup record (agl/platform/setup_record.py). Read before anything is removed, then removed with the rest.
RECORD_FILE_NAMES = ("setup-record.jsonl",)
# Homeport's background-start files in the data folder (agl/platform/homeport_life.py STATE_NAME, logs/).
LIFE_FILE_NAMES = ("homeport-state.json",)
# The two folders userdata.data_dir() picks by default under home. Only these get the folder cleanup.
DEFAULT_FOLDER_NAMES = (".homeport", ".antigravity-local")
# The agent SDK's own files (agl/app/agent_state.py FOLDER). Homeport made it, so it goes from a custom folder too.
AGENT_STATE_NAMES = ("agent-state",)
# Folders Homeport writes inside its data folder. A custom HOMEPORT_HOME keeps them.
DATA_SUBFOLDER_NAMES = ("personas", "cache", "logs")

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
        return set(os.listdir(folder)) <= set(DATA_FILE_NAMES + RECORD_FILE_NAMES + LIFE_FILE_NAMES
                           + AGENT_STATE_NAMES)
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


def uninstall_targets(project_dir, data_dir=None, home=None, owns_data=False):
    """The paths uninstall removes, in display order. workspace/ is never in this list."""
    targets = [os.path.join(str(project_dir), name) for name in STATE_NAMES]
    targets.extend(_repo_caches(project_dir))
    if data_dir:
        data = str(data_dir)
        mode = _data_mode(project_dir, data)
        if mode == "whole":
            targets.append(data)
        elif mode == "files":
            targets.extend(os.path.join(data, name) for name in DATA_FILE_NAMES + RECORD_FILE_NAMES + LIFE_FILE_NAMES
                           + AGENT_STATE_NAMES)
            if owns_data or is_default_data_folder(data, home):
                targets.extend(os.path.join(data, name) for name in DATA_SUBFOLDER_NAMES)
    return targets


def _remove(path):
    """Remove one target without following a link. A failure is left for the leftover check to report."""
    try:
        remove_tree(path)
    except OSError:
        pass


def _default_folder_in_play(project_dir, data_dir, home, owns_data=False):
    return bool(data_dir) and _data_mode(project_dir, str(data_dir)) == "files" \
        and (owns_data or is_default_data_folder(data_dir, home))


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


def _hand_off(after_exit, project_dir, later, out, clear_root=False):
    """Start the cleaner for the deferred paths (and the repo folder with clear_root). Returns the paths it
    could not start for, so they are reported as leftovers."""
    try:
        if clear_root:
            after_exit(project_dir, later, clear_root=True)
        else:
            after_exit(project_dir, later)
    except OSError:
        out("Could not start the background cleaner, so the paths below stay until you remove them.")
        return list(later)
    out("The venv and __pycache__ folders go when this window closes: a background cleaner with no window")
    out("waits for this program to exit, then retries for up to 60 seconds.")
    if clear_root:
        out("The repo folder goes with them. If an empty folder is left (a terminal was still inside it),")
        out("leave that folder in the terminal (cd ..) and remove it: rmdir <folder name>")
        if workspace_has_work(project_dir):  # never print a command that would delete the kept workspace
            out(f"Your workspace folder stays, so {project_dir} stays around it. If anything besides workspace")
            out("is still in that folder after a minute, remove those items by hand and keep workspace.")
        else:
            out(f'If more than an empty folder is still there after a minute, remove it by hand: rmdir /s /q "{project_dir}"')
    return []


def _preview(out, project_dir, data_dir, targets, home, later=(), owns_data=False):
    out("Homeport uninstall: here is exactly what will be removed:")
    for path in targets:
        note = "  (after this program exits, by a background cleaner with no window)" if path in later else ""
        out(f"  {path}{note}")
    if later:
        out("  Windows locks the files a running program uses, so the venv and __pycache__ folders wait.")
    if _default_folder_in_play(project_dir, data_dir, home, owns_data=owns_data):
        out(f"  Then the data folder {data_dir} itself, but only if nothing else is left in it.")
        out("  Files Homeport did not make in that folder stay.")
    elif data_dir and _data_mode(project_dir, str(data_dir)) == "files":
        out(f"  Kept: the data folder {data_dir} (a custom HOMEPORT_HOME: only its known files go, "
            "and its personas and cache folders stay)")
    out(f"  Kept, always: your files in {os.path.join(str(project_dir), 'workspace')} (the setup demo's own page goes"
        " if you have not changed it; a workspace with none of your files goes with the repo folder)")


def _confirmed(input_fn, out):
    try:
        answer = input_fn("Remove the files above? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        return True
    out("Nothing was removed. Run it again whenever you are ready.")
    return False


class _Extras:
    """What the injected system adds: the setup record's plan and whether the repo folder goes too."""

    def __init__(self, system, project_dir, data_dir, home):
        self.system = system
        record = system.read_record(data_dir)
        self.legacy = record is None
        tags = system.ollama_tags() if self.legacy else ()
        self.plan = extras.plan(record, home=_home(home), project_dir=str(project_dir), tags=tags, data_dir=data_dir)
        self.clear_repo = not system.has_local_work(project_dir)
        self.login = getattr(system, "startup_entry", lambda: None)()

    def preview(self, out, project_dir):
        if self.login:
            out(f"  Start at login entry: {self.login}")
        for line in extras.preview_lines(self.plan):
            out(line)
        if self.clear_repo:
            out(f"  The repo folder {project_dir} itself (git shows no unsaved or unpushed work),"
                " except workspace/ when it holds your files")
        elif self.system.is_git_checkout(project_dir):
            out(f"  Kept: the repo folder {project_dir} (git shows changes that are not committed or not pushed)")
        else:
            out(f"  Kept: the repo folder {project_dir} (it is not a git clone, for example a zip download, so Homeport"
                " can't tell whether it holds your files. Copy what you need, then delete it yourself.)")

    def manual(self, out, project_dir):
        if self.legacy:
            out("No setup record was found, so these may be left. Either this install is older than the record,"
                " or another copy of Homeport that shares this data folder already ran its uninstall:")
            for line in MANUAL_LINES[1:] + tuple(extras.manual_lines(self.plan)):
                out(line)
            return
        lines = extras.manual_lines(self.plan)
        if not self.clear_repo:
            lines.insert(0, MANUAL_LINES[1])
        if lines:
            out("These are yours to remove by hand:")
            for line in lines:
                out(line)


def _defaults(system, stop_server, remove_startup, after_exit):
    if system is None:
        return stop_server, remove_startup, after_exit
    return (stop_server or system.stop_server, remove_startup or system.remove_startup,
            after_exit or system.after_exit)


def _is_windows(windows):
    return sys.platform == "win32" if windows is None else windows


def _finish_repo(more, project_dir, deferred, out):
    """Remove the repo folder now, unless the Windows cleaner does it after this program exits."""
    if more is None or not more.clear_repo or deferred:
        return
    left = clear_repo(str(project_dir))
    if left:
        out("Could not remove from the repo folder (remove by hand): " + ", ".join(left))


def _report(out, targets, later, stuck, more, project_dir):
    leftovers = [path for path in targets
                 if path not in later and (os.path.exists(path) or os.path.islink(path))] + stuck
    if leftovers:
        out("Some of Homeport's own files could not be removed (a running program was holding them).")
        out("Close this terminal and any running Homeport, then remove these by hand:")
        for path in leftovers:
            out(f"  {path}")
    else:
        gone = more is not None and more.clear_repo and not workspace_has_work(project_dir)
        kept = "" if gone else " Your workspace/ folder was kept."
        if later:
            out("Homeport's other files are gone." + kept)
            out("These are still here. A background cleaner removes them after this program exits:")
            for path in later:
                out(f"  {path}")
            out("If another program is using one (a terminal, an editor or antivirus), it stays after 60 seconds.")
            out("Close that program, then remove it by hand.")
        else:
            out("Homeport's own files are gone." + kept)
    if more is None:
        for line in MANUAL_LINES:
            out(line)
    else:
        more.manual(out, project_dir)


def run_uninstall(*, project_dir, data_dir=None, yes=False, input_fn=input, out=print,
                  stop_server=None, remove_startup=None, home=None, after_exit=None, windows=None,
                  system=None):
    """Preview, confirm (unless yes), then remove. Returns 0 when done, 1 when the user said no or refused.

    after_exit(project_dir, paths) starts the detached cleaner for the Windows venv and __pycache__
    folders; windows defaults to this platform. system (agl/platform/uninstall_ops.py) adds what setup
    recorded outside the repo, and the repo folder itself. Nothing is removed before the confirmation."""
    problem = data_problem(data_dir, home) if data_dir else None
    if problem:
        out(f"Homeport uninstall refused: {problem}")
        out("Nothing was removed. Point HOMEPORT_HOME at Homeport's own folder and run it again.")
        return 1
    stop_server, remove_startup, after_exit = _defaults(system, stop_server, remove_startup, after_exit)
    more = _Extras(system, project_dir, data_dir, home) if system is not None else None
    owns_data = bool(more is not None and more.plan.get("owns_data_dir"))
    targets = uninstall_targets(project_dir, data_dir, home=home, owns_data=owns_data)
    later = _later_paths(project_dir, targets, after_exit, windows)
    _preview(out, project_dir, data_dir, targets, home, later, owns_data=owns_data)
    if more is not None:
        more.preview(out, project_dir)
    if not yes and not _confirmed(input_fn, out):
        return 1
    for step in (stop_server, remove_startup):
        if step is not None:
            step()
    if more is not None:
        extras.apply(more.plan, system, out)
    for path in targets:
        if path not in later:
            _remove(path)
    if _default_folder_in_play(project_dir, data_dir, home, owns_data=owns_data):
        _tidy_default_folder(str(data_dir), out)
    clear = more is not None and more.clear_repo
    deferred = bool(later) or (clear and after_exit is not None and _is_windows(windows))
    stuck = _hand_off(after_exit, project_dir, later, out, clear) if deferred else []
    _report(out, targets, later, stuck, more, project_dir)
    _finish_repo(more, project_dir, deferred and not stuck, out)
    return 0
