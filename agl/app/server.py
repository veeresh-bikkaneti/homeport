"""Ollama service use case (Phase 5b): check service availability and auto-start if needed.

Nothing here writes directly to stdout or accesses the OS by itself: output goes through `out`,
and all system collaborators (process, platform, stage, sleep) are injected through `ports`.
"""
import json
import os

from agl.app import homeport_life
from agl.core.vscode_models import DEFAULT_ENDPOINTS

OLLAMA_START_WAIT = 90  # seconds

DEFAULT_OLLAMA_HOSTS = DEFAULT_ENDPOINTS


def _plain_output(ports):
    """Plain when the banner says so, otherwise when NO_COLOR is set."""
    banner = getattr(ports, "_banner", None)
    return banner.is_plain() if banner is not None else bool(os.environ.get("NO_COLOR"))


def _check_mark(ports):
    """A check when the terminal can show one, [x] when plain or NO_COLOR is set."""
    return "[x]" if _plain_output(ports) else "\u2713"


def _ollama_down_line(ports, base_url):
    """The not-running line. ASCII when plain or NO_COLOR is set; the warning sign otherwise."""
    warn = "[!]" if _plain_output(ports) else "\u26a0\ufe0f"
    return f"\n{warn}  Please ensure Ollama is running (`ollama serve`) at {base_url} and re-run.\n"


def _is_tty(stream):
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False


def _server_urls(base_url, *, ports=None):
    """(ollama root, [candidate /models URLs]) for a LOCAL_LLM_BASE_URL such as http://localhost:1234/v1."""
    default_base = getattr(ports, "config", None).LLM_BASE_URL if (ports and hasattr(ports, "config")) else f"{DEFAULT_ENDPOINTS[0]}/v1"
    base = (base_url or default_base).strip().rstrip("/")
    if base.endswith("/v1"):
        return base[:-3].rstrip("/"), [base + "/models"]
    return base, [base + "/v1/models", base + "/models"]


def list_openai_models(base_url, *, ports=None):
    """Model ids from an OpenAI-compatible GET /models (the `data[].id` list). [] when it does not answer in that shape."""
    http_mod = getattr(ports, "http", None) if ports else None
    if http_mod is None:
        return []
    for url in _server_urls(base_url, ports=ports)[1]:
        body = http_mod.get_text(url, timeout=3)
        if body is None:
            continue
        try:
            data = json.loads(body).get("data")
        except Exception:
            continue
        if isinstance(data, list):
            return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"].strip()]
    return []


def _openai_answers(base_url, *, ports=None):
    http_mod = getattr(ports, "http", None) if ports else None
    if http_mod is None:
        return False
    for url in _server_urls(base_url, ports=ports)[1]:
        body = http_mod.get_text(url, timeout=3)
        if body is None:
            continue
        try:
            if isinstance(json.loads(body).get("data"), list):
                return True
        except Exception:
            continue
    return False


def detect_backend(base_url, *, ports=None):
    """Which server answers at LOCAL_LLM_BASE_URL: "ollama" (its own /api/tags), "openai" (an OpenAI-compatible
    GET /models with a `data` list, e.g. LM Studio, llama.cpp, vLLM), or None when neither answers."""
    http_mod = getattr(ports, "http", None) if ports else None
    if http_mod is None:
        return None
    host = _server_urls(base_url, ports=ports)[0]
    if http_mod.get_text(f"{host}/api/tags", timeout=3) is not None:
        return "ollama"
    if _openai_answers(base_url, ports=ports):
        return "openai"
    return None


def is_default_ollama_url(base_url, *, ports=None):
    hosts = set(DEFAULT_OLLAMA_HOSTS)
    if ports and hasattr(ports, "config") and hasattr(ports.config, "OLLAMA_BASE_URL"):
        hosts.add(ports.config.OLLAMA_BASE_URL.lower())
    return _server_urls(base_url, ports=ports)[0].lower() in hosts


