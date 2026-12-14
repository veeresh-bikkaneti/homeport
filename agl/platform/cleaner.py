"""Windows only: remove the venv, __pycache__ and the repo folder after the uninstall process has exited.

Windows keeps the files of a running python.exe locked, so the uninstall cannot delete its own venv
while it runs. after_exit starts a detached cleaner with the base interpreter and no window.
The cleaner waits for the uninstall's PID to exit, then retries each path for up to 60 seconds.
It only touches paths inside the repo root it was given, and it never follows a link. With clear_root it
then removes the repo folder itself (agl.core.paths.clear_repo: workspace/ stays when it holds the user's work).
It starts in the folder above the repo, so its own working folder never holds the repo open.
"""
import os
import subprocess
import sys
import time

from agl.core.paths import clear_repo, is_under, remove_tree

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
RETRY_SECONDS = 60
_SYNCHRONIZE = 0x00100000
_INFINITE = 0xFFFFFFFF
CLEAR_ROOT = "--clear-root"
# -I: isolated mode, so nothing from the repo or the user's site folders is imported by accident.
# -B: write no __pycache__ while importing the cleaner, so it leaves none behind.
_CODE = ("import sys; sys.path.insert(0, sys.argv[1]); "
         "from agl.platform import cleaner; sys.exit(cleaner.main(sys.argv[1:]))")


def _inside(root, paths):
    """The paths strictly inside root. The root itself and anything outside it are dropped."""
    top = os.path.normcase(os.path.abspath(root))
    return [p for p in paths
            if is_under(p, root) and os.path.normcase(os.path.abspath(p)) != top]


def after_exit(root, paths, pid=None, clear_root=False):
    """Start the detached cleaner for the paths inside root, then return at once. Returns None when
    nothing qualifies. pid defaults to this process, the one the cleaner waits for."""
    root = os.path.abspath(root)
    inside = _inside(root, paths)
    if not inside and not clear_root:
        return None
    base = getattr(sys, "_base_executable", sys.executable)
    flag = [CLEAR_ROOT] if clear_root else []
    argv = [base, "-I", "-B", "-c", _CODE, root, str(os.getpid() if pid is None else pid), *flag, *inside]
    return subprocess.Popen(argv, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                            cwd=os.path.dirname(root))


def _wait_for_exit(pid):
    """Block until the process with this PID exits. A PID that is already gone returns at once."""
    if os.name != "nt":
        return
    import ctypes  # Windows only: the kernel32 wait for a process handle

    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(_SYNCHRONIZE, False, pid)
    if handle:
        kernel.WaitForSingleObject(handle, _INFINITE)
        kernel.CloseHandle(handle)


def _try_remove(path):
    """One removal attempt. True once the path is gone."""
    try:
        remove_tree(path)
    except OSError:
        pass
    return not os.path.lexists(path)


def main(argv):
    """The cleaner's entry point, run as `base -I -c ...`. argv is [root, pid, *paths]. Returns 0 when
    every path is gone, 1 when some were still locked after the retry window."""
    root, pid, rest = argv[0], int(argv[1]), argv[2:]
    clear_root = bool(rest) and rest[0] == CLEAR_ROOT
    paths = rest[1:] if clear_root else rest
    _wait_for_exit(pid)
    pending = _inside(root, paths)
    deadline = time.monotonic() + RETRY_SECONDS
    while True:
        pending = [p for p in pending if not _try_remove(p)]
        if not pending and not (clear_root and clear_repo(root)):
            return 0
        if time.monotonic() >= deadline:
            return 1
        time.sleep(1)
