"""Agent install, config and window use cases (Phase 6f): find or install the coding agent, write its config, pick the
folder it works in, read the window Ollama runs, and offer the VS Code and checkpoint steps.

Platform collaborators arrive as keyword arguments (`proc`, `files`, `ollama`, `live`, `hw`, ...), each a module or
an object with the same attributes, and every attribute is read at call time. Text leaves through `out`, answers
arrive through `input_fn`. Standard library plus agl.core and the agl.app siblings.
"""
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from agl.app import checkpoint_offer, vscode_chat, window_offer
from agl.core import agent_config as core_config
from agl.core import context_guard, flags, window_fit
from agl.core.agent_config import AgentSetupError

AGENTS = ("pi", "opencode", "codex", "claude")
PACKAGES = {"pi": "@earendil-works/pi-coding-agent", "opencode": "opencode-ai", "codex": "@openai/codex"}
# npm 12 blocks lifecycle scripts unless explicitly allowed. opencode-ai ships a tiny stub binary and
# relies on its postinstall script to place the real native executable.
POSTINSTALL_PACKAGES = ("opencode-ai",)
NODE_DOWNLOAD = "https://nodejs.org/en/download"
PI_NODE_MIN = (22, 19)
BACKUP_SUFFIX = ".bak-antigravity-local"  # historical: existing backups carry this name, do not rename
OPENCODE_SCHEMA = "https://opencode.ai/config.json"
def continue_prompt(handoff_path):
    """The first message for --continue-local. It names the HANDOFF.md that exists, by absolute path: the file sits
    at the repo root, which can be above the folder the agent starts in. AGENTS.md is named beside it, also absolute."""
    agents_md = Path(handoff_path).parent / "AGENTS.md"
    return (f"Read {handoff_path} and {agents_md}, then continue the task. Check git state before editing. "
            f"Update {handoff_path} before you stop. "
            "Project memory: this project keeps a local index of its code, docs and wiki pages. "
            "Before you guess, search it: python memory.py search \"<words>\" gives ranked hits. "
            "For a topic page, run python memory.py wiki <topic>. If results look stale, run python memory.py index.")
# Letters, digits and . _ / - only, plus an optional :tag. Real tags such as hf.co/user/repo:Q4_K_M pass. Shell
# characters (& | ; < > ^ % quotes $) do not: on Windows the agents are .cmd files that run through cmd.exe.
MODEL_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*(:[A-Za-z0-9._-]+)?$")


@dataclass
class Result:
    command: list
    files: list = field(default_factory=list)
    changed: bool = False
    notes: list = field(default_factory=list)


def validate_model_tag(model):
    """Reject anything that could be read as a flag, split into arguments, or run by a shell."""
    err = core_config.validate_model_tag(model, MODEL_TAG_RE)
    if err is not None:
        raise AgentSetupError(err)


def node_ok(version):
    """True for Node >= 22.19 (what pi needs). Accepts 'v26.13.0'."""
    return core_config.node_ok(version, PI_NODE_MIN)


def _confirm(input_fn, prompt):
    try:
        answer = input_fn(prompt)
    except (EOFError, KeyboardInterrupt):
        answer = ""
    return answer.strip().lower() in ("y", "yes")


def _record(port, kind, target, backup=None):
    """Write one setup-record line through the port, when the port has the recorder (test fakes do not)."""
    recorder = getattr(port, "record_setup", None)
    if recorder is not None:
        recorder(kind, target, backup=backup)


def _npm_missing(name, out):
    out(f"       npm (Node.js) is needed first: {NODE_DOWNLOAD}")
    raise AgentSetupError(f"{name} is not installed and npm was not found.")


def _npm_major(version):
    m = re.match(r"v?(\d+)", (version or "").strip())
    return int(m.group(1)) if m else 0


def npm_install_argv(npm, pkg, npm_version=""):
    """Build the global npm install argv. Pass --allow-scripts=<pkg> on npm 12+ only for packages that need it."""
    if pkg in POSTINSTALL_PACKAGES and _npm_major(npm_version) >= 12:
        return [npm, "install", "-g", f"--allow-scripts={pkg}", pkg]
    return [npm, "install", "-g", pkg]


