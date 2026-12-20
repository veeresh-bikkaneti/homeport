"""The setup record: one line for each thing setup made or changed outside the repo and its data folder.

Uninstall reads it to remove exactly those things and leave everything that was there before. A line is
written at the moment of the change, by the code that makes it. Kinds:
  model  an Ollama model Homeport pulled or created (a -ctx or -cpu copy)
  npm    a global npm package Homeport installed
  app    a program Homeport installed (ollama, python, claude-code)
  config a settings file Homeport wrote: backup names the copy of the old file, or None when the file was new
  folder a folder Homeport created (for example ~/.claude-local)
  env    a user environment variable Homeport set (backup holds the old value, omitted when previously unset)
Recording never raises: a setup step must not fail because the record could not be written.
Only a run started by a launcher (run.bat, run.ps1, run.sh) records: they set HOMEPORT_SETUP_RECORD=1. Tests and
direct `python run.py` runs write nothing, so a test never leaves a record in the real data folder.
"""
import datetime
import json
import os

from agl.platform import userdata

RECORD_NAME = "setup-record.jsonl"
SWITCH = "HOMEPORT_SETUP_RECORD"
KINDS = ("model", "npm", "app", "config", "folder", "env")


def record_path(data_dir=None):
    return os.path.join(str(data_dir if data_dir is not None else userdata.data_dir()), RECORD_NAME)


def record_setup(kind, target, *, backup=None, data_dir=None, env=None):
    """Append one line. Unknown kinds, blank targets, and runs without the launcher's switch are ignored."""
    if (os.environ if env is None else env).get(SWITCH) != "1":
        return
    if kind not in KINDS or not str(target or "").strip():
        return
    line = {"kind": kind, "target": str(target),
            "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    if backup is not None:
        line["backup"] = str(backup)
    path = record_path(data_dir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
    except OSError:
        pass


def start_record(data_dir=None, env=None):
    """Create an empty record at the start of a launcher's first run, so an install that adds nothing outside
    the repo still has a record. Uninstall treats a missing record as an older install and removes less."""
    if (os.environ if env is None else env).get(SWITCH) != "1":
        return
    path = record_path(data_dir)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8"):
            pass
    except OSError:
        pass


def read_record(data_dir=None):
    """Every valid line, oldest first. None when there is no record file (an install made before it existed)."""
    path = record_path(data_dir)
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return None
    except OSError:
        return []
    entries = []
    for text in lines:
        try:
            item = json.loads(text)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("kind") in KINDS and item.get("target"):
            entries.append(item)
    return entries
