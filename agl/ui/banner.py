"""Terminal banners, progress stages, header art and context checks.

The ui layer: terminal text and prompts, with input/output injected.
Imports app and core only (no platform, no root modules).
"""
import os
import sys

from agl.core import console_text, window_fit
from agl.core.flags import HEADER_FLAG  # re-export: callers and tests read banner.HEADER_FLAG

_PLAIN = {"on": False}
_STEPS = ("Environment", "Server", "Model", "Context", "Launch")


def set_plain(val: bool) -> None:
    """Set the plain-mode flag for banners."""
    _PLAIN["on"] = bool(val)


def is_plain(plain_flag=None, *, ports=None) -> bool:
    """--plain or NO_COLOR: no art, no emoji, no bar blocks."""
    if plain_flag:
        return True
    if _PLAIN["on"]:
        return True
    env_get = ports.environ_get if (ports and hasattr(ports, "environ_get")) else os.environ.get
    return bool(env_get("NO_COLOR"))


def _plain_write(stream) -> None:
    write = stream.write
    stream.write = lambda text: write(console_text.plain_symbols(text))


def setup_console(classic=False) -> None:
    """Windows consoles default to cp1252: make stdout/stderr UTF-8 so emoji and box art print. `classic` is a
    console window that cannot draw emoji, so both streams swap in stand-ins."""
    if sys.platform != "win32":
        return
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    if classic:
        _plain_write(sys.stdout)
        _plain_write(sys.stderr)


def safe_print(text, *, out=None, **kwargs) -> None:
    """print() that never raises on a console that cannot encode the text (cp1252, for example)."""
    fn = out if out is not None else print
    try:
        try:
            fn(text, **kwargs)
        except TypeError:
            fn(text)
    except UnicodeEncodeError:
        try:
            try:
                fn(text.encode("ascii", errors="replace").decode("ascii"), **kwargs)
            except TypeError:
                fn(text.encode("ascii", errors="replace").decode("ascii"))
        except Exception:
            pass


def out(*args, **kwargs) -> None:
    """One line of terminal text: several values join with a space, one value prints as-is."""
    text = " ".join(str(x) for x in args) if len(args) > 1 else (args[0] if args else "")
    safe_print(text, out=print, **kwargs)


def _title_line(n, total, *, done=False, plain=False) -> str:
    """72-column title. The mockup puts a space before the diamond."""
    mark = "*" if plain else "\u25c6"
    right = "all done" if done else f"step {n} of {total or 5}"
    left = f" {mark} Homeport setup"
    return left + (" " * (72 - len(left) - len(right))) + right


def _rule_line(plain) -> str:
    """75-column rule. The mockup indents the dashes by one space."""
    dash = "-" if plain else "\u2500"
    return " " + dash * 74


def _mark(kind, plain) -> str:
    if plain:
        return {"done": "[x]", "current": "[>]", "next": "[ ]"}[kind]
    return {"done": "\u2713", "current": "\u25cf", "next": "\u25cb"}[kind]


def _strip_line(n, *, done=False, plain=False) -> str:
    parts = []
    for index, step_name in enumerate(_STEPS, start=1):
        if done or (n is not None and index < n):
            kind = "done"
        elif n is not None and index == n:
            kind = "current"
        else:
            kind = "next"
        parts.append(f"{_mark(kind, plain)} {step_name}")
    return "  " + "   ".join(parts)


def stage(n, total, name, next_line, *, plain=None, ports=None, out=None) -> None:
    """One setup frame: title, rule, strip, then next_line on its own line."""
    ascii_only = is_plain(plain, ports=ports)
    lines = ["", _title_line(n, total, plain=ascii_only), _rule_line(ascii_only), _strip_line(n, plain=ascii_only)]
    if next_line:
        lines.append(f"  {next_line}")
    for line in lines:
        safe_print(line, out=out, flush=True)


def _catalog_size(ports, model):
    wizard = getattr(ports, "model_wizard", None) if ports is not None else None
    catalog = getattr(wizard, "CATALOG", ()) if wizard is not None else ()
    for row in catalog:
        if row and row[0] == model:
            return row[1]
    return None


def _fact_source(ports):
    facts = getattr(ports, "_FACTS", None) if ports is not None else None
    if isinstance(facts, dict):
        return facts.get("source")
    return None


def _model_phrase(model, ports, plain):
    if not model:
        return None
    text = str(model)
    size = _catalog_size(ports, model)
    if size is not None:
        text += f"{' - ' if plain else '  \u00b7  '}{size:.1f} GB"
    source = _fact_source(ports)
    if source == "pulled":
        text += ", downloaded"
    elif source == "installed":
        text += ", on this PC"
    return text


def _context_phrase(window):
    if isinstance(window, tuple) and window and isinstance(window[0], int) and not isinstance(window[0], bool):
        return f"{window[0]:,} tokens"
    return None


def _log_path(ports):
    if ports is None:
        project = os.getcwd()
        return project, os.path.join(project, "logs")
    project = getattr(ports, "PROJECT_DIR", None) or os.getcwd()
    if hasattr(ports, "path_join"):
        logs_dir = ports.path_join(project, "logs")
    else:
        logs_dir = os.path.join(project, "logs")
    runlog_mod = getattr(ports, "runlog", None)
    if runlog_mod is not None and hasattr(runlog_mod, "log_path"):
        return project, runlog_mod.log_path(logs_dir)
    return project, logs_dir


def _relative_to_project(path, project_dir):
    text = str(path or "").replace("\\", "/")
    root = str(project_dir or "").replace("\\", "/").rstrip("/")
    if not text or not root:
        return None
    prefix = root + "/"
    if text.startswith(prefix):
        rel = text[len(prefix):]
    elif text[:1] == "/" or (len(text) > 1 and text[1] == ":"):
        return None
    else:
        rel = text
    if not rel or rel.startswith("../") or "/../" in rel:
        return None
    return rel