def _install_npm(name, pkg, npm, which, input_fn, call, node_version, out, proc=None, install_argv=None):
    if name == "pi" and not node_ok(node_version()):
        out(f"       pi needs Node 22.19 or newer (found {node_version() or 'none'}). Get it at {NODE_DOWNLOAD}")
        raise AgentSetupError("Node is too old for pi.")
    if not _confirm(input_fn, "       Install it now with npm? [y/N] "):
        out("       Not installing. Run the command above yourself, then run this again.")
        raise AgentSetupError(f"{name} is not installed.")
    argv = install_argv or [npm, "install", "-g", pkg]
    if call(argv) != 0:
        raise AgentSetupError(f"npm could not install {pkg}. Try the command above in a terminal to see why.")
    _record(proc, "npm", pkg)
    found = which(name)
    if not found:
        out(f"       Installed, but '{name}' is not on your PATH yet. Open a new terminal (npm's global bin folder "
            "must be on PATH), then run this again.")
        raise AgentSetupError(f"{name} was installed but is not on PATH.")
    return found


def ensure_agent(name, *, proc, which=None, input_fn=None, call=None, node_version=None, npm_version=None, out=print):
    """Return the agent's path. If it is missing, show the command and install only when the user types y."""
    custom_which = which is not None
    which = which or proc.which
    input_fn = input_fn or input
    call = call or proc.call
    node_version = node_version or proc.node_version
    found = which(name)
    if found:
        return found
    if name == "claude":
        found = proc.ensure_claude(which, input_fn, call, out, sys.platform)
        _record(proc, "app", "claude-code")
        return found
    pkg = PACKAGES[name]
    npm_ver = ""
    if pkg in POSTINSTALL_PACKAGES:
        if npm_version is not None:
            npm_ver = npm_version()
        elif not custom_which:
            npm_ver_fn = getattr(proc, "npm_version", None)
            if callable(npm_ver_fn):
                npm_ver = npm_ver_fn()
    hint_argv = npm_install_argv("npm", pkg, npm_ver)
    out(f"       {name} is not installed. To install it yourself: {' '.join(hint_argv)}")
    if flags.offline(os.environ):
        out("       Offline: nothing was installed. Run the command above when you are online, then run this again.")
        raise AgentSetupError(f"{name} is not installed (offline mode).")
    npm = which("npm")
    if not npm or not which("node"):
        _npm_missing(name, out)
    return _install_npm(name, pkg, npm, which, input_fn, call, node_version, out, proc,
                        install_argv=npm_install_argv(npm, pkg, npm_ver))


def write_config(name, model, base_url, *, files, home=None, window=None, source=None):
    """Merge our Ollama block into the agent's config. Plans every file first, so a broken file stops us
    before anything is written. A file whose parsed content would not change is left exactly as it is."""
    validate_model_tag(model)
    home = Path(home) if home else Path.home()
    if name == "claude":
        return Result(command=core_config.agent_command("claude", model))
    if name == "codex":
        notes = []
        if "11434" not in base_url:
            notes.append(f"codex --oss talks to Ollama on its default port (11434); {base_url} is not used by it.")
        return Result(command=core_config.agent_command("codex", model), notes=notes)
    plans = []
    for path, merge in core_config.targets(name, home, window, OPENCODE_SCHEMA, source):
        data, text = files.load(path)
        before = json.loads(text) if text is not None else None
        merge(data, model, base_url, path)
        plans.append((path, text is not None, data != before, data))
    changed = False
    for path, existed, differs, data in plans:
        if differs:
            backup = Path(str(path) + BACKUP_SUFFIX)
            if existed and not backup.exists():
                files.copy2(path, backup)
            files.atomic_write(path, core_config.render_json(data))
            _record(files, "config", path, backup=backup if existed else None)
            changed = True
    return Result(command=core_config.agent_command(name, model), files=[p for p, *_ in plans], changed=changed)


def _within(path, root):
    """True when `path` is `root` or anything under it."""
    return any(core_config.same_folder(folder, root) for folder in (path, *path.parents))


