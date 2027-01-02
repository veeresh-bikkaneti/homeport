"""Homeport lifecycle, platform side: the state file, process checks, the detached start, the login item.

Everything that touches the disk, a process or the Startup folder lives here. The app layer gets this module
through a port (`AppPorts.homeport`) and the root launcher wires it, so tests pass fakes. Loopback only.
"""
import contextlib
import functools
import json
import os
import shutil
import signal
import stat
import sys
import webbrowser
from pathlib import Path

from agl.core.paths import is_under
from agl.platform import config, http, process, state

HOST = "127.0.0.1"
STATE_NAME = "homeport-state.json"
LOG_NAME = "homeport-start.log"  # a background Homeport's errors, rewritten on each start
LOW_SID = "S-1-16-4096"  # the Low mandatory level, as `whoami /groups` prints it
CANNOT_WRITE = "Homeport can't write {path} ({error}).{cause} Fix it in PowerShell: {fix}"
ROOT = Path(__file__).resolve().parents[2]
STILL_ACTIVE = 259  # GetExitCodeProcess answers this while a process runs
QUERY_LIMITED = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
# The per-user Startup folder is %APPDATA%\Microsoft\Windows\Start Menu\Programs\StartUp (FOLDERID_Startup,
# type PERUSER): https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid [High 1 primary, read Dec 2 2026]
# Windows starts what sits in a user's Startup folder at that user's logon, no admin rights needed:
# https://learn.microsoft.com/en-us/windows/win32/shell/csidl (CSIDL_STARTUP) [High 1 primary, read Dec 2 2026]
STARTUP_PARTS = ("Microsoft", "Windows", "Start Menu", "Programs", "Startup")
LOGIN_FILE = "homeport.cmd"
NOT_WINDOWS = "Start at login works on Windows only for now."
NO_APPDATA = "Windows did not say where this user's Startup folder is."
REINDEX_TIMEOUT_S = 600  # the reindex command gives a big project this long
SAVE_TIMEOUT_S = 60  # the stop path gives the memory index this long, then closes without it


def state_path(env=None, home=None):
    """homeport-state.json in the same data folder as the saved settings."""
    return state.ledger_path(home, env).parent / STATE_NAME


def read_state(path=None):
    """The state file as a dict, or None when it is missing, broken or not an object."""
    try:
        with open(path or state_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _past_read_only(target, action):
    """Run `action`. If the system refuses it, clear the read-only flag on `target` and try once more."""
    try:
        action()
    except PermissionError:
        with contextlib.suppress(OSError):
            os.chmod(target, os.stat(target).st_mode | stat.S_IWRITE)  # add write, keep the other bits
        action()


def start_log_path(env=None, home=None):
    return state_path(env, home).parent / "logs" / LOG_NAME


def low_integrity(run=None, is_windows=None):
    """True when this process runs at Windows' Low level, which can't write to the user's own folders."""
    if not (os.name == "nt" if is_windows is None else is_windows):
        return False
    try:
        got = (run or process.run)(["whoami", "/groups"], capture_output=True, text=True, timeout=10,
                                   creationflags=process.CREATE_NO_WINDOW)
    except Exception:  # no answer means we can't claim it
        return False
    return LOW_SID in (got.stdout or "")


def _ps(path):
    """A path as PowerShell takes it literally: nothing inside single quotes is run."""
    return "'" + str(path).replace("'", "''") + "'"


def cannot_start(path=None, low=None):
    """None when the data folder takes writes. Else one line: the path, the error and the PowerShell fix.
    run.py and the Homeport it starts use the same Python, so what fails here would fail there."""
    target = Path(path or start_log_path())
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "a", encoding="utf-8"):
            pass
    except OSError as exc:
        if (low or low_integrity)():
            # A file labelled Low starts as a Low process:
            # https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control
            cause = (" This Python runs at Low integrity. Cleanest: a fresh clone elsewhere from a normal "
                     "PowerShell, nothing to relabel. Relabelling instead trusts what is already in the folder.")
            # The repo goes Medium too, or Medium Python would run code a Low process can still edit.
            folders = [ROOT] if is_under(sys.prefix, ROOT) else [ROOT, sys.prefix]
            fix = "; ".join(f'icacls {_ps(folder)} /setintegritylevel "(OI)(CI)M" /T' for folder in folders)
        else:
            cause, fix = "", f'icacls {_ps(target.parent.parent)} /grant "${{env:USERNAME}}:(OI)(CI)F" /T'
        return CANNOT_WRITE.format(path=target, error=exc.strerror or exc, cause=cause, fix=fix)
    return None


