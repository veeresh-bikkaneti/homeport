"""Setup doctor (G1): one self-check a stuck novice can run. Reports Python, the virtual
environment, whether Ollama answers, and the installed models, then prints exactly one
next command. It also shows the loaded model's live window and where the logs are. Every fact arrives through ports; a fact that cannot be read is reported
as not reported, never guessed. Returns 0 when the machine is ready, 1 when it is not."""
import os


def _installed_names(ports, base, timeout=3):
    """The model names the checked server lists in its /api/tags reply, lowercased, each once, sorted.
    This reads that one server only. ollama.installed_models falls back to the `ollama` CLI (the default
    server) when the checked server has no models, so it could name another machine's models."""
    data = ports.http.get_json(f"{base.rstrip('/')}/api/tags", timeout=timeout)
    names = set()
    for m in data.get("models", []):
        name = (m.get("name") or "").strip().lower()
        if name:
            names.add(name)
    return sorted(names)


def _loaded_line(ports, base, timeout=3):
    """What Ollama holds in memory right now and the window it was really loaded with (/api/ps)."""
    try:
        rows = ports.http.get_json(f"{base.rstrip('/')}/api/ps", timeout=timeout)["models"]
        loaded = [f"{row['name']} (window {row.get('context_length') or 'not reported'} tokens)" for row in rows]
    except Exception:
        return "Loaded now: not reported"
    return f"Loaded now: {', '.join(loaded) if loaded else 'nothing (a model loads on its first message)'}"


def run_doctor(*, ports, out):
    sys_mod = ports.sys
    words = str(getattr(sys_mod, "version", "")).split()
    version = words[0] if words else "not reported"
    out(f"Python: {version}")
    in_venv = getattr(sys_mod, "prefix", None) != getattr(sys_mod, "base_prefix", None)
    out(f"virtual environment: {'yes' if in_venv else 'no'}")
    out(f"System: {getattr(sys_mod, 'platform', 'not reported')}")
    out(f"Logs (attach to a bug report): {os.path.join(getattr(ports, 'PROJECT_DIR', ''), 'logs')}")
    # the same setting the shell reads, without its /v1 suffix
    own = os.environ.get("LOCAL_LLM_BASE_URL", "").strip().rstrip("/").removesuffix("/v1")
    base = own or ports.config.ollama_api_base()
    answering = bool(ports.ollama.check_service(base))
    out(f"Ollama: {'answering' if answering else 'not answering'} at {base}")
    if not answering:
        out("Next: ollama serve (or open the Ollama app), then run this check again.")
        return 1
    try:
        models = _installed_names(ports, base)
    except Exception:
        models = None
    if models:
        more = f" and {len(models) - 3} more" if len(models) > 6 else ""
        out(f"Models installed: {', '.join(models[:3] if more else models)}{more}")
    elif models is None:
        out("Models installed: not reported")
    else:
        out("Models installed: none yet — python run.py will offer one.")
    out(_loaded_line(ports, base))
    out("Next: python run.py")
    return 0
