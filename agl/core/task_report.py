"""The pure half of "describe what a --task run changed in the workspace".

The parts that touch the disk (snapshot, set_aside, demo_page_ok) stayed at the root
task_report.py until Phase 4. Standard library only.
"""
import posixpath
import re

DEMO_CSP = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; font-src data:;"
_EXTERNAL_ORIGIN_RE = re.compile(
    r"(?:"
    r"\b(?:src|href|action|formaction)\s*=\s*['\"]?\s*(?:https?:)?//"
    r"|@import\s+(?:url\s*\(\s*)?['\"]?\s*(?:https?:)?//"
    r"|url\s*\(\s*['\"]?\s*(?:https?:)?//"
    r"|\b(?:fetch|WebSocket|EventSource|XMLHttpRequest)\b[^\n;]*?(?:https?:|wss?:|//)"
    r"|<base\b"
    r")",
    re.IGNORECASE,
)
_HEAD_TAG_RE = re.compile(r"<head\b[^>]*>", re.IGNORECASE)


def demo_html_safe(html):
    """True when `html` has a dark-mode toggle and no external-origin URLs or network calls."""
    if not isinstance(html, str) or "dark" not in html.lower():
        return False
    return not _EXTERNAL_ORIGIN_RE.search(html)


def inject_demo_csp(html):
    """Insert a strict Content-Security-Policy meta tag if not already present."""
    if "Content-Security-Policy" in html:
        return html
    meta = f'<meta http-equiv="Content-Security-Policy" content="{DEMO_CSP}">'
    match = _HEAD_TAG_RE.search(html)
    if match:
        idx = match.end()
        return html[:idx] + "\n  " + meta + html[idx:]
    return meta + "\n" + html


def summarize(before, after):
    """Return (created, changed) relative paths, sorted."""
    created = sorted(f for f in after if f not in before)
    changed = sorted(f for f in after if f in before and after[f] != before[f])
    return created, changed


def deleted(before, after):
    """Relative paths present before and gone after, sorted."""
    return sorted(f for f in before if f not in after)


def render(workspace_dir, files, created, changed, removed=()):
    """Lines to print after a task. Say 'completed' only when a file was created or changed."""
    wrote = bool(created or changed or removed)
    head = (f"✅ Task completed. Created {len(created)}, changed {len(changed)}." + (f" Deleted {len(removed)}." if removed else "") if wrote
            else "⚠️ The agent finished, but it created or changed no files.")
    lines = ["=" * 76, head, f"Workspace files ({len(files)}):"]
    if removed:
        lines.append(f"Deleted {len(removed)}: " + ", ".join(removed))
    lines += [f"   \U0001F4C1 {posixpath.join(workspace_dir, f)}" for f in files]
    if not wrote:
        lines += ["Small local models sometimes answer without writing anything.",
                  "If you expected a file, run the same command again, or name the file in your task."]
    lines.append("=" * 76)
    return lines
