"""Everything uninstall does to the machine, in one injected namespace (agl.app.uninstall gets it as `system`).

The app layer decides what goes; this module only runs the commands and touches the disk. Each command is an
argument list, has a timeout, opens no window, and reports success as True or False instead of raising.
"""
import os
import re
import shutil

from agl.core.paths import remove_tree
from agl.platform import cleaner, homeport_life, process, userdata
from agl.platform.setup_record import read_record  # noqa: F401  (part of this namespace)

TIMEOUT = 600
OLLAMA_WINGET_ID = "Ollama.Ollama"
after_exit = cleaner.after_exit
stop_server = homeport_life.stop_running
startup_entry = homeport_life.login_entry


def remove_startup():
    return homeport_life.login_set(False)


def _run(argv, timeout=TIMEOUT):
    try:
        done = process.run(argv, capture_output=True, text=True, timeout=timeout,
                           creationflags=process.CREATE_NO_WINDOW)
    except (OSError, process.TimeoutExpired, ValueError):
        return None
    return done


def _ok(argv, timeout=TIMEOUT):
    done = _run(argv, timeout)
    return done is not None and done.returncode == 0


def ollama_tags():
    """The model names `ollama list` shows, or [] when Ollama is not there."""
    exe = shutil.which("ollama")
    done = _run([exe, "list"], 60) if exe else None
    if done is None or done.returncode != 0:
        return []
    rows = (done.stdout or "").splitlines()[1:]
    return [row.split()[0] for row in rows if row.strip()]


def ollama_rm(tag):
    exe = shutil.which("ollama")
    return bool(exe) and _ok([exe, "rm", tag])


def npm_uninstall(pkg):
    exe = shutil.which("npm")
    return bool(exe) and _ok([exe, "uninstall", "-g", pkg])


def winget_uninstall(package_id):
    exe = shutil.which("winget")
    # --source winget: a failing Microsoft Store source makes winget stop and ask which source to use.
    return bool(exe) and _ok([exe, "uninstall", "-e", "--id", package_id, "--silent", "--source", "winget",
                              "--accept-source-agreements", "--disable-interactivity"])


def restore_config(target, backup):
    """Put the backup back over the file Homeport changed, then drop the backup. True when done."""
    try:
        shutil.copy2(backup, target)
        os.remove(backup)
    except OSError:
        return False
    return True


def remove_path(path):
    try:
        remove_tree(path)
    except OSError:
        return False
    return not os.path.lexists(path)


def restore_env(name, old_value=None):
    """Put a user-scope environment variable back to its old value, or delete it when old_value is None."""
    return userdata.restore_user_env(name, old_value)


def is_git_checkout(project_dir):
    """True when the folder has a .git entry: a folder in a clone, a file in a linked worktree. A zip download has none."""
    return os.path.lexists(os.path.join(str(project_dir), ".git"))


def has_local_work(project_dir):
    """True when the repo holds work of the user's that is not on GitHub: changed or new files git does not ignore, commits not
    pushed, or no upstream branch to compare with. A folder that is not a git clone (a zip download) cannot
    be checked, so it counts as holding work. When git cannot answer, True: keeping a folder is the safe mistake."""
    root = str(project_dir)
    if not os.path.isdir(os.path.join(root, ".git")):
        return True
    git = shutil.which("git")
    if not git:
        return True
    status = _run([git, "-C", root, "status", "--porcelain"], 60)
    ahead = _run([git, "-C", root, "rev-list", "--count", "@{u}..HEAD"], 60)
    if status is None or ahead is None or status.returncode != 0 or ahead.returncode != 0:
        return True
    return bool(status.stdout.strip()) or not re.fullmatch(r"0\s*", ahead.stdout or "")
