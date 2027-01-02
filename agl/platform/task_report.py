"""Describe what a --task run changed in the workspace. Standard library only.

The pure report functions (summarize, deleted, render) live at agl.core.task_report and are re-exported
here; the disk-touching helpers live below.
"""
import hashlib
import os

from agl.core import task_report as core_task_report
from agl.core.task_report import deleted, render, summarize  # noqa: F401

HASH_CAP = 64 * 1024 * 1024  # ponytail: bigger files fall back to (size, mtime); fine for agent-written text


def snapshot(workspace_dir):
    """Map each file's relative path to a fingerprint: (size, sha256). Touch-only edits don't change it."""
    files = {}
    for root, _, names in os.walk(workspace_dir):
        for name in names:
            path = os.path.join(root, name)
            try:
                stat = os.stat(path)
                if stat.st_size <= HASH_CAP:
                    with open(path, "rb") as f:
                        fp = (stat.st_size, hashlib.sha256(f.read()).hexdigest())
                else:
                    fp = (stat.st_size, stat.st_mtime_ns)
            except OSError:
                continue  # vanished or unreadable mid-walk
            files[os.path.relpath(path, workspace_dir)] = fp
    return files


def set_aside(path):
    """Move a leftover demo file to <path>.prev so the SDK can create it fresh (it refuses to create over a file)."""
    if os.path.isfile(path):
        copy, n = path + ".prev", 1
        while os.path.exists(copy):  # an older copy may be the only one of someone's file
            n += 1
            copy = f"{path}.prev{n}"
        os.replace(path, copy)


def demo_page_ok(path):
    """True when the demo file exists, holds a dark-mode toggle, and has no external-origin references."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return core_task_report.demo_html_safe(f.read())
    except OSError:
        return False


def ensure_demo_csp(path):
    """Add a strict Content-Security-Policy meta tag to the demo page if missing."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            html = f.read()
        updated = core_task_report.inject_demo_csp(html)
        if updated != html:
            with open(path, "w", encoding="utf-8") as f:
                f.write(updated)
    except OSError:
        pass
