"""Subprocess and registry access for the agent setup scripts (Phase 6c).

Every subprocess/shutil attribute is looked up at call time (inside the function body), like
agl/platform/process.py, so tests that patch `subprocess` keep hitting. `import winreg` stays inside
registry_env so a patched sys.modules['winreg'] is picked up, and the platform string arrives as an
argument read from the caller's own `sys` at call time.
"""

import json
import os
import shlex
import shutil
import subprocess
import threading
from pathlib import Path

from agl.core import flags, handoff as core_handoff
from agl.core.agent_config import AgentSetupError, agent_command
from agl.platform import http
from agl.platform.setup_record import record_setup  # noqa: F401  (setup writes go through this port)


def which(name):
    """The file a bare program name runs, or None. A hit from shutil.which is trusted only when it is an absolute
    path outside the current folder (on Windows shutil tries PATHEXT names only, never a bare `pi`). Anything else
    goes to _on_path: a relative PATH entry or "" means "the folder you are in", and a project folder must never
    supply a program we run."""
    hit = shutil.which(name)
    if hit and _rooted(hit) and os.path.dirname(hit) != os.curdir:
        return hit
    return _on_path(name)


def _rooted(path):
    """True for a path that does not depend on the current folder: absolute, or rooted at a separator."""
    return os.path.isabs(path) or path[:1] in ("/", "\\")


def _on_path(name):
    """Folder by folder through the absolute PATH entries, the PATHEXT extensions in order, so npm's pi.cmd is
    found and the bash shim `pi` beside it is not. Where the OS has no PATHEXT (Linux, macOS), the bare name."""
    exts = [e for e in os.environ.get("PATHEXT", "").split(";") if e] or [""]
    names = _candidates(name, exts)
    folders = [f for f in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(f)]
    paths = (os.path.join(folder, n) for folder in folders for n in names)
    return next((p for p in paths if os.path.isfile(p) and os.access(p, os.X_OK)), None)


def _candidates(name, exts):
    """A name that already ends in a PATHEXT extension is tried as it is; a bare name gets each extension."""
    if any(e and name.lower().endswith(e.lower()) for e in exts):
        return [name]
    return [name + e for e in exts]


def call(cmd, **kwargs):
    return subprocess.call(cmd, **kwargs)


def run(cmd, **kwargs):
    return subprocess.run(cmd, **kwargs)


def node_version():
    try:
        return subprocess.check_output(["node", "--version"], text=True, timeout=10).strip()
    except Exception:
        return ""


def npm_version():
    try:
        npm = which("npm") or "npm"
        return subprocess.check_output([npm, "--version"], text=True, timeout=10).strip()
    except Exception:
        return ""


def cmdline(argv, platform):
    return subprocess.list2cmdline(argv) if platform == "win32" else shlex.join(argv)


def claude_install_argv(platform):
    if platform == "win32":
        return ["powershell", "-NoProfile", "-Command", "irm https://claude.ai/install.ps1 | iex"]
    return ["bash", "-c", "curl -fsSL https://claude.ai/install.sh | bash"]