def resolve_workspace(arg, cwd, project_dir, *, mkdir, out=print):
    """The folder the agent works in, and one printed line that says which.

    --workspace wins. With no flag it is the folder the command was run from, except inside this repo's own
    folder (run.sh and run.bat always cd there first): then it is <repo>/workspace, the same folder the SDK shell
    uses, so a new agent cannot start out editing homeport itself.
    """
    if arg:
        path = Path(arg).expanduser()
        path = (path if path.is_absolute() else Path(cwd) / path).resolve()
        if not path.exists():
            raise AgentSetupError(f"The --workspace folder was not found: {path}. We never create your project "
                                  "folder for you. Check the path, or create it first.")
        if not path.is_dir():
            raise AgentSetupError(f"The --workspace path is a file, not a folder: {path}")
        out(f"       Folder   : {path} (from --workspace)")
        return str(path)
    here = Path(cwd).resolve()
    repo = Path(project_dir).resolve()
    if _within(here, repo) and not _within(here, repo / "workspace"):
        path = repo / "workspace"
        mkdir(path)
        out(f"       Folder   : {path} (you ran this inside homeport, so the agent works in its "
            "workspace/ folder and not on this repo's own files. To use your own project, add "
            "--workspace <path to your project>)")
        return str(path)
    out(f"       Folder   : {here} (the folder you ran this from)")
    return str(here)


def once(fn):
    """A zero-argument callable that calls `fn` the first time only (one probe per process, not one per read)."""
    cache = []

    def read():
        if not cache:
            cache.append(fn())
        return cache[0]
    return read


def live_window(model, base_url, environ, *, base_default, ollama, live, profile):
    """(tokens, source) for the window Ollama really runs, read now. `profile()` gives the GPU profile (read once)."""
    root = core_config.claude_base_url(base_url, base_default)
    rows = live.loaded_models(root)
    vram = profile()["vram_gb"]
    return context_guard.real_window(rows, model, environ.get("OLLAMA_CONTEXT_LENGTH"), vram,
                                     ollama.show(model, root))


def window_target(model, base_url, environ, *, base_default, ollama, live, hw):
    """(target, trained max) for this model on this GPU. target 0: no window fits; None: a reading is missing."""
    root = core_config.claude_base_url(base_url, base_default)
    shown = ollama.show(model, root)
    info = ollama.installed_info(root)
    name = (model or "").strip().lower()
    row = info.get(name) or info.get(f"{name}:latest") or {}
    weight = row["size_gb"] * 1e9 if row.get("size_gb") else None
    loaded_rows = [r for r in live.loaded_models(root) if context_guard.same_model(r.get("name"), model)]
    loaded = sum(r.get("size_vram") or 0 for r in loaded_rows if isinstance(r.get("size_vram"), int))
    loaded_size = sum(r.get("size") or 0 for r in loaded_rows if isinstance(r.get("size"), int))
    if loaded and loaded_size:
        weight = min(weight, loaded_size) if weight else loaded_size
    elif weight and not loaded:
        weight -= window_fit.off_card_bytes(ollama.show(model, root, verbose=True))
    free, known = hw.get_free_vram_gb()
    trained = context_guard.trained_max(shown)
    per_token = window_fit.kv_bytes_per_token((shown or {}).get("model_info"), environ.get("OLLAMA_KV_CACHE_TYPE"))
    room = window_fit.room_gib(free, weight, loaded) if known else None
    return window_fit.target_window(room, per_token, trained), trained


def offer_vscode(result, model, base_url, workspace, *, base_default, ollama, vscode_files, user_dirs, input_fn, out):
    """After the stage-4 banner: offer to give VS Code Chat the real window. Steps: agl.app.vscode_chat."""

    def tools_of(url, name):
        root = core_config.claude_base_url(url, base_default)
        found = ollama.lookup(ollama.installed_details(root), name)
        return "tools" in ((found or {}).get("caps") or [])

    vscode_chat.offer(result, model, core_config.claude_base_url(base_url, base_default), workspace,
                      user_dirs=user_dirs, tools_of=tools_of, files=vscode_files, input_fn=input_fn, out=out)


def offer_window_copy(model, target, *, create, find=None, input_fn=None, out=print):
    """Stage 4: offer a copy of the model with the target window (agl.app.window_offer). Returns the new tag or None."""
    return window_offer.offer(model, target, create=create, find=find, input_fn=input_fn or input, out=out)


def offer_checkpoint(workspace, app, *, files, input_fn=None, out=print):
    """After the VS Code offer: offer the checkpoint file and pointer blocks for the chosen app (agl.app.checkpoint_offer)."""
    checkpoint_offer.offer(workspace, app=app, files=files, is_tracked=files.git_tracks,
                           input_fn=input_fn or input, out=out)

