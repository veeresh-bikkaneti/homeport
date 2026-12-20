"""Environment flag names two layers must agree on.

The ui banner reads HEADER_FLAG to skip printing a header twice; the app
bootstrap sets it before relaunching inside the venv. One definition, so
a rename cannot drift between the setter and the reader.
"""

HEADER_FLAG = "ANTIGRAVITY_HEADER_SHOWN"

OFFLINE_FLAG = "HOMEPORT_OFFLINE"  # --offline sets it, the HTTP choke point reads it
CPU_ONLY_FLAG = "HOMEPORT_CPU_ONLY"  # --cpu sets it, Ollama request paths send options.num_gpu=0


def offline(environ):
    """True when the offline switch is on in this environment."""
    return str(environ.get(OFFLINE_FLAG, "")).strip().lower() in ("1", "true", "yes", "on")


def cpu_only(environ):
    """True when CPU-only mode is on in this environment."""
    return str(environ.get(CPU_ONLY_FLAG, "")).strip().lower() in ("1", "true", "yes", "on")


def apply_cpu_option(body, environ):
    """When CPU-only mode is on, return a copy of `body` with options.num_gpu=0."""
    if not cpu_only(environ) or not isinstance(body, dict):
        return body
    existing = body.get("options")
    options = dict(existing) if isinstance(existing, dict) else {}
    options["num_gpu"] = 0
    return {**body, "options": options}


def offline_pull_line(tag):
    """What every download path says instead of downloading."""
    return f"Offline: nothing was downloaded. When you are online, run: ollama pull {tag}"
