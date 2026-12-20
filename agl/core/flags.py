"""Environment flag names two layers must agree on.

The ui banner reads HEADER_FLAG to skip printing a header twice; the app
bootstrap sets it before relaunching inside the venv. One definition, so
a rename cannot drift between the setter and the reader.
"""

import re

HEADER_FLAG = "ANTIGRAVITY_HEADER_SHOWN"

OFFLINE_FLAG = "HOMEPORT_OFFLINE"  # --offline sets it, the HTTP choke point reads it
CPU_ONLY_FLAG = "HOMEPORT_CPU_ONLY"  # --cpu sets it, Ollama request paths send options.num_gpu=0
CPU_COPY_SUFFIX = "-cpu"
_CPU_SUFFIX_RE = re.compile(r"-cpu(:latest)?$", re.IGNORECASE)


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


def cpu_copy_name(tag):
    """The CPU-only copy tag for a model: '<tag>-cpu', keeping a single suffix."""
    clean = _CPU_SUFFIX_RE.sub("", str(tag or "").strip())
    return f"{clean}{CPU_COPY_SUFFIX}" if clean else ""


def has_num_gpu_zero(shown):
    """True when an /api/show payload already pins PARAMETER num_gpu 0."""
    params = shown.get("parameters") if isinstance(shown, dict) else None
    if isinstance(params, dict):
        val = params.get("num_gpu")
        if isinstance(val, list):
            return any(str(v).strip() == "0" for v in val)
        return val is not None and str(val).strip() == "0"
    if isinstance(params, str):
        for line in params.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "num_gpu" and parts[1].strip() == "0":
                return True
    return False


def offline_pull_line(tag):
    """What every download path says instead of downloading."""
    return f"Offline: nothing was downloaded. When you are online, run: ollama pull {tag}"
