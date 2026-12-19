"""Environment flag names two layers must agree on.

The ui banner reads HEADER_FLAG to skip printing a header twice; the app
bootstrap sets it before relaunching inside the venv. One definition, so
a rename cannot drift between the setter and the reader.
"""

HEADER_FLAG = "ANTIGRAVITY_HEADER_SHOWN"

OFFLINE_FLAG = "HOMEPORT_OFFLINE"  # --offline sets it, the HTTP choke point reads it


def offline(environ):
    """True when the offline switch is on in this environment."""
    return str(environ.get(OFFLINE_FLAG, "")).strip().lower() in ("1", "true", "yes", "on")


def offline_pull_line(tag):
    """What every download path says instead of downloading."""
    return f"Offline: nothing was downloaded. When you are online, run: ollama pull {tag}"