def setup_backend(args, *, ports, out):
    """Ensure Ollama or OpenAI-compatible server is answering."""
    base_api = ports.config.llm_base_url()
    ollama_host = base_api.replace("/v1", "").rstrip("/")
    backend = detect_backend(base_api, ports=ports)
    stdin = getattr(ports.sys, "stdin", None) if hasattr(ports, "sys") else None
    stdout = getattr(ports.sys, "stdout", None) if hasattr(ports, "sys") else None
    # --answers and --script: the file stands in for the person, so the run is interactive without a terminal.
    answers = any(getattr(args, flag, None) is not None for flag in ("answers", "script"))
    interactive = (_is_tty(stdin) and _is_tty(stdout) or answers) and not getattr(args, "yes", False)
    if hasattr(ports, "_SETUP_ONLY"):
        ports._SETUP_ONLY = not interactive
    if backend == "openai":
        ports.stage(2, 5, "SERVER", "use the OpenAI-compatible server you already run")
        out(f"  {_check_mark(ports)} Found an OpenAI-compatible server at {base_api} (not Ollama). Nothing will be downloaded.")
        if hasattr(ports, "os"):
            ports.os.environ["LOCAL_LLM_BACKEND"] = "openai"
        elif hasattr(ports, "environ_set"):
            ports.environ_set("LOCAL_LLM_BACKEND", "openai")
    else:
        if hasattr(ports, "os"):
            ports.os.environ.pop("LOCAL_LLM_BACKEND", None)
        elif hasattr(ports, "environ_pop"):
            ports.environ_pop("LOCAL_LLM_BACKEND")
        if backend is None and not is_default_ollama_url(base_api, ports=ports):
            out(f"\n❌ Nothing answered at {base_api}: no Ollama (/api/tags) and no OpenAI-compatible /models. "
                "Start your server, or fix LOCAL_LLM_BASE_URL in .env.")
            ports.sys.exit(1)
        if not check_ollama_service(ollama_host, ports=ports, out=out):
            ports.sys.exit(1)
    homeport_life.after_step_2(args, backend, ports=ports, out=out)
    return base_api, ollama_host, backend, interactive


# --source winget: a failing Microsoft Store source makes winget stop and ask which source to use, installing nothing.
OLLAMA_WINGET = ["winget", "install", "-e", "--id", "Ollama.Ollama", "--silent", "--source", "winget",
                 "--accept-source-agreements", "--accept-package-agreements", "--disable-interactivity"]


def _ollama_missing(ports, out):
    out("\n❌ [ERROR] Ollama is not installed or not in your system PATH.")
    out("   Please install Ollama (free, open-source local LLM engine):")
    if ports.IS_WIN:
        out("   👉 Windows: Download from https://ollama.com/download or run: winget install -e --id Ollama.Ollama --source winget")
    elif ports.sys.platform == "darwin":
        out("   👉 macOS: Download from https://ollama.com/download or run: brew install ollama")
    else:
        out("   👉 Linux: Run: curl -fsSL https://ollama.com/install.sh | sh")
    out("\n   Once installed, run this command again!\n")


