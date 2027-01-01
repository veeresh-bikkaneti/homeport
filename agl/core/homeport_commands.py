"""Homeport command engine, pure core: parse, complete and decide. No I/O; every word the user reads is made here.

decide() turns a typed command and the facts about Homeport into one of three answers: a plain message,
a question to ask first, or a command to run. Numbers never appear in these sentences.
"""
import os
import re

from agl.core import flags, menu

COMMANDS = ("switch", "unload", "context", "test", "keep", "reindex", "rewire", "restart", "log", "get", "stop",
            "start", "help")
WORDS = {"context": ("16k", "32k", "64k", "128k"), "keep": ("loaded", "5m"), "restart": ("ollama",), "test": ("all",)}
REWIRABLE = ("pi", "opencode")  # the agents whose config file we write
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*(:[A-Za-z0-9._-]+)?")  # a model tag that cannot be read as a flag
TAKES_ARGS = ("switch", "context", "test", "keep", "rewire", "restart", "get")
CONTEXT_TOKENS = {"16k": 16384, "32k": 32768, "64k": 65536, "128k": 131072}
# "stop" works while Ollama is down: state STOPPED describes Ollama, not Homeport, which still runs and must close.
WORKS_WHEN_STOPPED = ("start", "help", "log", "login", "stop")
STOPPED_MSG = "Everything is stopped. Type start first."
MANUAL_CONTEXT = ("Homeport didn't start Ollama, so it won't restart it. To change the notebook size, set "
                  "OLLAMA_CONTEXT_LENGTH in Ollama's own settings and restart Ollama yourself.")
MANUAL_RESTART = "Homeport didn't start Ollama, so it won't restart it. Quit Ollama from the tray and open it again."
CUT_OFF = "An answer is still being written."
CUT_NOW = {"label": "Cut now", "line": "stop now"}  # the second choice beside waiting


def parse(line):
    """(command name in lower case, the rest of the line), or ("", "") for an empty line."""
    parts = line.strip().split()
    return (parts[0].lower(), " ".join(parts[1:])) if parts else ("", "")


def complete(line, choices=None):
    """The full lines the typed text could become. `choices` maps a command to its argument words."""
    text = line.lstrip()
    if " " not in text:
        return [name + (" " if name in TAKES_ARGS else "") for name in COMMANDS if name.startswith(text.lower())]
    name, _, rest = text.partition(" ")
    words = (choices or {}).get(name.lower(), WORDS.get(name.lower(), ()))
    if name.lower() not in TAKES_ARGS:
        return []
    return [f"{name.lower()} {word}" for word in words if word.lower().startswith(rest.lower())
            and not word.startswith("<")]


def choices(installed, agents):
    """The words each command's argument completes to. `get` takes any typed name, so it offers none."""
    names = [m["name"] for m in installed]
    return {**{name: list(words) for name, words in WORDS.items()}, "switch": names, "test": ["all", *names],
            "rewire": list(agents), "get": []}


def fit_of(size_gb, vram_gb, ram_gb=None, kv_gb=None):
    """'gpu', 'split' or 'too big' by the picker's own rule, or None when a reading is missing (or the model does
    not fit the card and the free RAM is unknown). `kv_gb` is the cache for the window the model runs with
    (window_fit.kv_gib_for), counted the way the model menu counts it; None keeps size x headroom alone."""
    if size_gb is None or vram_gb is None:
        return None
    fit = menu.fit_label(size_gb, vram_gb, ram_gb or 0, headroom=menu.FIT_HEADROOM, kv_gb=kv_gb)
    return fit if fit == "gpu" or ram_gb is not None else None


def _msg(text):
    return {"msg": text}


def _run(name, arg):
    return {"run": name, "arg": arg}


def _ask(question, name, arg, raw=None):
    out = {"ask": question, "run": name, "arg": arg}
    if raw is not None:
        out["raw"] = raw
    return out


def vram_line(weight_bytes, per_token, tokens, total_mb):
    """The "VRAM after" raw line: the model's weights plus the cache for `tokens`, against the card, in GiB.
    "not reported" when a reading is missing. The one number the question needs; the sentence has none."""
    readings = (weight_bytes, per_token, tokens, total_mb)
    if any(not isinstance(r, (int, float)) or isinstance(r, bool) or r <= 0 for r in readings):
        return "VRAM after: not reported"
    gib = 1024 ** 3
    return f"VRAM after: about {(weight_bytes + per_token * tokens) / gib:.1f} GiB of {total_mb / 1024:.1f} GiB"


def _busy(facts):
    return int(facts.get("in_flight") or 0) >= 1


def _find(installed, arg):
    """The installed model named arg, or the first whose name starts with it."""
    exact = [m for m in installed if m["name"] == arg]
    return (exact or [m for m in installed if m["name"].lower().startswith(arg.lower())] or [None])[0]


def _unload(arg, facts):
    if not facts.get("loaded"):
        return _msg("Nothing is loaded.")
    if _busy(facts):
        return _ask(f"{CUT_OFF} Unload now and cut it off?", "unload", "")
    return _run("unload", "")


def _switch(arg, facts):
    if not arg:
        return _msg("Switch to which model? Type switch and press Tab.")
    model = _find(facts.get("installed") or [], arg)
    if model is None:
        return _msg(f'"{arg}" isn\'t installed. Only models on this PC are listed. To download one, use get.')
    name = model["name"]
    if name == facts.get("loaded"):
        return {**_msg(f"{name} is already loaded."), "switched": name}  # nothing to load, but chat follows (D2)
    if model.get("fit") == "too big":
        return _msg(f"{name} is too big for this PC, so Homeport won't load it.")
    if model.get("fit") == "split":
        return _ask(f"{name} would run partly on the CPU here, so it will be slow. Load it anyway?", "switch", name)
    if _busy(facts):
        return _ask(f"{CUT_OFF} Switch to {name} now and cut it off?", "switch", name)
    return _run("switch", name)


