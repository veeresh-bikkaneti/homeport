"""The modules the shell hands to the app layer (AppPorts `roots`). run.py is the only reader.

agl.app may not import agl.platform, agl.ui, or root .py files, so we collect them here and pass
this module in. Attribute lookups resolve on the owner module at call time, so mock.patch.object
on the owner module still bites.
"""
import agent_setup
import handoff
import probe
from agl.core import ledger as _core_ledger, menu as _menu, ollama_library as _core_ollama_library
from agl.core import pull_gate, quant_pick as _quant_pick
from agl.platform import download_size, hub as hf_search, keys as _keys, ollama as ollama_models
from agl.platform import runlog, state as _state, task_report, userdata
from agl.platform import home_chat_store as _home_chat_store, newer_lookup as _newer_lookup, registry as _registry
from agl.ui import coding_apps, model_menu as _model_menu


class _Composite:
    """Resolve attributes across multiple owner modules at call time so mock.patch.object bites."""

    def __init__(self, *owners, **overrides):
        self._owners = owners
        self._overrides = overrides

    def __getattr__(self, name):
        if name in self._overrides:
            return self._overrides[name]
        for owner in self._owners:
            if hasattr(owner, name):
                return getattr(owner, name)
        raise AttributeError(name)


ledger = _Composite(_core_ledger, _state)
model_wizard = _Composite(
    _menu, _model_menu, hf_search, _registry,
    choose=lambda *args, **kwargs: _model_menu.choose(*args, keys=_keys, **kwargs),
)
ollama_library = _Composite(_core_ollama_library, ollama_models)
quant_pick = _Composite(_quant_pick, _menu)
newer_io = _Composite(_newer_lookup, ollama_models, userdata, _home_chat_store)  # newer_lookup first: its lookup, not ollama's

__all__ = ["agent_setup", "coding_apps", "download_size", "handoff", "hf_search",
           "ledger", "model_wizard", "newer_io", "ollama_library", "ollama_models", "probe", "pull_gate",
           "quant_pick", "runlog", "task_report", "userdata"]
