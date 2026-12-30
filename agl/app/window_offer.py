"""Stage 4's copy offer (docs/mockups/real-window.md): one question, and on a yes a copy of the model with a
bigger num_ctx. The copy reuses the weights; nothing is pulled.

Only `y` or `yes` goes on. Anything else, end of input included, keeps the model and writes nothing.
`create(tag, new_tag, num_ctx)` is injected: it returns None on success or the error text. `find(tag)` is
too: the model's /api/show dict, None when there is no such model, an exception when Ollama can't say. A copy
that already exists is reused, and replaced only on a yes that names what will be lost. Every message goes
through `out`.
"""

from agl.core import context_guard, window_fit

INDENT = "  "
FALLBACK_REASON = "the create command failed"


def _yes(input_fn, prompt):
    try:
        answer = input_fn(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in ("y", "yes")


def _reason(error):
    """The error cut to one short line, or the fallback when it is empty."""
    lines = [ln.strip() for ln in str(error or "").splitlines() if ln.strip()]
    text = lines[-1] if lines else FALLBACK_REASON
    text = text.rstrip(".")
    return text if len(text) <= 55 else text[:52].rstrip() + "..."


def window_of(tag, shown):
    """The num_ctx the model itself sets, or None."""
    tokens, source = context_guard.real_window([], tag, None, None, shown)
    return tokens if source == "model" else None


def _settings(shown):
    params = shown.get("parameters")
    lines = params.splitlines() if isinstance(params, str) else []
    return [" ".join(ln.split()) for ln in lines if ln.strip() and ln.split()[0] != "num_ctx"]


def _losses(copy, base, window):
    """What the copy has that a fresh one from `base` would not."""
    lost = [f"its {window:,} token window"] if window else []
    lost += [ln for ln in _settings(copy) if ln not in _settings(base)]
    for key, name in (("system", "system prompt"), ("template", "template")):
        if copy.get(key) and copy.get(key) != base.get(key):
            lost.append(name)
    return ", ".join(lost) or "its settings"


def _reuse(tag, new_tag, target, copy, *, create, find, input_fn, out):
    window = window_of(new_tag, copy)
    size = f", with {window_fit.article(window)} {window:,} token window" if window else ""
    out(f"{INDENT}You already have {new_tag}{size}. Using it.")
    if window and window >= target:
        return new_tag
    lost = _losses(copy, find(tag) or {}, window)
    if not _yes(input_fn, f"{INDENT}Replace it with a {target // 1000}K copy? It loses {lost}. [y/N] "):
        return new_tag
    error = create(tag, new_tag, target, replace=True)
    if error is not None:
        out(f"{INDENT}Could not replace {new_tag}. Reason: {_reason(error)}.")
    else:
        out(f"{INDENT}Replaced {new_tag}. It now has {window_fit.article(target)} {target:,} token window.")
    return new_tag


def offer(tag, target, *, create, input_fn, out, find=None):
    """Ask once. Returns the copy's tag after it is made or reused, else None."""
    new_tag = window_fit.copy_name(tag, target)
    try:
        copy = find(new_tag) if find and new_tag != tag else None
        if copy is not None:
            return _reuse(tag, new_tag, target, copy, create=create, find=find, input_fn=input_fn, out=out)
    except Exception:
        out(f"{INDENT}Could not check for {new_tag}. Keeping {tag}.")
        return None
    question = f"{INDENT}Make {window_fit.article(target)} {target // 1000}K copy now? It reuses your weights. No download. [y/N] "
    if not _yes(input_fn, question):
        out(f"{INDENT}Keeping {tag}. I'll offer the copy again next start.")
        return None
    error = create(tag, new_tag, target)
    if error is not None:
        out(f"{INDENT}Could not make {new_tag}. Keeping {tag}.")
        out(f"{INDENT}Reason: {_reason(error)}. Nothing was downloaded.")
        return None
    out(f"{INDENT}Made {new_tag}. It uses the weights you already have.")
    out(f"{INDENT}This run will use {new_tag}, with {window_fit.article(target)} {target:,} token window.")
    return new_tag