def _context(arg, facts):
    if not facts.get("owns_ollama"):
        return _msg(MANUAL_CONTEXT)
    if arg.lower() not in WORDS["context"]:
        return _msg("Pick a size from the list. Type context and press Tab.")
    cut = " and cuts off the answer being written" if _busy(facts) else ""
    after = facts.get("vram_after")
    raw = after(CONTEXT_TOKENS[arg.lower()]) if callable(after) else "VRAM after: not reported"
    return _ask(f"Reload with the new notebook size? This restarts Ollama{cut}, and the model loads again.",
                "context", arg.lower(), raw)


def _restart(arg, facts):
    if not facts.get("owns_ollama"):
        return _msg(MANUAL_RESTART)
    return _ask("Restart Ollama? The model loads again on the next request.", "restart", "ollama")


def _test(arg, facts):
    if arg.lower() == "all":
        return _ask("Test every model that fits? Each one takes about a minute, and each loads in turn.", "test", "all")
    if not arg:
        loaded = facts.get("loaded")
        return _run("test", loaded) if loaded else _msg("Nothing is loaded. Name a model: type test and press Tab.")
    model = _find(facts.get("installed") or [], arg)
    return _msg(f'"{arg}" isn\'t installed.') if model is None else _run("test", model["name"])


def _keep(arg, facts):
    if arg.lower() in WORDS["keep"]:
        return _run("keep", arg.lower())
    return _msg("Pick how long from the list. Type keep and press Tab.")


def _stop(arg, facts):
    """Waiting for an answer in flight is the default; `stop now`, offered only while one is, ends it at once."""
    if arg.lower() == "now":
        return _ask("Stop everything now? An answer still being written is cut off at once.", "stop", "now")
    if arg.lower() == "uninstall":  # sent by --uninstall: a memory index saved now would be left behind
        return _ask("Stop for uninstall? An answer being written is cut off, and no memory index is saved.",
                    "stop", "uninstall")
    lead = (f"{CUT_OFF} It gets half a minute to finish, then it is cut off. To end it at once, pick Cut now "
            "or say stop now. ") if _busy(facts) else ""
    reply = _ask(f"{lead}Stop everything? Homeport closes the pass-through, unloads the model it loaded, stops Ollama "
                 "only if it started it, saves memory and frees its ports.", "stop", "")
    if _busy(facts):
        reply["alt"] = dict(CUT_NOW)
    return reply


def _start(arg, facts):
    if facts.get("state") != "STOPPED":
        return _msg("Already running.")
    return _run("start", "")


def _login(arg, facts):
    if arg.lower() in ("on", "off"):
        return _run("login", arg.lower())
    return _msg("Say login on or login off.")


def _help(arg, facts):
    return _msg("Commands: " + ", ".join(COMMANDS) + ".")


def _reindex(arg, facts):
    if not facts.get("project"):
        return _msg("Homeport has no project folder. Start it with python homeport.py --project and your folder.")
    return _run("reindex", "")


def _rewire(arg, facts):
    name = arg.lower()
    if name not in REWIRABLE:
        return _msg("Homeport can rewire pi and opencode. Type rewire and press Tab.")
    if not facts.get("pass_port"):
        return _msg("The pass-through isn't running, so there is nothing to point the agent at.")
    if not facts.get("loaded"):
        return _msg("Load a model first, so the agent has one to use. Type switch and press Tab.")
    return _ask(f"Point {name} at the pass-through? Its config file is changed, and a copy of the first one is kept.",
                "rewire", name, f"base URL: http://127.0.0.1:{facts['pass_port']}/v1")


def _log(arg, facts):
    return _run("log", "")


def _get(arg, facts):
    if not TAG.fullmatch(arg) or ".." in arg or not arg.isascii():
        return _msg("Name one model to download: type get and then its tag.")
    if any(m["name"] == arg for m in facts.get("installed") or []):
        return _msg(f"{arg} is already on this PC.")
    if flags.offline(os.environ):
        return _msg(flags.offline_pull_line(arg))
    if not callable(facts.get("plan")):
        return _msg("Downloads aren't available right now.")
    plan = facts["plan"](arg)
    if not plan["ok"]:
        return _msg(plan["why"])
    return _ask(f"Download {arg}? It takes disk space and can run for a long while.", "get", arg, plan["raw"])


NEEDS_FIT = ("switch", "test")  # the commands that read an installed model's fit

DECIDERS = {"switch": _switch, "unload": _unload, "context": _context, "test": _test, "keep": _keep,
            "restart": _restart, "stop": _stop, "help": _help, "reindex": _reindex, "rewire": _rewire,
            "log": _log, "get": _get, "start": _start, "login": _login}


def decide(name, arg, facts):
    """One answer for a typed command: {"msg"}, {"ask", "run", "arg"} or {"run", "arg"}."""
    if name not in DECIDERS:
        return _msg(f'I don\'t know "{name}". Type help, or start typing and press Tab.')
    if facts.get("state") == "STOPPED" and name not in WORKS_WHEN_STOPPED:
        return _msg(STOPPED_MSG)
    return DECIDERS[name](arg.strip(), facts)