def _ollama_after_install(ports):
    """winget puts Ollama on the user PATH for new terminals only, so look in its install folder for this run."""
    folder = ports.os.path.join(ports.os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama")
    if ports.os.path.isfile(ports.os.path.join(folder, "ollama.exe")):
        ports.os.environ["PATH"] = folder + ports.os.pathsep + ports.os.environ.get("PATH", "")
    return ports.shutil.which("ollama")


def _install_ollama(ports, out):
    """Windows with winget: install Ollama after one typed y, and record it so uninstall removes it again.
    Runs that cannot ask (--yes, piped input) never install. Returns the ollama path, or None."""
    if not ports.IS_WIN or getattr(ports, "_SETUP_ONLY", True) or not ports.shutil.which("winget"):
        return None
    out("\n  Ollama (the free engine that runs the models on this PC) is not installed.")
    out(f"  Homeport can install it now with: {' '.join(OLLAMA_WINGET[:8])}")
    out("  Answering y also accepts winget's terms and Ollama's license; uninstall removes Ollama again.")
    try:
        answer = getattr(ports, "input_fn", input)("  Install Ollama now? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        return None
    code = ports.process.call(OLLAMA_WINGET)
    if code != 0:
        out(f"  winget could not install Ollama (exit code {code}), so nothing was installed.")
        return None
    getattr(ports.state, "record_setup", lambda *a, **k: None)("app", "ollama")  # winget says it is installed
    found = _ollama_after_install(ports)
    if not found:
        out("  winget finished, but ollama.exe is not in its install folder or on PATH yet.")
        out("  Open a new terminal and run run.bat again. If Ollama is still missing, install it by hand:")
    return found


def check_ollama_service(base_url, *, ports, out):
    """Check if Ollama is running; if not, attempt to start it."""
    ports.stage(2, 5, "SERVER", "make sure Ollama is answering")
    if ports.IS_WIN and not ports.shutil.which("ollama"):  # this window may predate the install; the pull needs it
        _ollama_after_install(ports)

    # 1. Test if already responsive
    if ports.ollama.check_service(base_url=base_url, timeout=3):  # the HTTP ask lives in agl.platform.ollama
        out(f"  {_check_mark(ports)} Ollama is answering on this PC")
        return True

    # 2. Ollama is not responding, check if ollama binary exists to auto-start
    ollama_bin = ports.shutil.which("ollama") or _install_ollama(ports, out)
    if not ollama_bin:
        _ollama_missing(ports, out)
        ports.sys.exit(1)

    out("  Ollama service is not running. Launching 'ollama serve' in background (this PC only)...")
    env_copy = ports.environ_copy() if hasattr(ports, "environ_copy") else {}
    child_env = dict(env_copy, OLLAMA_HOST=ports.LOOPBACK_OLLAMA_HOST)  # child only: our own environment stays as it was
    host = ports.environ_get("OLLAMA_HOST") if hasattr(ports, "environ_get") else child_env.get("OLLAMA_HOST")
    if host and host != ports.LOOPBACK_OLLAMA_HOST:
        out(f"       (Your OLLAMA_HOST is set; the server we start listens on {ports.LOOPBACK_OLLAMA_HOST} only.)")
    try:
        if ports.IS_WIN:
            proc = ports.process.popen(
                ["ollama", "serve"],
                creationflags=ports.process.CREATE_NEW_PROCESS_GROUP | ports.process.DETACHED_PROCESS,
                stdout=ports.process.DEVNULL,
                stderr=ports.process.DEVNULL,
                env=child_env,
            )
        else:
            proc = ports.process.popen(
                ["ollama", "serve"],
                stdout=ports.process.DEVNULL,
                stderr=ports.process.DEVNULL,
                start_new_session=True,
                env=child_env,
            )
        pid = getattr(proc, "pid", None)  # only an Ollama we started is ours to stop or restart later
        ports.owned_ollama_pid = pid if isinstance(pid, int) and not isinstance(pid, bool) else None

        # A first start after a fresh install is slow, so wait by the clock and say that we are still here
        started = ports.time.monotonic()
        told = 0
        while ports.time.monotonic() - started < OLLAMA_START_WAIT:
            ports.time.sleep(1)
            if ports.ollama.check_service(base_url=base_url, timeout=1):  # the HTTP ask lives in agl.platform.ollama
                out(f"  {_check_mark(ports)} Ollama service successfully started.")
                return True
            waited = int(ports.time.monotonic() - started)
            if waited // 10 > told and waited < OLLAMA_START_WAIT:
                told = waited // 10
                out(f"       Still waiting for Ollama to answer ({waited}s of up to {OLLAMA_START_WAIT}s)...")
    except Exception as exc:
        out(f"  Warning: Auto-start attempted but got: {exc}")

    out(_ollama_down_line(ports, base_url))
    return False