def _labeled(label, value) -> str:
    return f"  {label.ljust(10)}{value}"


def level_clear(model, agent, ready=None, *, ports=None, out=print, window=None) -> None:
    """The all-done frame: checked strip, then the rows that have a value."""
    plain = is_plain(ports=ports)
    rows = []
    phrase = _model_phrase(model, ports, plain)
    if phrase:
        rows.append(_labeled("Model", phrase))
    if agent:
        rows.append(_labeled("Agent", agent))
    context = _context_phrase(window)
    if context:
        rows.append(_labeled("Context", context))
    project, log_file = _log_path(ports)
    relative = _relative_to_project(log_file, project)
    if relative:
        rows.append(_labeled("Log", relative))
    lines = [
        _title_line(None, None, done=True, plain=plain),
        _rule_line(plain),
        _strip_line(None, done=True, plain=plain),
        "",
        "  LEVEL CLEAR",
        "",
        *rows,
    ]
    if ready:
        if rows:
            lines.append("")
        lines.append(_labeled("Next", ready))
    for line in lines:
        safe_print(line, out=out)


_article = window_fit.article


def _context_lines(tag, tokens, source, target, trained, told):
    """Stage 4 as plain lines (no prefix), worded as docs/mockups/real-window.md. Pure: the caller reads
    the window, the target (0: nothing fits, None: not read) and the trained max, then prints."""
    tag = tag or "The model"
    if source == "default":
        lines = [f"{tag} runs with Ollama's default {tokens:,} tokens."]
    else:
        lines = [f"{tag} runs with {_article(tokens)} {tokens:,} token window."]
    if target == 0 and tokens >= window_fit.RUNGS[0]:  # it already runs a rung, so "cannot fit 8,192" would be false
        lines.append("This GPU has no free room for a bigger window, so no larger copy can be made.")
    elif target == 0:
        lines.append(f"This GPU cannot fit an {window_fit.RUNGS[0]:,} window on top of the weights, so no larger copy can be made.")
        if tokens < window_fit.RUNGS[0]:  # only a window below the smallest rung runs out of room
            lines.append("What this means: short chats work, but long tasks will run out of room.")
            lines.append("Your options: pick a smaller model at the model step, or type /steps <task> in the chat to split a long task into small steps.")
    elif target is None:
        lines.append("Free GPU memory or the model's shape was not read, so there is no target.")
    elif window_fit.wants_copy(tokens, target, trained):
        lines.append(f"Coding agents want about {target:,} on this GPU.")
    elif trained and tokens >= trained:
        lines.append("That is as high as this model goes. A bigger copy will not help.")
    else:
        lines.append(f"That covers the {target:,} this GPU can give. No copy needed.")
    if told:
        lines.append(f"The coding app we set up is told: {tokens:,}.")
    return lines


default_agent_setup = None


def use_agent_setup(module):
    """The shell hands over agent_setup once (run.py); callers with ports pass their own."""
    global default_agent_setup
    default_agent_setup = module


_shown = None  # the (tokens, source) the last stage 4 check printed; the setup run compares its second read with it


def shown_window():
    """The window the last stage 4 check showed as (tokens, source), or None when it showed nothing."""
    return _shown


def context_check(interactive, ask=None, *, model=None, base_url=None, told=False, ports=None, out=print):
    """Stage 4: read the window Ollama runs now and say how it fits coding agents. When interactive and a bigger
    copy would help, offer it once (agent_setup.offer_window_copy). Returns (tokens, source); after a copy is
    made, (target, "model", new_tag). None when the check does not apply (no agent_setup, or the OpenAI backend)."""
    global _shown
    _shown = None
    if ports is not None and hasattr(ports, "agent_setup"):
        agent_setup = ports.agent_setup
    else:
        agent_setup = default_agent_setup
    live = getattr(agent_setup, "live_window", None) if agent_setup else None
    if live is None:
        return None
    env = ports.environ_copy() if (ports and hasattr(ports, "environ_copy")) else dict(os.environ)
    if env.get("LOCAL_LLM_BACKEND") == "openai":
        return None
    tokens, source = live(model, base_url or "", env)
    aim = getattr(agent_setup, "window_target", None)
    target, trained = aim(model, base_url or "", env) if aim else (None, None)
    offer = getattr(agent_setup, "offer_window_copy", None) if interactive else None
    asks = offer is not None and window_fit.wants_copy(tokens, target, trained)
    for line in _context_lines(model, tokens, source, target, trained, told and not asks):
        out(f"  {line}")
    made = offer(model, target, out=out) if asks else None
    if made:
        own, _ = live(made, base_url or "", env)  # a reused copy keeps its own window
        tokens, source = own if isinstance(own, int) else target, "model"
    if asks and told:
        out(f"  The coding app we set up is told: {tokens:,}.")
    _shown = (tokens, source)
    return (tokens, source, made) if made else (tokens, source)


def print_header(*, ports=None, out=print, n=None, total=None, done=False) -> None:
    """One setup frame when a step is set. No step prints nothing. The flag still gates that empty call."""
    env_get = ports.environ_get if (ports and hasattr(ports, "environ_get")) else os.environ.get
    if n is None and not done:
        env_get(HEADER_FLAG)
        return
    plain = is_plain(ports=ports)
    for line in (
        _title_line(n, total, done=done, plain=plain),
        _rule_line(plain),
        _strip_line(n, done=done, plain=plain),
    ):
        safe_print(line, out=out, flush=True)
