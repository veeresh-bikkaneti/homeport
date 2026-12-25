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

CTX_COPY = re.compile(r"(-ctx[0-9]+k|-cpu)(:latest)?$")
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


def _same_path(a, b):
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def _envs(record):
    """The first line for each env var decides: a backup key means restore that old value; none means delete it."""
    first = {}
    for e in record:
        if e["kind"] != "env":
            continue
        name = e["target"]
        if name not in first:
            first[name] = ("backup" in e, e.get("backup"))
    return [(name, has_old, old_val) for name, (has_old, old_val) in first.items()]


def _from_record(record, home, project_dir, data_dir=None):
    newest = list(reversed(record))
    restore, remove = _configs(record, home, project_dir)
    all_folders = [e["target"] for e in newest if e["kind"] == "folder"]
    owns_data_dir = bool(data_dir) and any(_same_path(f, data_dir) for f in all_folders)
    folders = _unique(f for f in all_folders
                      if _safe_place(f, home, project_dir)
                      and not (data_dir and _same_path(f, data_dir)))
    return {
        "models": _unique(e["target"] for e in newest if e["kind"] == "model"),
        "npm": _unique(e["target"] for e in newest if e["kind"] == "npm"),
        "restore": restore,
        "remove": remove,
        "folders": folders,
        "apps": _unique(e["target"] for e in newest if e["kind"] == "app"),
        "envs": _envs(record),
        "models_dir": _marked(os.path.join(str(data_dir), "models")) if data_dir else None,
        "owns_data_dir": owns_data_dir,
    }


def plan(record, *, home, project_dir, tags=(), data_dir=None):
    """The plan as a dict of lists. record is None for an install made before the setup record existed."""
    if record is not None:
        return _from_record(record, home, project_dir, data_dir=data_dir)
    folder = os.path.join(str(home), CLAUDE_LOCAL)
    legacy_folder = [folder] if os.path.isfile(os.path.join(folder, COPY_MARKER)) else []
    # No record: nothing shows which models this install made, so none is removed. -ctx copies are only listed.
    return {"models": [], "npm": [], "restore": [], "remove": [], "folders": legacy_folder, "apps": [],
            "envs": [], "owns_data_dir": False,
            "listed_models": [t for t in tags if CTX_COPY.search(t)]}


def preview_lines(p):
    lines = []
    lines += [f"  Ollama model Homeport made or downloaded: {t}" for t in p["models"]]
    if p.get("models_dir"):
        lines.append(f"  Models folder, only if no other model is left in it: {p['models_dir']}")
    lines += [f"  npm package Homeport installed: {n}" for n in p["npm"]]
    lines += [f"  Settings Homeport changed, put back as they were: {t}" for t, _b in p["restore"]]
    lines += [f"  Settings file Homeport created: {t}" for t in p["remove"]]
    lines += [f"  Folder Homeport created: {f}" for f in p["folders"]]
    for name, has_old, _old in p.get("envs", ()):
        if has_old:
            lines.append(f"  Environment variable Homeport set, put back to its old value: {name}")
        else:
            lines.append(f"  Environment variable Homeport set, removed: {name}")
    if OLLAMA_APP in p["apps"]:
        lines.append("  Ollama itself (Homeport installed it), after its models above")
    return lines


def manual_lines(p):
    """The lines for what this uninstall cannot remove itself (programs that run it), and, for an install with
    no record, the -ctx model copies that may be Homeport's: removing a model is the user's call then."""
    lines = [f"  {name}: {MANUAL_APPS[name]}" for name in p["apps"] if name in MANUAL_APPS]
    return lines + [f"  A context copy Homeport may have made: ollama rm {t}" for t in p.get("listed_models", [])]


MODELS_MARKER = ".homeport-setup"  # in the data folder: setup found models/ new or empty


def _marked(folder):
    return folder if os.path.isfile(os.path.join(os.path.dirname(folder), MODELS_MARKER)) else None


def _unreadable(error):
    raise error


def _drop_mark(mark):
    try:
        os.remove(mark)
    except FileNotFoundError:
        pass  # the data folder, mark and all, went with the folders above


def _linked(folder):
    return os.path.islink(folder) or getattr(os.path, "isjunction", lambda _f: False)(folder)


def _remove_models_folder(folder, system, out):
    """Remove the models folder setup created, once no model is left in it. Returns what could not be removed."""
    if not folder:
        return []
    mark = os.path.join(os.path.dirname(folder), MODELS_MARKER)
    if not os.path.isdir(folder):
        _drop_mark(mark)
        return []
    try:
        records = ("manifests", "manifests-v2", "metadata")  # Ollama 0.40 added the last two
        blobs = os.path.join(folder, "blobs")
        keep = (_linked(folder) or not set(os.listdir(folder)) <= {"blobs", *records}
                or any(files for name in records if os.path.isdir(os.path.join(folder, name))
                       for _, _, files in os.walk(os.path.join(folder, name), onerror=_unreadable))
                or os.path.isdir(blobs) and bool(os.listdir(blobs)))
    except OSError:
        keep = True
    if keep:
        _drop_mark(mark)  # the folder is the user's now: no mark left behind
        out(f"Kept {folder}: it still holds model files or something Homeport did not add.")
        return []
    if not system.remove_path(folder):
        return [folder]
    _drop_mark(mark)
    return []


def apply(p, system, out):
    """Run the plan. Returns a description for each thing that could not be removed."""
    present = set(system.ollama_tags()) if p["models"] else set()
    failed = [f"Ollama model {t}" for t in p["models"] if t in present and not system.ollama_rm(t)]
    failed += [f"npm package {n}" for n in p["npm"] if not system.npm_uninstall(n)]
    failed += [str(t) for t, b in p["restore"] if os.path.exists(b) and not system.restore_config(t, b)]
    failed += [str(t) for t in p["remove"] if os.path.lexists(t) and not system.remove_path(t)]
    failed += [str(f) for f in p["folders"] if os.path.lexists(f) and not system.remove_path(f)]
    restore_env = getattr(system, "restore_env", None)
    if restore_env is not None:
        failed += [f"environment variable {name}" for name, has_old, old_val in p.get("envs", ())
                   if not restore_env(name, old_val if has_old else None)]
    if OLLAMA_APP in p["apps"] and not system.winget_uninstall(OLLAMA_WINGET_ID):
        failed.append("Ollama (winget uninstall -e --id Ollama.Ollama --source winget)")
    failed += _remove_models_folder(p.get("models_dir"), system, out)
    if failed:
        out("These could not be removed; remove them by hand:")
        for item in failed:
            out(f"  {item}")
    return failed
