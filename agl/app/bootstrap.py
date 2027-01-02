"""Environment bootstrap use case (Phase 6e): check venv and bootstrap if needed.

agl.app must NOT import agl.platform or subprocess!
All system collaborators (process, stage, paths) are injected through `ports`.
"""
import os
import platform
import sys
import tempfile
import shutil

from agl.app import app_choice, scripted_input
from agl.core import deps_lock
from agl.core import flags
from agl.core.flags import HEADER_FLAG
from agl.core.paths import is_under


def is_in_venv():
    return sys.prefix != sys.base_prefix


def _check_mark(ports):
    """A check when the terminal can show one, [x] when plain or NO_COLOR is set."""
    banner = getattr(ports, "_banner", None)
    plain = banner.is_plain() if banner is not None else bool(os.environ.get("NO_COLOR"))
    return "[x]" if plain else "\u2713"


def _blocked_roots(ports):
    """The Windows system roots a clone must never live in, from the environment the ports carry."""
    # os.environ on Windows stores names upper-cased, so look the keys up in upper case
    env = {key.upper(): value for key, value in ports.environ_copy().items()}
    roots = [env.get("WINDIR") or env.get("SYSTEMROOT") or r"C:\Windows",
             env.get("PROGRAMFILES"), env.get("PROGRAMFILES(X86)")]
    return [root for root in roots if root]


def in_system_folder(project_dir, *, ports):
    """True on Windows when project_dir sits under a system root, where nothing may be created."""
    return ports.IS_WIN and any(is_under(project_dir, root) for root in _blocked_roots(ports))


def check_safe_install_dir(project_dir, *, ports, out=print):
    """Refuse to set up inside a Windows system folder (System32, Program Files and friends).

    Those folders need Admin rights, so the venv create fails or half works and the first run
    dies in a confusing place. Returns True when the folder is fine; exits 1 after printing
    the friendly fix when it is not. Off Windows this always returns True.
    """
    if not in_system_folder(project_dir, ports=ports):
        return True
    out(f"  This folder is inside a Windows system folder: {project_dir}")
    out("  Homeport cannot set up there (it needs Admin rights, and Windows protects those folders).")
    out("  Please clone it into your own folder instead, in a normal (non-Admin) terminal:")
    out("    Command Prompt:  cd /d %USERPROFILE%")
    out("    PowerShell:      cd $HOME")
    out("    Then:            git clone https://github.com/veeresh-bikkaneti/homeport.git")
    sys.exit(1)


def default_data_dir(project_dir):
    """Default data folder on the same drive as the clone (e.g. D:\\homeport-data)."""
    drive, _rest = os.path.splitdrive(os.path.abspath(str(project_dir)))
    return os.path.join(drive + os.sep, "homeport-data") if drive else os.path.join(os.path.expanduser("~"), ".homeport")


def _env_has_data_dir(env):
    upper = {k.upper(): (v or "").strip() for k, v in env.items()}
    return bool(upper.get("HOMEPORT_HOME") or upper.get("ANTIGRAVITY_LOCAL_HOME"))


def _prompt_data_dir(default, *, args, input_fn, out):
    """Ask once where data and models go; --yes and --answers keep the default and say so."""
    out("  Where should Homeport keep its data and Ollama models?")
    if getattr(args, "yes", False):
        out(f"  --yes: using default {default}.")
        return default
    if getattr(args, "answers", None) is not None:
        out(f"  --answers: using default {default}.")
        return default
    if input_fn is input and not getattr(sys.stdin, "isatty", lambda: False)():
        out(f"  Using default {default}.")
        return default
    try:
        typed = input_fn(f"  [Enter keeps {default}] > ").strip()
    except (EOFError, KeyboardInterrupt):
        typed = ""
    return typed or default


def models_folder_free(ports, which=None):
    """(free, reason). Free when pointing OLLAMA_MODELS at a new folder can't hide models the user already has:
    Ollama answers and lists none, or Ollama isn't installed yet (Homeport installs it later in setup)."""
    which = which or shutil.which
    ollama = getattr(ports, "ollama", None)
    if ollama is None:
        return False, "Homeport can't check Ollama here"
    if ollama.check_service():
        count = len({name.split("/")[-1] for name in ollama.installed_models()})
        if count:
            return False, f"Ollama already has {count} model(s) in its folder, and moving it would hide them"
        return True, ""
    if which("ollama"):
        return False, "Ollama is installed but not running, so Homeport can't see whether it has models"
    return True, ""


