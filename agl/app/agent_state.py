"""Where the agent SDK keeps its own files: in agent-state/ inside Homeport's data folder, so uninstall takes them.

When a config names neither folder, google-antigravity 0.1.23 writes its app data to ~/.gemini/antigravity and
each session's trajectory to a new antigravity_* folder in the temp folder (connections/local/local_connection.py
_default_app_data_dir, connections/local/local_connection_config.py _get_or_create_save_dir). Nothing of that is
in the setup record, so uninstall left it behind. Homeport now names both folders.
"""
import importlib
import os
import tempfile

from agl.app import agent_policy

FOLDER = "agent-state"  # agl/app/uninstall.py AGENT_STATE_NAMES must match
SDK_MODULE = "google." + "antigravity"
# A model stuck calling tools would otherwise run for ever. Counted over the whole session.
MAX_TOOL_CALLS = 200


def state_kwargs(data_dir):
    """app_data_dir and a fresh save_dir under data_dir/agent-state. Creates the folders."""
    root = os.path.abspath(os.path.join(str(data_dir), FOLDER))
    app_data = os.path.join(root, "app-data")
    sessions = os.path.join(root, "sessions")
    os.makedirs(app_data, exist_ok=True)
    os.makedirs(sessions, exist_ok=True)
    return {"app_data_dir": app_data, "save_dir": tempfile.mkdtemp(prefix="session-", dir=sessions)}


def _sdk_policy():
    return importlib.import_module(SDK_MODULE + ".hooks.policy")


def with_state(config_cls, data_dir_fn):
    """config_cls, wrapped so every config gets the two folders unless the caller named them, and so file tools
    stay in the config's workspaces, in asking and autonomous mode alike.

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
        if kwargs.get("policies"):  # a config that may use tools
            types = importlib.import_module(SDK_MODULE + ".types")
            kwargs.setdefault("budget_config", types.BudgetConfig(max_tool_calls=MAX_TOOL_CALLS))
        if kwargs.get("workspaces") and kwargs.get("policies"):
            rules = agent_policy.confinement(_sdk_policy(), kwargs["workspaces"])
            kwargs["policies"] = [*kwargs["policies"], *rules]
        return config_cls(**kwargs)

    return make
