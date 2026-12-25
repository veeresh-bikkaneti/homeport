"""The NEWER THAN YOURS rows and the remove-older-models prompts (issue #331). Only the word yes removes."""
from agl.core import capabilities
from agl.core.menu import _norm

FIT_WORDS = {"gpu": "fits your card", "split": "part on CPU", "too big": "too big"}
NOTHING = "  Nothing to remove: no installed model has a newer replacement installed."


def row_line(number, row, num_w):
    size = f"{row['size_gb']:.1f} GB" if row.get("size_gb") else "size unknown"
    caps = capabilities.format_badges(row.get("badges")) or ""
    old = ", ".join(row.get("replaces") or ())
    return (f"    {number:>{num_w}}  {row['tag']:<20} {size:>8}   {FIT_WORDS.get(row.get('fit'), ''):<16}"
            f"{caps:<10} newer than {old}").rstrip()


def _space(older, short=False):
    """What removing one frees. "up to": Ollama models can share files."""
    if older.shared_with:
        names = ", ".join(older.shared_with)
        return "shared, frees little" if short else f"frees little (shared with {names})"
    gb = older.freed_gb if older.freed_gb is not None else older.size_gb
    if gb is None:
        return "space unknown" if short else "frees an unknown amount"
    return f"up to {round(gb, 1):g} GB" if short else f"frees up to {round(gb, 1):g} GB"


def _list_line(number, older, width):
    space = _space(older)
    if older.shared_with:
        space = f"frees little: shared with {', '.join(older.shared_with)}"
    return f"    {number}  {older.name:<{width}}  {space:<28}   replaced by {older.replacement}"


def _ask(input_fn, prompt):
    try:
        return input_fn(prompt)
    except EOFError:
        return ""


def offer_removal(session, protected, input_fn=None, out=print, only_if_replaced_by=None):
    """List the older models and remove what the user confirms. Returns the names removed.
    With `only_if_replaced_by` (a fresh download) it stays silent unless that model replaces something."""
    input_fn = input_fn or input  # looked up now, so a test can swap it
    rows = session.older(protected)
    if rows is None:
        return []
    if only_if_replaced_by and _norm(only_if_replaced_by) not in {_norm(o.replacement) for o in rows}:
        return []
    if not rows:
        out(NOTHING)
        return []
    width = max(len(o.name) for o in rows)
    out("")
    out("  OLDER MODELS (a newer one is installed)")
    for i, older in enumerate(rows, 1):
        out(_list_line(i, older, width))
    out("")
    span = "1" if len(rows) == 1 else f"1-{len(rows)}"
    out(f"  [{span}] remove one   [a] remove all older   [Enter] keep everything")
    answer = _ask(input_fn, "  > ").strip().lower()
    if answer == "a":
        chosen = _confirm_all(session, rows, width, input_fn, out)
    elif answer.isascii() and answer.isdigit() and len(answer) <= 3 and 1 <= int(answer) <= len(rows):
        chosen = _confirm_one(rows[int(answer) - 1], input_fn)
    else:
        chosen = []
    if not chosen:
        out("  Nothing removed.")
    return [older.name for older in chosen if session.remove(older.name, protected)]


def _confirm_one(older, input_fn):
    answer = _ask(input_fn, f"  Remove {older.name}? It {_space(older)}. This cannot be undone. Type yes: ")
    return [older] if answer == "yes" else []


def _confirm_all(session, rows, width, input_fn, out):
    out("  These will be removed:")
    for older in rows:
        out(f"    {older.name:<{width}}  {_space(older, short=True)}")
    total = session.total_gb([o.name for o in rows])
    lead = "" if total is None else f"Total: up to {round(total, 1):g} GB. "
    answer = _ask(input_fn, f"  {lead}This cannot be undone. Type yes to remove all {len(rows)}: ")
    return rows if answer == "yes" else []
