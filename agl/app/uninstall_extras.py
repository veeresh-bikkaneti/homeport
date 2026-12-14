"""What uninstall removes outside the repo and its data folder: the setup record's lines, turned into a plan.

agl/platform/setup_record.py writes one line for each model, npm package, program, settings file or folder
setup made or changed. plan() reads those lines; with no record (an install made before the record existed)
it falls back to what is Homeport's by name: ~/.claude-local with its copy marker, and -ctx model copies.
Nothing that was on the machine before setup is in the plan, so nothing of the user's is touched.
apply() runs the plan through the injected `system` (agl/platform/uninstall_ops.py).
"""
import os
import re

from agl.core.paths import is_under

CTX_COPY = re.compile(r"-ctx[0-9]+k(:latest)?$")
CLAUDE_LOCAL = ".claude-local"
from agl.app.agent_claude import COPY_MARKER
OLLAMA_APP = "ollama"
OLLAMA_WINGET_ID = "Ollama.Ollama"
# Programs uninstall cannot remove itself, with the exact line the user runs.
MANUAL_APPS = {
    "python": "winget uninstall -e --id Python.Python.3.12 --source winget   (Python runs this uninstall, so it cannot remove itself)",
    "claude-code": "see https://code.claude.com/docs/en/setup#uninstall-claude-code   (Claude Code's own steps)",
}


def _unique(items):
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _safe_place(path, home, project_dir):
    """A file or folder uninstall may remove: never home, a folder holding home or the repo, or a drive root."""
    text = os.path.abspath(str(path))
    if len(text.replace("\\", "/").rstrip("/").split("/")) < 3:
        return False
    home, repo = os.path.abspath(str(home)), os.path.abspath(str(project_dir))
    return not (is_under(home, text) or is_under(repo, text))


def _configs(record, home, project_dir):
    """The first line for a file decides: a backup then means the file was the user's (put it back); no backup
    means Homeport created it (remove it, with any backup a later run made of Homeport's own version)."""
    first, later_backups = {}, []
    for e in record:
        if e["kind"] != "config":
            continue
        if e["target"] in first:
            later_backups.append(e.get("backup"))
        else:
            first[e["target"]] = e.get("backup")
    restore = [(t, b) for t, b in first.items() if b]
    created = [t for t, b in first.items() if not b]
    remove = created + [b for b in later_backups if b and b not in dict(restore).values()]
    return restore, [p for p in _unique(remove) if _safe_place(p, home, project_dir)]


def _from_record(record, home, project_dir):
    newest = list(reversed(record))
    restore, remove = _configs(record, home, project_dir)
    return {
        "models": _unique(e["target"] for e in newest if e["kind"] == "model"),
        "npm": _unique(e["target"] for e in newest if e["kind"] == "npm"),
        "restore": restore,
        "remove": remove,
        "folders": _unique(e["target"] for e in newest
                           if e["kind"] == "folder" and _safe_place(e["target"], home, project_dir)),
        "apps": _unique(e["target"] for e in newest if e["kind"] == "app"),
    }


def plan(record, *, home, project_dir, tags=()):
    """The plan as a dict of lists. record is None for an install made before the setup record existed."""
    if record is not None:
        return _from_record(record, home, project_dir)
    folder = os.path.join(str(home), CLAUDE_LOCAL)
    legacy_folder = [folder] if os.path.isfile(os.path.join(folder, COPY_MARKER)) else []
    # No record: nothing shows which models this install made, so none is removed. -ctx copies are only listed.
    return {"models": [], "npm": [], "restore": [], "remove": [], "folders": legacy_folder, "apps": [],
            "listed_models": [t for t in tags if CTX_COPY.search(t)]}


def preview_lines(p):
    lines = []
    lines += [f"  Ollama model Homeport made or downloaded: {t}" for t in p["models"]]
    lines += [f"  npm package Homeport installed: {n}" for n in p["npm"]]
    lines += [f"  Settings Homeport changed, put back as they were: {t}" for t, _b in p["restore"]]
    lines += [f"  Settings file Homeport created: {t}" for t in p["remove"]]
    lines += [f"  Folder Homeport created: {f}" for f in p["folders"]]
    if OLLAMA_APP in p["apps"]:
        lines.append("  Ollama itself (Homeport installed it), after its models above")
    return lines


def manual_lines(p):
    """The lines for what this uninstall cannot remove itself (programs that run it), and, for an install with
    no record, the -ctx model copies that may be Homeport's: removing a model is the user's call then."""
    lines = [f"  {name}: {MANUAL_APPS[name]}" for name in p["apps"] if name in MANUAL_APPS]
    return lines + [f"  A context copy Homeport may have made: ollama rm {t}" for t in p.get("listed_models", [])]


def apply(p, system, out):
    """Run the plan. Returns a description for each thing that could not be removed."""
    present = set(system.ollama_tags()) if p["models"] else set()
    failed = [f"Ollama model {t}" for t in p["models"] if t in present and not system.ollama_rm(t)]
    failed += [f"npm package {n}" for n in p["npm"] if not system.npm_uninstall(n)]
    failed += [str(t) for t, b in p["restore"] if os.path.exists(b) and not system.restore_config(t, b)]
    failed += [str(t) for t in p["remove"] if os.path.lexists(t) and not system.remove_path(t)]
    failed += [str(f) for f in p["folders"] if os.path.lexists(f) and not system.remove_path(f)]
    if OLLAMA_APP in p["apps"] and not system.winget_uninstall(OLLAMA_WINGET_ID):
        failed.append("Ollama (winget uninstall -e --id Ollama.Ollama --source winget)")
    if failed:
        out("These could not be removed; remove them by hand:")
        for item in failed:
            out(f"  {item}")
    return failed