def ensure_claude(which_fn, input_fn, call_fn, out, platform):
    shown = ("irm https://claude.ai/install.ps1 | iex" if platform == "win32"
             else "curl -fsSL https://claude.ai/install.sh | bash")
    out(f"       claude is not installed. To install it yourself (Anthropic's official script): {shown}")
    if flags.offline(os.environ):
        out("       Offline: nothing was installed. Run the command above when you are online, then run this again.")
        raise AgentSetupError("claude is not installed (offline mode).")
    try:
        answer = input_fn("       Install it now with that script? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        out("       Not installing. Run the command above yourself, then run this again.")
        raise AgentSetupError("claude is not installed.")
    if call_fn(claude_install_argv(platform)) != 0:
        raise AgentSetupError("The Claude Code install script failed. Run the command above in a terminal to see why.")
    found = which_fn("claude")
    if not found:
        out("       Installed, but 'claude' is not on your PATH yet. Open a new terminal, then run this again.")
        raise AgentSetupError("claude was installed but is not on PATH.")
    return found


def launch(name, model, workspace, call_fn=None, which_fn=None, env=None, prompt=None, argv=None):
    """Start the agent as a child process in `workspace` and return its exit code.
    `env` (Claude Code) is a full child environment; `argv(exe)` replaces the default command (resume)."""
    call_fn = call_fn or subprocess.call
    which_fn = which_fn or which
    exe = which_fn(name)
    if not exe:  # a bare name would let the system go looking, maybe in the project folder
        raise AgentSetupError(f"{name} was not found on PATH, so nothing was started.")
    command = argv(exe) if argv else agent_command(name, model, exe, prompt=prompt)
    return call_fn(command, cwd=workspace, env=http.loopback_no_proxy(os.environ if env is None else env))


def git(args, repo, run_fn=None):
    run_fn = run_fn or subprocess.run
    try:
        r = run_fn(["git"] + args, cwd=str(repo), capture_output=True, text=True, timeout=30)
        return (r.stdout or "").rstrip() or "(none)"  # rstrip only: status columns start with a space
    except Exception as e:
        return f"(git unavailable: {e.__class__.__name__})"


def repo_root(cwd, run_fn=None):
    run_fn = run_fn or subprocess.run
    try:
        r = run_fn(["git", "rev-parse", "--show-toplevel"], cwd=str(cwd), capture_output=True, text=True, timeout=30)
        top = (r.stdout or "").strip()
        if r.returncode == 0 and top:
            return Path(top)
    except Exception:
        pass
    return Path(cwd)


def find_handoff(workspace, run_fn=None):
    """The HANDOFF.md written for this workspace (absolute path) or None. It sits at the repo root git reports."""
    return core_handoff.find_handoff(workspace, repo_root(workspace, run_fn), is_file=lambda p: p.is_file())


def is_tracked(repo, run_fn=None):
    """True when git already tracks HANDOFF.md in this project (`git ls-files --error-unmatch` succeeds).
    If git cannot be run we cannot tell, so say no and let ensure_ignored warn."""
    run_fn = run_fn or subprocess.run
    try:
        return run_fn(["git", "ls-files", "--error-unmatch", "HANDOFF.md"], cwd=str(repo), capture_output=True,
                      text=True, timeout=30).returncode == 0
    except Exception:
        return False


STDIN_WAIT = 3.0
STDIN_MAX = 1_000_000


def read_hook_stdin(stdin, wait=None):
    """transcript_path and cwd from a hook's JSON on stdin. Nothing if stdin is a terminal, not JSON, or does not
    deliver (and close) within `wait` seconds: a hook always sends its JSON and closes, so a pipe that stays open
    is somebody's pipeline, and we must not hang on it."""
    try:
        if stdin is None or stdin.isatty():
            return {}
    except (ValueError, OSError):
        return {}
    box = {}

    def pull():
        try:
            box["text"] = stdin.read(STDIN_MAX)
        except (ValueError, OSError):
            box["text"] = ""

    t = threading.Thread(target=pull, daemon=True)
    t.start()
    t.join(STDIN_WAIT if wait is None else wait)
    if t.is_alive():
        return {}
    try:
        data = json.loads(box.get("text") or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def ensure_ignored(repo, git_run=None, out=print):
    """Make sure git will not pick HANDOFF.md up. If the project does not already ignore it, add it to
    .git/info/exclude (a local file that is never committed) and say so. Returns where it is ignored, or None."""
    run_fn = git_run or run
    try:
        if run_fn(["git", "check-ignore", "-q", "HANDOFF.md"], cwd=str(repo), capture_output=True, text=True,
                  timeout=30).returncode == 0:
            return "your .gitignore"
        raw = (run_fn(["git", "rev-parse", "--git-path", "info/exclude"], cwd=str(repo), capture_output=True,
                      text=True, timeout=30).stdout or "").strip()
        if not raw:
            raise OSError("not a git repository")
        path = Path(raw) if Path(raw).is_absolute() else Path(repo) / raw
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        prefix = run_fn(["git", "rev-parse", "--show-prefix"], cwd=str(repo), capture_output=True, text=True,
                        timeout=30)
        line = "/" + ((prefix.stdout or "").strip() if prefix.returncode == 0 else "") + "HANDOFF.md*"
        if line not in existing.splitlines():
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(("" if existing.endswith("\n") or not existing else "\n") + line + "\n")
        out(f"Added {line} to {path}, so git ignores it in this project (a local file, never committed).")
        return str(path)
    except Exception as e:
        out(f"WARNING: could not make sure git ignores HANDOFF.md ({e.__class__.__name__}: {e}). It can hold "
            "secrets from the transcript, so add it to this project's .gitignore before you commit.")
        return None


def registry_env(scope, platform, machine_env_key):
    """Variable NAMES in a Windows environment hive ('User' or 'Machine'). Empty elsewhere."""
    if platform != "win32":
        return []
    try:
        import winreg
        hive, sub = ((winreg.HKEY_CURRENT_USER, "Environment") if scope == "User"
                     else (winreg.HKEY_LOCAL_MACHINE, machine_env_key))
        names = []
        with winreg.OpenKey(hive, sub) as key:
            i = 0
            while True:
                try:
                    names.append(winreg.EnumValue(key, i)[0])
                except OSError:
                    break
                i += 1
        return names
    except Exception:
        return []
