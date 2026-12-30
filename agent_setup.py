"""Agent setup shell: wires the platform adapters into agl/app; keeps the names run.py and the tests call."""

import os
import sys
from pathlib import Path

from agl.app import agent_claude, agent_install, agent_session
from agl.app.agent_claude import CLAUDE_BANNER, LOCAL_CONFIG_NAME
from agl.app.agent_install import (AGENTS, BACKUP_SUFFIX, OPENCODE_SCHEMA, PACKAGES, Result, continue_prompt,
                                   node_ok, validate_model_tag)
from agl.core import agent_config as core_config, vscode_models
from agl.core.agent_config import AgentSetupError
from agl.ui import banner
from agl.platform import agent_files, agent_proc, config, hardware, ollama, ollama_live, vscode_files

MACHINE_ENV_KEY = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
MANAGED_SETTINGS = r"C:\Program Files\ClaudeCode\managed-settings.json"
BASE = config.OLLAMA_BASE_URL  # the one default, owned by agl.platform.config
_profile = agent_install.once(lambda: hardware.get_hardware_profile())  # one GPU probe per process


def _home(home): return Path(home) if home else Path.home()
def _environ(environ): return os.environ if environ is None else environ


def ensure_agent(name, which=None, input_fn=None, call=None, node_version=None, out=print):
    return agent_install.ensure_agent(name, proc=agent_proc, which=which, input_fn=input_fn, call=call,
                                      node_version=node_version, out=out)


def write_config(name, model, base_url, home=None, window=None, source=None):
    return agent_install.write_config(name, model, base_url, files=agent_files, home=home, window=window, source=source)


def resolve_workspace(arg, cwd, project_dir, out=None):
    return agent_install.resolve_workspace(arg, cwd, project_dir, mkdir=agent_files.mkdir, out=out or print)


def claude_context(environ):
    return core_config.claude_context(environ, core_config.UNKNOWN_CONTEXT_WINDOW)


def live_window(model, base_url, environ=None):
    return agent_install.live_window(model, base_url, _environ(environ), base_default=BASE, profile=_profile,
                                     ollama=ollama, live=ollama_live)


def window_target(model, base_url, environ=None):
    return agent_install.window_target(model, base_url, _environ(environ), base_default=BASE, ollama=ollama,
                                       live=ollama_live, hw=hardware)


def offer_vscode(result, model, base_url, workspace, input_fn=None, out=print):
    dirs = vscode_models.user_dirs(sys.platform, str(Path.home()), os.environ)
    agent_install.offer_vscode(result, model, base_url, workspace, base_default=BASE, ollama=ollama,
                               vscode_files=vscode_files, user_dirs=dirs, input_fn=input_fn or input, out=out)


def offer_window_copy(model, target, input_fn=None, out=print):
    return agent_install.offer_window_copy(model, target, create=ollama.create_copy, find=ollama.find, input_fn=input_fn, out=out)


def offer_checkpoint(workspace, app, input_fn=None, out=print):
    agent_install.offer_checkpoint(workspace, app, files=agent_files, input_fn=input_fn, out=out)


def claude_child_env(model, base_url, home=None, environ=None, window=None):
    return agent_claude.child_env(model, base_url, BASE, _home(home), _environ(environ), window=window,
                                  context_window=core_config.UNKNOWN_CONTEXT_WINDOW)


def claude_routing_warnings(home=None, environ=None):
    return agent_claude.routing_warnings(_home(home), _environ(environ), agent_files.read_json)


def copy_user_settings(home=None, out=None):
    return agent_claude.copy_settings(_home(home), agent_files, out or print)


def _registry_env(scope):
    return agent_proc.registry_env(scope, sys.platform, MACHINE_ENV_KEY)


def _settings_findings(path):
    return agent_claude.settings_findings(agent_files.read_json(path))


def project_roots(cwd=None, git_run=None):
    return agent_claude.project_roots(Path(cwd) if cwd else Path.cwd(), lambda p: agent_proc.repo_root(p, git_run))


def claude_doctor(home=None, environ=None, project=None, registry=None, platform=None, out=None, cwd=None,
                  git_run=None):
    """Read-only. Returns the number of things that would route normal Claude Code sessions to a local model."""
    return agent_session.doctor(
        _home(home), _environ(environ), [Path(project)] if project else project_roots(cwd, git_run),
        registry or _registry_env, platform or sys.platform, out or print,
        is_claude_key=core_config.is_claude_key, settings_findings=_settings_findings,
        read_json=agent_files.read_json, read_text=agent_files.read_text_or, managed_settings=MANAGED_SETTINGS)


def launch(name, model, workspace, call=None, which=None, env=None, prompt=None, argv=None):
    return agent_proc.launch(name, model, workspace, call_fn=call, which_fn=which, env=env, prompt=prompt, argv=argv)


def run(name, model, base_url, workspace, **kw):
    """Install if the user agrees, write config, say what we did, then launch. Returns the exit code."""
    kw["home"] = _home(kw.get("home"))
    return agent_session.setup_run(name, model, base_url, workspace, **{**_wiring(), **kw})


def _wiring():
    """The platform collaborators a setup run receives (agent_session.setup_run keyword arguments)."""
    return dict(
        validate=validate_model_tag, ensure_agent=ensure_agent, write_config=write_config, launch=launch,
        endpoint_of=lambda b: core_config.claude_base_url(b, BASE), context_of=claude_context,
        routing_warnings=claude_routing_warnings, child_env=claude_child_env, copy_settings_fn=copy_user_settings,
        hint=core_config.context_hint, cmdline=lambda argv: agent_proc.cmdline(argv, sys.platform), mkdir=agent_files.mkdir,
        no_transcript=agent_session.no_transcript, continue_prompt=continue_prompt, find_handoff=agent_proc.find_handoff,
        backup_suffix=BACKUP_SUFFIX, banner=CLAUDE_BANNER, local_config_name=LOCAL_CONFIG_NAME, shown=banner.shown_window())
