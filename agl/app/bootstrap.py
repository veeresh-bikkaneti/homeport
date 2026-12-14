"""Environment bootstrap use case (Phase 6e): check venv and bootstrap if needed.

agl.app must NOT import agl.platform or subprocess!
All system collaborators (process, stage, paths) are injected through `ports`.
"""
import os
import sys
import shutil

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


def check_safe_install_dir(project_dir, *, ports, out=print):
    """Refuse to set up inside a Windows system folder (System32, Program Files and friends).

    Those folders need Admin rights, so the venv create fails or half works and the first run
    dies in a confusing place. Returns True when the folder is fine; exits 1 after printing
    the friendly fix when it is not. Off Windows this always returns True.
    """
    if not ports.IS_WIN:
        return True
    for root in _blocked_roots(ports):
        if is_under(project_dir, root):
            out(f"  This folder is inside a Windows system folder: {project_dir}")
            out("  Homeport cannot set up there (it needs Admin rights, and Windows protects those folders).")
            out("  Please clone it into your own folder instead, in a normal (non-Admin) terminal:")
            out("    Command Prompt:  cd /d %USERPROFILE%")
            out("    PowerShell:      cd $HOME")
            out("    Then:            git clone https://github.com/veeresh-bikkaneti/homeport.git")
            sys.exit(1)
    return True


def bootstrap_venv(*, ports, out=print):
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

    getattr(getattr(ports, "state", None), "start_record", lambda: None)()  # the record starts empty, kept once made
    if os.environ.get("HOMEPORT_INSTALLED_PYTHON") == "1":  # run.bat installed Python with winget just now
        getattr(ports.state, "record_setup", lambda *a, **k: None)("app", "python")
    if not os.path.exists(venv_dir) or not os.path.exists(venv_python):
        healthy = False
        out(f"  Creating virtual environment at: {venv_dir}")
        ports.process.check_call([sys.executable, "-m", "venv", venv_dir])

    # Copy .env.example to .env if missing
    env_file = os.path.join(project_dir, ".env")
    env_example = os.path.join(project_dir, ".env.example")
    if not os.path.exists(env_file) and os.path.exists(env_example):
        healthy = False
        out("       Generating default .env from .env.example...")
        shutil.copyfile(env_example, env_file)

    # Check if google-antigravity is installed in venv
    try:
        ports.process.check_call(
            [venv_python, "-c", "import google.antigravity"],
            stdout=ports.process.DEVNULL,
            stderr=ports.process.DEVNULL,
        )
        version = sys.version_info
        out(
            f"  {_check_mark(ports)} Python {version.major}.{version.minor} venv ready"
            if healthy
            else "  Dependencies verified: 'google-antigravity' is ready."
        )
    except ports.process.CalledProcessError:
        healthy = False
        out("  Installing dependencies from requirements.txt (first run only)...")
        req_file = os.path.join(project_dir, "requirements.txt")
        ports.process.check_call([venv_python, "-m", "pip", "install", "-r", req_file, "--quiet", "--no-cache-dir"])
        out(f"  {_check_mark(ports)} Dependencies successfully installed.")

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
            sys.exit(ports.process.call([venv_python, script_path] + sys.argv[1:]))
        except KeyboardInterrupt:
            sys.exit(0)
    else:
        os.execv(venv_python, [venv_python, script_path] + sys.argv[1:])
