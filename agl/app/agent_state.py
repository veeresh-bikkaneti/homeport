"""Where the agent SDK keeps its own files: in agent-state/ inside Homeport's data folder, so uninstall takes them.

When a config names neither folder, google-antigravity 0.1.23 writes its app data to ~/.gemini/antigravity and
each session's trajectory to a new antigravity_* folder in the temp folder (connections/local/local_connection.py
_default_app_data_dir, connections/local/local_connection_config.py _get_or_create_save_dir). Nothing of that is
in the setup record, so uninstall left it behind. Homeport now names both folders.
"""
import os
import tempfile

FOLDER = "agent-state"  # agl/app/uninstall.py AGENT_STATE_NAMES must match
SDK_MODULE = "google." + "antigravity"


def state_kwargs(data_dir):
    """app_data_dir and a fresh save_dir under data_dir/agent-state. Creates the folders."""
    root = os.path.abspath(os.path.join(str(data_dir), FOLDER))
    app_data = os.path.join(root, "app-data")
    sessions = os.path.join(root, "sessions")
    os.makedirs(app_data, exist_ok=True)
    os.makedirs(sessions, exist_ok=True)
    return {"app_data_dir": app_data, "save_dir": tempfile.mkdtemp(prefix="session-", dir=sessions)}


def with_state(config_cls, data_dir_fn):
    """config_cls, wrapped so every config gets the two folders unless the caller named them.

    Only the SDK's own class is wrapped: a test's stand-in class is returned as it is, so tests never write to the
    real data folder. A folder that cannot be made leaves the SDK's own defaults in place.
    """
    if config_cls is None or not str(getattr(config_cls, "__module__", "")).startswith(SDK_MODULE):
        return config_cls

    def make(**kwargs):
        try:
            extra = state_kwargs(data_dir_fn())
        except (OSError, TypeError):
            extra = {}
        for key, value in extra.items():
            kwargs.setdefault(key, value)
        return config_cls(**kwargs)

    return make
