"""Claude Code use cases (Phase 6f): the child environment, the routing warnings, the settings copy and the doctor's
project folders. The settings copy is the one thing here that writes to disk, the registry or a process by itself: files come in through the
`files` port (agl.platform.agent_files), git through `proc` (agl.platform.agent_proc), and text leaves only through
`out`. Standard library plus agl.core.
"""
from pathlib import Path

from agl.core import agent_config as core_config

LOCAL_CONFIG_NAME = ".claude-local"
ROUTING_VARS = ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY")
COPY_MARKER = ".antigravity-local-copied"  # historical: written to existing disks, do not rename
DROP_SETTINGS_KEYS = ("env", "model", "modelSettings", "apiKeyHelper")
MODEL_ALIASES = {"default", "best", "sonnet", "opus", "haiku", "opusplan", "sonnet[1m]", "opus[1m]"}
INHERITED_AUTH_VARS = ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_OAUTH_REFRESH_TOKEN", "CLAUDE_CODE_OAUTH_SCOPES")
CLAUDE_BANNER = ("This session uses your local model. Plain `claude`, VS Code and Claude Desktop still use your "
                 "subscription. Uninstall: delete ~/.claude-local.")


def child_env(model, base_url, base_default, home, environ, window=None, context_window=core_config.UNKNOWN_CONTEXT_WINDOW):
    """A COPY of the environment with everything Claude Code needs to talk to Ollama. Never applied to os.environ."""
    env = dict(environ)
    tokens = core_config.claude_context(env, context_window)[0] if window is None else window
    # Anything else that can pick a different login, model, endpoint or cloud would leak through the inherited
    # environment (a subscription token would be sent to the local server). Drop it for this child only.
    for key in [k for k in env if k.startswith("ANTHROPIC_") or k in INHERITED_AUTH_VARS]:
        del env[key]
    env.update({
        "CLAUDE_CONFIG_DIR": str((Path(home) / LOCAL_CONFIG_NAME).resolve()),
        "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST": "1",
        "ANTHROPIC_BASE_URL": core_config.claude_base_url(base_url, base_default),
        "ANTHROPIC_AUTH_TOKEN": "ollama",
        "ANTHROPIC_API_KEY": "",
        "CLAUDE_CODE_USE_BEDROCK": "",
        "CLAUDE_CODE_USE_VERTEX": "",
        "CLAUDE_CODE_USE_FOUNDRY": "",
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
        "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
        "CLAUDE_CODE_SUBAGENT_MODEL": model,
        "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(tokens),
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    })
    if window is not None:
        env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = str(window)
    return env


def routing_warnings(home, environ, read_json):
    """Where a routing variable is already set. Names and places only, never values. Read-only."""
    found = [f"{v} is set in this terminal's environment" for v in ROUTING_VARS if environ.get(v)]
    settings = Path(home) / ".claude" / "settings.json"
    env_block = read_json(settings).get("env")
    if isinstance(env_block, dict):
        found += [f"{v} is set in the env block of {settings}" for v in ROUTING_VARS if v in env_block]
    if not found:
        return []
    return found + ["That routes (or bills) every normal Claude Code session, and the VS Code extension, which "
                    "shares that file and inherits Windows environment variables. We did not edit anything. Run "
                    "`python run.py --agent claude --doctor` to see exactly what to remove."]


def copy_settings(home, files, out):
    """Copy (never link) a safe slice of ~/.claude into ~/.claude-local, once. Reads ~/.claude, writes only the copy."""
    src, dst = Path(home) / ".claude", Path(home) / LOCAL_CONFIG_NAME
    if (dst / COPY_MARKER).exists():
        out(f"       Settings : already copied into {dst} on an earlier run, so left alone.")
        return []
    if not dst.exists():
        recorder = getattr(files, "record_setup", None)
        if recorder is not None:
            recorder("folder", dst)
    dst.mkdir(parents=True, exist_ok=True)
    copied = []
    if (src / "CLAUDE.md").is_file():
        files.copy2(src / "CLAUDE.md", dst / "CLAUDE.md")
        copied.append("CLAUDE.md")
    for folder in ("skills", "agents", "commands"):
        if (src / folder).is_dir():
            files.copytree(src / folder, dst / folder)
            copied.append(folder + "/")
    settings = files.read_json(src / "settings.json")
    if settings:
        kept = {k: v for k, v in settings.items() if k not in DROP_SETTINGS_KEYS}
        files.atomic_write(dst / "settings.json", core_config.render_json(kept))
        copied.append("settings.json (without env, model, modelSettings, apiKeyHelper)")
    (dst / COPY_MARKER).write_text("copied once; delete this file to copy again\n", encoding="utf-8")
    out(f"       Settings : copied {', '.join(copied) or 'nothing (no ~/.claude files found)'} into {dst}")
    return copied


def settings_findings(data):
    """(what, key) for each setting in a parsed settings file that would route Claude Code away from the subscription."""
    hits = []
    if isinstance(data.get("env"), dict):
        hits += [(f'"{k}" inside the "env" block', k) for k in data["env"] if core_config.is_claude_key(k)]
    if "apiKeyHelper" in data:
        hits.append(('the "apiKeyHelper" line', "apiKeyHelper"))
    model = data.get("model")
    if isinstance(model, str) and model not in MODEL_ALIASES and not model.startswith("claude-"):
        hits.append((f'the "model" line (it names a non-Claude model: {model})', "model"))
    return hits


def project_roots(cwd, repo_root):
    """The folders whose .claude/settings*.json apply here: the current folder and, when it is inside a git
    repository, the repository root. Claude Code reads the project settings from the root even when you start it
    in a subfolder, so a doctor that only looked at the current folder would miss them."""
    here = Path(cwd)
    top = repo_root(here)
    roots = [here]
    if top != here and not core_config.same_folder(top, here):
        roots.append(top)
    return roots