def last_reason(path):
    """The last line the background Homeport wrote to its log, or "" when it wrote none."""
    lines = [line.strip() for line in (read_text(path) or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""


def write_state(values, path=None):
    """Write the whole file atomically. A refusal also goes to stderr, which a background start logs."""
    target = os.fspath(path or state_path())
    try:
        _replace_state(values, target)
    except OSError as err:
        if sys.stderr:
            sys.stderr.write(f"Homeport can't write its state file {target}: {err}\n")
        raise


def _replace_state(values, target):
    """A temp file beside the target, then os.replace."""
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(values, fh)
    try:
        _past_read_only(target, lambda: os.replace(tmp, target))
    except PermissionError as err:
        raise PermissionError(f"Cannot write {target}. Close the old Homeport with `python homeport.py stop`, "
                              "or delete that file.") from err


def merge_state(updates, path=None):
    """Add or change keys, keeping the rest. Starts a new file when there is none."""
    write_state(dict(read_state(path) or {}, **updates), path)


def delete_state(path=None):
    """Remove the state file. True when it is gone, False when the system will not let it go."""
    target = path or state_path()
    try:
        _past_read_only(target, lambda: os.remove(target))
    except FileNotFoundError:
        return True
    except PermissionError:
        return False
    return True


def _win_alive(pid):
    import ctypes
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(QUERY_LIMITED, False, pid)
    if not handle:
        return False
    try:
        code = ctypes.c_ulong()
        return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == STILL_ACTIVE
    finally:
        kernel.CloseHandle(handle)


def pid_alive(pid):
    """True when a process with this pid runs. Never signals it: on Windows os.kill would end the process."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        return _win_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def healthy(port, get_json=None):
    """True when Homeport answers {"status": "ok", "app": "homeport"} on its own /healthz."""
    if not isinstance(port, int) or isinstance(port, bool):
        return False
    try:
        data = (get_json or http.get_json)(f"http://{HOST}:{port}/healthz", timeout=1)
    except Exception:
        return False
    return isinstance(data, dict) and data.get("status") == "ok" and data.get("app") == "homeport"


def _windowless(exe):
    """pythonw.exe beside `exe` when it is there (the same Python, with no console window), else `exe`."""
    quiet = Path(exe).with_name("pythonw.exe")
    return str(quiet) if quiet.is_file() else str(exe)


def _detached(popen, cmd, env=None, is_windows=None, stderr=None):
    """Start cmd with no console and no tie to ours: Windows creation flags, or a new POSIX session."""
    kw = {"stdout": process.DEVNULL, "stderr": process.DEVNULL if stderr is None else stderr,
          "stdin": process.DEVNULL}
    if env is not None:
        kw["env"] = env
    if os.name == "nt" if is_windows is None else is_windows:
        # Windows ignores CREATE_NO_WINDOW while DETACHED_PROCESS is set:
        # https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags [High 1 primary, read Dec 3 2026]
        kw["creationflags"] = process.CREATE_NEW_PROCESS_GROUP | process.DETACHED_PROCESS | process.CREATE_NO_WINDOW
    else:
        kw["start_new_session"] = True
    return popen(cmd, **kw)


def spawn(args, popen=None, python=None, is_windows=None, log=None):
    """Start `homeport.py <args>` detached and return its pid. On Windows it runs under pythonw.exe if there is one."""
    is_windows = os.name == "nt" if is_windows is None else is_windows
    exe = python or sys.executable
    cmd = [_windowless(exe) if is_windows else exe, str(ROOT / "homeport.py"), *args]
    start = functools.partial(_detached, popen or process.popen, cmd, is_windows=is_windows)
    try:
        handle = open(log, "w", encoding="utf-8") if log else None
    except OSError:  # no log is better than no Homeport
        handle = None
    with handle or contextlib.nullcontext():
        return start(stderr=handle).pid


def start_ollama(context=None, popen=None, environ=None):
    """`ollama serve` on loopback, detached, and its pid. The context size goes in the child's environment only."""
    env = dict(os.environ if environ is None else environ, OLLAMA_HOST=config.LOOPBACK_OLLAMA_HOST)
    if context:
        env["OLLAMA_CONTEXT_LENGTH"] = str(context)
    return _detached(popen or process.popen, ["ollama", "serve"], env=env).pid


def start_pull(tag, popen=None):
    """`ollama pull <tag>`, detached and windowless. A download can run for hours, so nothing waits for it."""
    pid = _detached(popen or process.popen, ["ollama", "pull", tag]).pid
    state.record_setup("model", tag)
    return pid


def disk_gb(env=None, usage=None):
    """(free, total) GB on the disk Ollama keeps models on, or (None, None) when it cannot be read."""
    folder = Path((os.environ if env is None else env).get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    try:
        found = (usage or shutil.disk_usage)(folder)
    except OSError:
        return None, None
    return found.free / 1024 ** 3, found.total / 1024 ** 3


def read_text(path):
    """A file's text, or None when it cannot be read."""
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def stop_pid(pid, run=None, killpg=None, is_windows=None):
    """Stop one process and its children. Windows: taskkill /T /F. Elsewhere: SIGTERM to its process group
    (the group id is the pid because it started in its own session)."""
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return
    if os.name == "nt" if is_windows is None else is_windows:
        (run or process.run)(["taskkill", "/PID", str(pid), "/T", "/F"], stdout=process.DEVNULL, stderr=process.DEVNULL,
                             creationflags=process.CREATE_NO_WINDOW)
        return
    (killpg or os.killpg)(pid, signal.SIGTERM)


def post_run(saved, line, confirm, get_json=None):
    """One command sent to the running Homeport through its own loopback API, the same way the page sends it:
    the state file's token, the page's own Origin and the JSON type. The reply, or None when there is none."""
    port, token = saved.get("page_port"), saved.get("token")
    if not isinstance(port, int) or not isinstance(token, str):
        return None
    headers = {"Content-Type": "application/json", "Origin": f"http://{HOST}:{port}", "X-Homeport-Token": token}
    body = json.dumps({"line": line, "confirm": confirm}).encode("utf-8")
    try:
        reply = (get_json or http.get_json)(f"http://{HOST}:{port}/api/run", timeout=5, headers=headers, data=body)
    except Exception:
        return None
    return reply if isinstance(reply, dict) else None


def page_url(saved, get_json=None):
    """The address to open in a browser: the running page plus a single-use code in the fragment, which
    a browser never sends to a server. The bare address when no code can be had."""
    port, token = saved.get("page_port"), saved.get("token")
    base = f"http://{HOST}:{port}"
    if not isinstance(token, str):
        return base
    headers = {"Content-Type": "application/json", "Origin": base, "X-Homeport-Token": token}
    try:
        reply = (get_json or http.get_json)(f"{base}/api/code", timeout=5, headers=headers, data=b"{}")
        return f"{base}/#code={reply['code']}"
    except Exception:
        return base


def request_stop(saved, get_json=None, line="stop"):
    """Ask the running Homeport to stop. True when it answered."""
    return "msg" in (post_run(saved, line, True, get_json) or {})


def request_cut(saved, get_json=None):
    """The same request, without waiting for an answer being written."""
    return request_stop(saved, get_json, "stop now")


def index_memory(project, *, timeout, keep_vectors=False, run=None, python=None, is_windows=None):
    """`memory.py [--project P] index` as a quiet child. True when it ends cleanly; a child still running after
    `timeout` seconds is killed by the runner, which raises. `keep_vectors` leaves unchanged files alone."""
    is_windows = os.name == "nt" if is_windows is None else is_windows
    exe = python or sys.executable
    cmd = [_windowless(exe) if is_windows else exe, str(ROOT / "memory.py")]
    cmd += (["--project", str(project)] if project else []) + ["index"] + (["--keep-vectors"] if keep_vectors else [])
    kw = {"stdin": process.DEVNULL, "stdout": process.DEVNULL, "stderr": process.DEVNULL, "timeout": timeout}
    if is_windows:
        kw["creationflags"] = process.CREATE_NO_WINDOW
    return (run or process.run)(cmd, **kw).returncode == 0


def signal_stop(pid, kill=None):
    """The fallback when the loopback call fails. CTRL_BREAK_EVENT reaches only a child started with
    CREATE_NEW_PROCESS_GROUP; elsewhere SIGTERM."""
    sig = getattr(signal, "CTRL_BREAK_EVENT", signal.SIGTERM)
    (kill or os.kill)(pid, sig)


def stop_running(wait_seconds=10, sleep=None, clock=None):
    """Best effort stop for uninstall: ask the running Homeport, then stop it by pid if it stays up. It waits
    for the process to exit, because a Homeport still exiting holds its log open and the log would stay."""
    import time
    sleep, clock = sleep or time.sleep, clock or time.monotonic
    try:
        saved = read_state()
        pid = saved.get("pid") if saved else None
        if saved and not request_stop(saved, line="stop uninstall") and pid and pid_alive(pid):
            stop_pid(pid)
        deadline = clock() + wait_seconds
        while pid and pid_alive(pid) and clock() < deadline:
            sleep(0.25)
    except Exception:
        pass  # a stopped-or-absent server is the goal either way


def open_browser(url, opener=None):
    (opener or webbrowser.open)(url)


def open_file(path, is_windows=None):
    """Open a local page in the default browser: the shell on Windows, a file:// address elsewhere."""
    if (os.name == "nt") if is_windows is None else is_windows:
        os.startfile(path)  # the shell picks the default app for .html
    else:
        webbrowser.open(Path(path).as_uri())


def _startup_dir(env, is_windows):
    if not is_windows:
        return None, NOT_WINDOWS
    appdata = (env or {}).get("APPDATA")
    return (Path(appdata).joinpath(*STARTUP_PARTS), None) if appdata else (None, NO_APPDATA)


def login_state(env=None, is_windows=None):
    """{"available", "on", "reason"} for the start-at-login toggle: on means our one .cmd is in the Startup folder."""
    folder, why = _startup_dir(os.environ if env is None else env, os.name == "nt" if is_windows is None else is_windows)
    if folder is None:
        return {"available": False, "on": False, "reason": why}
    return {"available": True, "on": (folder / LOGIN_FILE).is_file(), "reason": None}


def login_entry(env=None, is_windows=None):
    """The path of our Startup entry when it exists, else None."""
    env = os.environ if env is None else env
    is_windows = os.name == "nt" if is_windows is None else is_windows
    if not login_state(env, is_windows)["on"]:
        return None
    return str(_startup_dir(env, is_windows)[0] / LOGIN_FILE)


def login_set(on, env=None, is_windows=None, python=None):
    """Write or remove our one .cmd, then report login_state(). Nothing else in the folder is touched."""
    env = os.environ if env is None else env
    is_windows = os.name == "nt" if is_windows is None else is_windows
    folder, _why = _startup_dir(env, is_windows)
    if folder is None:
        return login_state(env, is_windows)
    target = folder / LOGIN_FILE
    if on:
        exe = _windowless(python or sys.executable)
        folder.mkdir(parents=True, exist_ok=True)
        target.write_text("@echo off\nrem Written by Homeport. Turn it off on the Homeport page, or delete this file.\n"
                          f'start "" /min "{exe}" "{ROOT / "homeport.py"}" --background\n',
                          encoding="utf-8", newline="\r\n")
    else:
        with contextlib.suppress(FileNotFoundError):
            target.unlink()
    return login_state(env, is_windows)
