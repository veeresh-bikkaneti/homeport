"""The terminal model menu: rows, the printed list and the search picker. Standard library and agl.core only.

Moved here from model_wizard.py, which re-exports these names: the render group, then the answer loop.
"""
import os
import re

from agl.core import capabilities, flags
from agl.ui import menu_cursor, newer_menu
from agl.core import menu as core_menu
from agl.core.menu import (
    SPEED_FIT,
    TAG_RE,
    CATALOG_VERIFIED,
    MEDIA_ROW_TAG,
    MORE_ROW_TAG,
    _is_pick,
    _is_repo_id,
    _media_row,
    _norm,
    _visible,
    _word,
    is_hf_tag,
)

MAX_PICK_DIGITS = 6


FIT_TEXT = {"gpu": "fits in GPU", "split": "part on CPU", "too big": "too big"}
LEGEND = "Fast = fits in your graphics card · Moderate = part on CPU · Slow = mostly CPU (estimate from size and memory)"
_SPEED_FIT = SPEED_FIT
_TAG_COL = 20


def _plain():
    from agl.ui.banner import is_plain
    return bool(is_plain())


def _sep(plain):
    return "  -  " if plain else "  \u00b7  "


def _gb_text(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number == 0:
        return None
    if number == int(number):
        return str(int(number))
    return f"{number:.1f}".rstrip("0").rstrip(".")


def _hardware_line(hardware, plain):
    if not hardware:
        return None
    try:
        vram, ram = hardware
    except (TypeError, ValueError):
        return None
    parts = []
    if flags.cpu_only(os.environ):
        parts.append("CPU only (--cpu)")
    else:
        vram_txt = _gb_text(vram)
        if vram_txt:
            parts.append(f"Your graphics card: {vram_txt} GB")
    ram_txt = _gb_text(ram)
    if ram_txt:
        parts.append(f"memory: {ram_txt} GB")
    if not parts:
        return None
    line = "  " + _sep(plain).join(parts)
    return f"{line}\n  {core_menu.CANNOT_CODE}" if core_menu.too_small_to_code(vram, ram) else line


def _pick_rows(menu):
    return [m for m in _visible(menu) if _is_pick(m)]


def _size_text(m):
    if not m.get("installed") and flags.offline(os.environ):
        return "size not checked (offline)"
    if m.get("size_gb") is None:
        return "" if m.get("installed") else "size unknown"
    gb = float(m["size_gb"])
    if m.get("size_source") == "estimate":
        return f"~{gb:.1f} GB est."
    return f"{gb:.1f} GB"


def _cap_text(m):
    word = _word(m)
    if word == "tools":
        return "edits files"
    if word == "chat only":
        return "chat only"
    return "unknown"


def _tail_text(m, current):
    note = m.get("note") or ""
    if current:
        word = "current"
    elif note.startswith("recommended"):
        word = "best fit"
    elif m.get("speed") == "Slow":
        word = "slow here"
    else:
        word = ""
    twin = m.get("twin") or ""
    if word and twin:
        return f"{word}   {twin}"
    return word or twin


def _row_line(i, m, default_tag, width, num_w=1, plain=None):
    """One row: number, tag, size, fit, capability, then current, best fit, or slow here."""
    if plain is None:
        plain = _plain()
    current = _norm(m.get("tag") or "") == _norm(default_tag or "")
    mark = ">" if plain else "\u25b8"
    prefix = f"  {mark} " if current else "    "
    tag = str(m.get("tag") or "")
    shown = tag if len(tag) > width else f"{tag:<{width}}"
    size = _size_text(m)
    size_field = (f" {size}" if len(tag) >= width else size) if len(size) >= 7 else f"{size:>7}"
    fit = "CPU only" if (flags.cpu_only(os.environ) and m.get("speed")) else _SPEED_FIT.get(m.get("speed") or "", "")
    cap = _cap_text(m)
    tail = _tail_text(m, current)
    line = f"{prefix}{int(i):>{num_w}}  {shown}{size_field}"
    if fit or cap or tail:
        line += "   " + f"{fit:<13}" + f"{cap:<13} " + tail
    return line.rstrip()


def _footer(default_tag, count, backend, plain, live=None, remove=False, newer=False, live_list=False):
    what = "a model id your server lists" if backend == "openai" else "any Ollama tag"
    letters = "" if backend == "openai" else ", m, i, h"
    if remove:
        letters += ", r (remove old models)"
    # the date is the built-in list's, so it is left off when rows were looked up just now
    checked = "Run" if newer or live_list else f"List checked {CATALOG_VERIFIED}; run"
    lines = [f"  Sizes and fit are estimates. {checked} --probe to test."]
    if live and count:
        arrows = "Up/Down" if plain else "\u2191\u2193"
        click = ", click or tap a row twice" if live == "mouse" else ""
        lines.append(f"  {arrows} or j/k and Enter{click}, or type 1-{count}{letters}, or {what}")
    elif default_tag:
        lines.append(f"  Enter keeps {default_tag}{_sep(plain)}or type 1-{count}{letters}, or {what}")
    elif count:
        lines.append(f"  Enter continues with the automatic pick{_sep(plain)}or type 1-{count}{letters}, or {what}")
    else:
        lines.append("  Enter continues with the automatic pick")
    return lines


def _non_chat_line(menu):
    names = [str(row.get("tag") or "") for row in menu if row.get("non_chat") and row.get("tag")]
    if not names:
        return None
    return "  Can't chat (hidden): " + ", ".join(names)


def _more_count(menu):
    return sum(1 for row in menu if row.get("hidden") and not row.get("media") and not row.get("non_chat"))


def _append_blocks(lines, blocks, order, default_tag, num_w, plain, rows_at):
    for title, rows in blocks:
        lines.append("")
        lines.append("  " + title)
        for row in rows:
            if rows_at is not None:
                rows_at.append((len(lines), order[id(row)]))
            lines.append(newer_menu.row_line(order[id(row)], row, num_w) if row.get("newer")
                         else _row_line(order[id(row)], row, default_tag, _TAG_COL, num_w, plain))


def render(menu, default_tag, backend="ollama", hardware=None, live=None, rows_at=None, remove=False, live_list=False):
    """The list as lines. Pass `rows_at` to learn which line holds which number: [(line index, number)]."""
    plain = _plain()
    picks = _pick_rows(menu)
    num_w = max(1, len(str(len(picks))))
    order = {id(row): index for index, row in enumerate(picks, 1)}
    lines = []
    hardware_line = _hardware_line(hardware, plain)
    if hardware_line:
        lines.append("")
        lines.append(hardware_line)
    installed = [row for row in picks if row.get("installed")]
    downloads = [row for row in picks if not row.get("installed") and not row.get("newer")]
    blocks = []
    if installed:
        blocks.append(("Loaded on your server" if backend == "openai" else "ON THIS PC", installed))
    if downloads:
        blocks.append(("WORTH DOWNLOADING", downloads))
    newer = [row for row in picks if row.get("newer")]
    if newer:
        blocks.append(("NEWER THAN YOURS", newer))
    _append_blocks(lines, blocks, order, default_tag, num_w, plain, rows_at)
    non_chat = _non_chat_line(menu)
    if non_chat:
        lines.append(non_chat)
    if backend != "openai":
        lines.append("")
        lines.append("  MORE")
        lines.append(f"    m  More downloads ({_more_count(menu)})    i  Image and video    h  Search Hugging Face")
    lines.append("")
    lines.extend(_footer(default_tag, len(picks), backend, plain, live, remove, bool(newer), live_list))
    return lines


def _search_size_text(r):
    """'  Q4_K_M 2.4 GB download' for a search row that was sized, '' when it was not."""
    if r.get("size_gb") is None:
        return ""
    approx = "~" if r.get("size_source") == "estimate" else ""
    quant = f"{r['quant']} " if r.get("quant") else ""
    tail = " (estimate)" if r.get("size_source") == "estimate" else ""
    return f"  {quant}{approx}{r['size_gb']:.1f} GB download{tail}"


def _search_pick(results, input_fn, out):
    """Show Hugging Face search results with their badges and let the user pick one. Returns hf.co/<repo> or None."""
    shown = [r for r in results if _is_repo_id(r.get("repo"))][:10]  # malformed repos are skipped before numbering
    for i, r in enumerate(shown, 1):
        badge_text = f"  ({capabilities.format_badges(r.get('badges'))})" if r.get("badges") else ""
        downloads = f"  {r['downloads']:,} downloads" if isinstance(r.get("downloads"), int) else ""
        out(f"       {i:>2}. {r['repo']}{badge_text}{downloads}{_search_size_text(r)}")
    out("       (a ? after a badge is a guess from the chat template; run python run.py --probe to check it)")
    try:
        raw = input_fn("       Pick a number, or Enter to go back > ").strip()
    except EOFError:
        return None
    if raw.isascii() and raw.isdigit() and len(raw) <= MAX_PICK_DIGITS and 1 <= int(raw) <= len(shown):
        return "hf.co/" + shown[int(raw) - 1]["repo"].lower()
    return None


def _gave_up(out, fallback, default_tag, default_label=None):
    """One line after three bad tries: which model we use instead, and why we stopped asking.
    `default_label` says what the default is ("current model" or "recommended pick"); the caller knows, we don't."""
    if not fallback:
        out("       No valid pick after 3 tries, using the automatic pick.")
        return
    if fallback == default_tag:
        label = default_label or "current model"
    else:
        label = "first option"
    out(f"       No valid pick after 3 tries, using {fallback} ({label}).")


def _note_how(how, ended):
    """Record how the picker ended, when the caller asked to know (choose passes its result dict)."""
    if how is not None:
        how["how"] = ended


def _ask_hf_tag(input_fn, out, fallback, search_fn=None, validate_fn=None, default_tag=None, default_label=None,
                how=None):
    """The Hugging Face row was picked: ask for a tag, or for words to search for. Blank returns the fallback.
    A tag that validate_fn rejects prints why and asks again. Three bad tries print one line and give the fallback."""
    prompt = "       hf.co tag (hf.co/user/repo:quant)" + (", or words to search for > " if search_fn else " > ")
    for _ in range(3):
        try:
            raw = input_fn(prompt).strip().lower()
        except EOFError:
            _note_how(how, "eof")
            return fallback
        if not raw:
            _note_how(how, "enter")
            return fallback
        if is_hf_tag(raw) and TAG_RE.match(raw):
            problem = validate_fn(raw) if validate_fn else None
            if problem is None:
                return raw
            out(problem)
            continue
        if search_fn and not is_hf_tag(raw) and raw not in YES_NO:
            results = search_fn(raw)
            if not results:
                out("       No GGUF models found (or Hugging Face could not be reached). Try other words.")
                continue
            picked = _search_pick(results, input_fn, out)
            if picked:
                problem = validate_fn(picked) if validate_fn else None
                if problem is None:
                    return picked
                out(problem)
            continue
        out("       That is not a Hugging Face tag. Use the form hf.co/user/repo:quant.")
    _gave_up(out, fallback, default_tag, default_label)
    _note_how(how, "gave_up")
    return fallback


YES_NO = {"y", "yes", "n", "no"}


def _sub_list(rows, out):
    """Print a numbered side list (more downloads, or media). The numbers restart at 1 inside it."""
    width = min(50, max([len(m["tag"]) for m in rows] or [0]))
    for i, m in enumerate(rows, 1):
        if m.get("media"):
            b = capabilities.format_badges(m.get("badges"))
            out(f"       {i:>2}. {m['tag']:<{width}}  {b + '  ' if b else ''}{m.get('note') or ''}".rstrip())
        else:
            out(_row_line(i, m, None, width))


def _more_pick(menu, input_fn, out, validate_fn):
    """The 'More downloads' side list. Returns a tag, or None for 'go back to the main list'."""
    rows = [m for m in menu if m.get("hidden") and not m.get("media") and not m.get("non_chat")]
    lines = []
    _sub_list(rows, lines.append)
    live = input_fn.menu if isinstance(input_fn, menu_cursor.KeyInput) else None
    if live:
        lines.append("       Move and press Enter to pick, or press Esc to go back")
    else:
        for line in lines:
            out(line)
    for _ in range(3):
        try:
            if live:
                raw = live(lines, [(i, i + 1) for i in range(len(rows))], 0, out)
            else:
                raw = input_fn("       Pick a number, or Enter to go back > ").strip()
        except EOFError:
            return None
        if not raw:
            return None
        if raw.isascii() and raw.isdigit() and len(raw) <= MAX_PICK_DIGITS and 1 <= int(raw) <= len(rows):
            problem = validate_fn(rows[int(raw) - 1]["tag"]) if validate_fn else None
            if problem is None:
                return rows[int(raw) - 1]["tag"]
            out(problem)
            continue
        out(f"       Pick 1 to {len(rows)}, or press Enter to go back.")
    return None


def _media_rows(row, menu):
    """Media rows for the side list: the ones already in the menu plus whatever the lazy loader finds now."""
    rows = [m for m in menu if m.get("media")]
    if row.get("loader"):
        known = set(row.get("known") or ())
        try:
            found = row["loader"]() or []
        except Exception:  # noqa: BLE001 - a failed lookup is an empty list, never a crash
            found = []
        for r in found:
            if isinstance(r, dict) and r.get("tag") and _norm(r["tag"]) not in known:
                known.add(_norm(r["tag"]))
                rows.append(_media_row(r))
    return rows


def _media_loop(row, menu, input_fn, out):
    """The 'Image and video models' side list. A number prints how to run that model and stays here.
    Enter goes back to the main list. None of this is a bad try."""
    rows = _media_rows(row, menu)
    if not rows:
        out("       No image or video models found (or Hugging Face could not be reached).")
        return
    out("       Image and video models. This tool does not run them, so none of these can be picked.")
    _sub_list(rows, out)
    wrong = 0
    while wrong < 3:
        try:
            raw = input_fn("       Type a number to see how to run it, or Enter to go back > ").strip()
        except EOFError:
            return
        if not raw:
            return
        if raw.isascii() and raw.isdigit() and len(raw) <= MAX_PICK_DIGITS and 1 <= int(raw) <= len(rows):
            out(f"       {rows[int(raw) - 1].get('hint') or 'Media models are not used by coding agents.'}")
            continue
        wrong += 1
        out(f"       Pick 1 to {len(rows)}, or press Enter to go back.")


def _pick_row(menu, row, input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how=None):
    """Act on a numbered menu row. Returns ("return", tag), ("redraw", None) or ("try", None when it cost a try)."""
    if row.get("hf"):
        return "return", _ask_hf_tag(input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how)
    if row.get("more"):
        picked = _more_pick(menu, input_fn, out, validate_fn)
        return ("return", picked) if picked else ("redraw", None)
    if row.get("media_row"):
        _media_loop(row, menu, input_fn, out)
        return "redraw", None
    problem = validate_fn(row["tag"]) if validate_fn else None
    if problem is None:
        return "return", row["tag"]
    out(problem)
    return "try", None


def _number_answer(menu, raw, input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how=None):
    """A typed number. Only real model rows count. A number past those prints why and costs one try."""
    rows = _pick_rows(menu)
    n = int(raw) if len(raw) <= MAX_PICK_DIGITS else 0  # int() refuses 4300+ digits; no menu is that long
    if 1 <= n <= len(rows):
        return _pick_row(menu, rows[n - 1], input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label,
                         how)
    out(f"       Pick 1 to {len(rows)}, or type a tag.")
    return "try", None


def _tag_answer(raw, out, validate_fn):
    """A typed tag that validate_fn must accept. Same returns as _pick_row; a refusal costs one try."""
    problem = validate_fn(raw) if validate_fn else None
    if problem is None:
        return "return", raw
    out(problem)
    return "try", None


def _letter_answer(menu, raw, input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how=None):
    """m, i and h open more downloads, image and video, and Hugging Face. None for any other text. Not a bad try."""
    key = raw.lower()
    if key == "m":
        picked = _more_pick(menu, input_fn, out, validate_fn)
        return ("return", picked) if picked else ("redraw", None)
    if key == "i":
        row = next((item for item in menu if item.get("media_row")), {"media_row": True})
        _media_loop(row, menu, input_fn, out)
        return "redraw", None
    if key == "h":
        return "return", _ask_hf_tag(input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how)
    return None


def _main_answer(input_fn, menu, default_tag, backend, hardware, out, show, remove=False, live_list=False):
    """One answer to the main list: the highlight picker when this terminal can, else the typed prompt."""
    if isinstance(input_fn, menu_cursor.KeyInput):
        rows = []
        lines = render(menu, default_tag, backend, hardware, input_fn.mode, rows, remove, live_list)
        picks = _pick_rows(menu)
        current = _norm(default_tag or "")
        start = next((i for i, (_, n) in enumerate(rows) if _norm(picks[n - 1]["tag"]) == current), 0)
        return input_fn.menu(lines, rows, start, out)
    if show:
        for line in render(menu, default_tag, backend, hardware=hardware, remove=remove, live_list=live_list):
            out(line)
    return input_fn("  > ")


def choose(menu, default_tag, input_fn=None, out=print, backend="ollama", search_fn=None, validate_fn=None,
           default_label=None, result=None, hardware=None, keys=None, older_fn=None, live_list=False):
    """Return the chosen tag. Bad input re-asks, up to 3 tries. After 3 bad tries the default is used and one line
    says so, naming it with `default_label`. `validate_fn(tag)` vets a typed tag or a numbered pick: None when it is
    fine, else the line to print that says why not (for example "not on the registry"). Without it every tag passes.
    The main list numbers only real model rows. m, i and h open more downloads, image and video, and Hugging Face.
    Looking at those is never a bad try, and Enter in them goes back to the main list.
    With `older_fn(keep_tags) -> removed tags`, r opens the remove-old-models list.
    Pass a dict as `result` to learn how it ended: result["how"] is "enter", "pick", "gave_up" or "eof"."""
    mode = menu_cursor.wants_keys(keys, input_fn)  # keys: the single-key port, used only on a real terminal
    # input is looked up now, not at import, so a terminal or a test can swap it
    input_fn = menu_cursor.KeyInput(keys, mode) if mode else input_fn or input
    how = result if isinstance(result, dict) else {}
    how["how"] = "pick"
    fallback = default_tag or next((m["tag"] for m in menu if _is_pick(m) and not m.get("hidden")), None)
    tries = 0
    show = True
    while tries < 3:
        try:
            raw = _main_answer(input_fn, menu, default_tag, backend, hardware, out, show, bool(older_fn), live_list).strip()
        except EOFError:  # input closed (piped, CI): same as Enter. Ctrl+C is NOT caught: the caller must stop.
            how["how"] = "eof"
            return fallback
        show = False
        if not raw:
            how["how"] = "enter"
            return fallback
        if raw.lower() in YES_NO:  # "y" is a valid-looking tag, but nobody means it as one
            out(f"  That looks like a yes/no answer. Type a number, a model tag, or press Enter for {fallback}.")
            tries += 1
            continue
        if older_fn and raw.lower() == "r":
            gone = {_norm(tag) for tag in older_fn([default_tag])}
            menu = [row for row in menu if _norm(row.get("tag") or "-") not in gone]
            show = True
            continue
        if (raw.isascii() and raw.isdigit()) or raw.lower() in ("m", "i", "h"):
            letter = _letter_answer(menu, raw, input_fn, out, fallback, search_fn, validate_fn,
                                    default_tag, default_label, how)
            kind, tag = letter if letter is not None else _number_answer(
                menu, raw, input_fn, out, fallback, search_fn, validate_fn, default_tag, default_label, how)
            if kind == "return":
                return tag
            if kind == "redraw":
                show = True
                continue
            tries += 1
            continue
        if TAG_RE.match(raw.lower()):
            kind, tag = _tag_answer(raw.lower(), out, validate_fn)
            if kind == "return":
                return tag
            tries += 1
            continue
        out("       That is not a tag. Use a number, or something like qwen3.6:27b.")
        tries += 1
    _gave_up(out, fallback, default_tag, default_label)
    how["how"] = "gave_up"
    return fallback
