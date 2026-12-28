"""Files for the live tool probe: the throw-away folder, the seed file, the two tools' file work and the output read.

The app layer gets this module as its `files` collaborator, so every call goes through `tempfile.mkdtemp` at call
time and tests can spy on it.
"""
import os
import shutil
import tempfile

from agl.core import paths, probe_rules


def make_folder():
    return tempfile.mkdtemp(prefix="antigravity-probe-")


def remove_folder(folder):
    shutil.rmtree(folder, ignore_errors=True)


def write_seed(folder, marker):
    with open(os.path.join(folder, "seed.md"), "w", encoding="utf-8", newline="") as f:
        f.write(f"MARKER={marker}")


def read_output(folder):
    """What the model wrote to output.md, or None when the file is not there or cannot be read."""
    try:
        with open(os.path.join(folder, "output.md"), encoding="utf-8", newline="") as f:
            return f.read()
    except OSError:
        return None


def inside(folder, path):
    """The real path of `path` under `folder`, or None when it would land outside (absolute, .., symlink tricks).

    Differs from `paths.is_real_under` by pre-rejecting non-relative paths via `clean_path` and returning
    the resolved path string rather than a bool.
    """
    rel = probe_rules.clean_path(path)
    if rel is None:
        return None
    root = os.path.realpath(folder)
    target = os.path.realpath(os.path.join(root, rel))
    return target if paths.is_real_under(target, root) else None


def run_tool(folder, name, args):
    """Run one tool inside the folder. Returns (result text, outside_path flag)."""
    if name not in ("read_file", "write_file") or args is None:
        return "error: unknown tool or bad arguments", False
    target = inside(folder, args.get("path"))
    if target is None:
        return "", True
    if name == "read_file":
        return _read(target), False
    return _write(target, args.get("content")), False


def _read(target):
    try:
        with open(target, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return "error: no such file"


def _write(target, content):
    if not isinstance(content, str):
        return "error: content must be text"
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as f:
            f.write(content)
    except OSError:
        return "error: could not write"
    return "ok"