def choose_data_dir(*, project_dir, ports, out=print, input_fn=input, args=None):
    """On the first Windows setup run without HOMEPORT_HOME, ask once where data and models go.

    Sets HOMEPORT_HOME and OLLAMA_MODELS at user scope (no admin rights) and records them plus the
    created data folder so uninstall puts everything back. Never restarts Ollama.
    """
    state = getattr(ports, "state", None)
    if not ports.IS_WIN or state is None or not hasattr(state, "set_user_env"):
        return None
    if _env_has_data_dir(ports.environ_copy()):
        return None
    read_record = getattr(state, "read_record", None)
    if read_record is not None and read_record() is not None:
        return None
    default = default_data_dir(project_dir)
    chosen = _prompt_data_dir(default, args=args, input_fn=input_fn, out=out)
    from agl.app.uninstall import data_problem
    problem = data_problem(chosen)
    if problem:
        out(f"  Cannot use {chosen}: {problem} Keeping the default location.")
        return None
    models_dir = os.path.join(chosen, "models")
    move_models, why_not = models_folder_free(ports)
    new_models_dir = not os.path.isdir(models_dir) or not os.listdir(models_dir)  # ours to remove later
    had_home, old_home = state.set_user_env("HOMEPORT_HOME", chosen)
    os.environ["HOMEPORT_HOME"] = chosen
    if move_models:
        had_models, old_models = state.set_user_env("OLLAMA_MODELS", models_dir)
        os.environ["OLLAMA_MODELS"] = models_dir
    try:
        os.makedirs(chosen, exist_ok=True)
    except OSError:
        pass
    getattr(state, "start_record", lambda: None)()
    rec = getattr(state, "record_setup", lambda *a, **k: None)
    rec("folder", chosen)
    rec("env", "HOMEPORT_HOME", backup=old_home if had_home else None)
    out(f"  Set HOMEPORT_HOME={chosen} (user scope, no admin rights).")
    if move_models:
        rec("env", "OLLAMA_MODELS", backup=old_models if had_models else None)
        if new_models_dir:
            try:
                os.makedirs(chosen, exist_ok=True)
                open(os.path.join(chosen, ".homeport-setup"), "w").close()
            except OSError:
                pass  # no mark: uninstall keeps the folder
        out(f"  Set OLLAMA_MODELS={models_dir} (user scope, no admin rights).")
        out("  Note: Ollama reads OLLAMA_MODELS only when it starts (Homeport will not restart it).")
    else:
        out(f"  Left OLLAMA_MODELS as it is: {why_not}. Your models stay where they are.")
    return chosen


def _tail_lines(text, limit=6):
    lines = [line.rstrip() for line in (text or "").splitlines() if line.strip()]
    return lines[-limit:]


def _blocked_target(output):
    """Name what Windows blocked: the module in Python's DLL error, else a compiled file path."""
    import re

    module = re.search(r"DLL load failed while importing (\w+)", output or "")
    if module:
        return f"the compiled module '{module.group(1)}'"
    path = re.search(r"[\w./\\-]+\.(?:pyd|dll)", output or "", re.IGNORECASE)
    return f"'{path.group(0)}'" if path else "a compiled dependency (.pyd/.dll)"


def _run_captured(proc, cmd):
    """Run `cmd` quietly, returning (returncode, combined_output)."""
    done = proc.run(cmd, capture_output=True, text=True)
    parts = [p for p in (getattr(done, "stdout", None), getattr(done, "stderr", None)) if isinstance(p, str) and p]
    return done.returncode, "\n".join(parts)


def _fail_dependencies(out, reason, output, *, ports):
    out(f"  ❌ Dependencies could not be loaded ({reason}).")
    for line in _tail_lines(output):
        out(f"     {line}")
    low = (output or "").lower()
    if "application control" in low or "integrity policy" in low:
        out(f"  Next step: Windows Application Control blocked {_blocked_target(output)}.")
        out("  Smart App Control can't allow just one app. Turning it off (Windows Security > App & browser control)")
        out("  lowers protection for every app, and only recent Windows updates let you turn it back on without a reset.")
        out("  On a managed PC, ask your administrator. More: docs/FIRST_RUN_WINDOWS.md, step 3.")
    else:
        out("  Next step: check your internet connection and run .\\run.bat again (see docs/FIRST_RUN_WINDOWS.md).")
    ports.sys.exit(1)


def _ensure_dependencies(venv_python, project_dir, *, ports, out, healthy):
    """Verify google-antigravity imports; install requirements if missing and verify again."""
    rc, err = _run_captured(ports.process, [venv_python, "-c", "import google.antigravity"])
    if rc == 0:
        version = sys.version_info
        out(
            f"  {_check_mark(ports)} Python {version.major}.{version.minor} venv ready"
            if healthy
            else "  Dependencies verified: 'google-antigravity' is ready."
        )
        return
    out("  Installing dependencies from requirements.txt (first run only)...")
    out("  pip will download google-antigravity, python-dotenv and what they need.")
    args, note = deps_lock.install_args(project_dir, sys.version_info, sys.platform, platform.machine())
    if note:
        out(note)
    pip_rc, pip_out = _run_captured(
        ports.process,
        [venv_python, "-m", "pip", "install", *args, "--no-cache-dir"],
    )
    if pip_rc != 0:
        _fail_dependencies(out, f"pip exited {pip_rc}", pip_out, ports=ports)
    import_rc, import_out = _run_captured(ports.process, [venv_python, "-c", "import google.antigravity"])
    if import_rc != 0:
        _fail_dependencies(out, "google-antigravity failed to import after install", import_out, ports=ports)
    out(f"  {_check_mark(ports)} Dependencies successfully installed.")


# How a child process ends on Ctrl+C: our own code, SIGINT on macOS/Linux, STATUS_CONTROL_C_EXIT on Windows.
_CTRL_C_CODES = (130, -2, 0xC000013A)


def create_venv(venv_dir, *, ports, out):
    """Run `python -m venv`. Its output goes to a file, so a Ctrl+C traceback from that child never shows."""
    existed = os.path.exists(venv_dir)
    with tempfile.TemporaryFile() as log:
        try:
            ports.process.check_call([sys.executable, "-m", "venv", venv_dir], stdout=log, stderr=log)
            return
        except KeyboardInterrupt:
            pass
        except Exception as exc:
            if getattr(exc, "returncode", None) not in _CTRL_C_CODES:
                log.seek(0)
                for line in _tail_lines(log.read().decode("utf-8", "replace")):
                    out(f"     {line}")
                raise
    if not existed:
        shutil.rmtree(venv_dir, ignore_errors=True)
    left = (f"Delete the folder {venv_dir} first, then run" if os.path.exists(venv_dir)
            else "The half-made venv was removed. Run")
    launcher = ".\\run.bat" if ports.IS_WIN else "./run.sh"
    out(f"\n  Stopped with Ctrl+C while creating the virtual environment. {left} {launcher} to start again.")
    sys.exit(130)


def ensure_in_venv(*, args, ports, out=print):
    """run.bat starts the venv's Python directly, so a failed first install is caught here, before any model step."""
    if (args.agent or ports.environ_get(app_choice.CHOICE_KEY)) not in (None, "", "shell"):
        return  # an external coding app runs without google-antigravity
    try:
        ports.agent_sdk()  # the agent imports it anyway, so a healthy start costs nothing extra
    except Exception as exc:  # a blocked DLL is an ImportError, a broken install can raise anything
        if flags.offline(os.environ):
            _fail_dependencies(out, "google-antigravity failed to import; offline, so nothing was installed",
                               str(exc), ports=ports)
        _ensure_dependencies(sys.executable, ports.PROJECT_DIR, ports=ports, out=out, healthy=False)


def bootstrap_venv(*, ports, out=print, args=None, input_fn=input):
    """Create virtual environment and install requirements if not inside one."""
    # The system-folder guard moved to run.py's entry so it also fires when the venv exists.
    project_dir = getattr(ports, "PROJECT_DIR", os.getcwd())
    ports.stage(1, 5, "ENVIRONMENT", "check the Python environment, then find Ollama")
    healthy = True
    venv_dir = getattr(ports, "VENV_DIR", os.path.join(project_dir, "venv"))
    venv_python = getattr(
        ports,
        "VENV_PYTHON",
        os.path.join(venv_dir, "Scripts" if ports.IS_WIN else "bin", "python.exe" if ports.IS_WIN else "python"),
    )

    choose_data_dir(project_dir=project_dir, ports=ports, out=out, input_fn=input_fn, args=args)
    getattr(getattr(ports, "state", None), "start_record", lambda: None)()  # the record starts empty, kept once made
    if os.environ.get("HOMEPORT_INSTALLED_PYTHON") == "1":  # run.bat installed Python with winget just now
        getattr(ports.state, "record_setup", lambda *a, **k: None)("app", "python")
    if not os.path.exists(venv_dir) or not os.path.exists(venv_python):
        healthy = False
        out(f"  Creating virtual environment at: {venv_dir}")
        create_venv(venv_dir, ports=ports, out=out)

    # Copy .env.example to .env if missing
    env_file = os.path.join(project_dir, ".env")
    env_example = os.path.join(project_dir, ".env.example")
    if not os.path.exists(env_file) and os.path.exists(env_example):
        healthy = False
        out("       Generating default .env from .env.example...")
        shutil.copyfile(env_example, env_file)

    # Check if google-antigravity is installed and importable in venv
    _ensure_dependencies(venv_python, project_dir, ports=ports, out=out, healthy=healthy)

    # Relaunch script using the venv python
    if not healthy:
        out("       Switching execution to managed environment...")
    sys.stdout.flush()
    sys.stderr.flush()
    script_path = getattr(ports, "script_path", None) or os.path.join(project_dir, "run.py")
    header_flag = getattr(ports, "HEADER_FLAG", HEADER_FLAG)
    os.environ[header_flag] = "1"
    if ports.IS_WIN:
        try:
            code = ports.process.call([venv_python, script_path] + sys.argv[1:])
            scripted_input.hand_off()
            sys.exit(code)
        except KeyboardInterrupt:
            sys.exit(0)
    else:
        os.execv(venv_python, [venv_python, script_path] + sys.argv[1:])
