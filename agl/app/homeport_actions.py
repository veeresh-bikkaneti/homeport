"""Homeport actions: run one typed command through the engine and the ports. Imports agl.core only.

Every effect goes through `ports` (facts, unload, preload, keep, test_model, restart, request_stop, start, login),
so tests use fakes. One
command runs at a time; a second one gets a plain refusal instead of waiting.
"""
import os
import threading

from agl.core import flags
from agl.core import homeport_commands as commands
from agl.core import switched_model

BUSY_MSG = "Another action is still running."
KEEP_ALIVE = {"loaded": -1, "5m": "5m"}  # what Ollama's keep_alive gets for each `keep` word
_LOCK = threading.Lock()


def _unload(arg, ports, facts):
    ports.unload(facts["loaded"])
    return {"msg": f"Unloaded {facts['loaded']}. The next request loads it again, and that request waits a few seconds."}


def _switch(arg, ports, facts):
    if facts.get("loaded"):
        ports.unload(facts["loaded"])
    ports.preload(arg, ports.keep())
    mark = getattr(ports, "mark_loaded", None)
    if mark:
        mark(arg)  # Homeport loaded this one, so a clean stop may unload it
    switched_model.note(arg)  # Home Chat answers with this one now (D2)
    return {"msg": f"{arg} is loading. The agents' next request uses it, with no restart."}


def _keep(arg, ports, facts):
    if not facts.get("loaded"):
        return {"msg": "Nothing is loaded."}
    ports.preload(facts["loaded"], KEEP_ALIVE[arg])
    return {"msg": "The model stays loaded until you unload it." if arg == "loaded"
            else "The model unloads after five idle minutes."}


def _test(arg, ports, facts):
    names = [m["name"] for m in facts.get("installed") or [] if m.get("fit") != "too big"] if arg == "all" else [arg]
    if not names:
        return {"msg": "No installed model fits this PC, so there is nothing to test."}
    passed, failed = [], []
    for name in names:
        (passed if ports.test_model(name).get("verdict") == "pass" else failed).append(name)
    if len(names) == 1:
        return {"msg": f"{names[0]} passed the agent test." if passed else f"{names[0]} did not pass the agent test."}
    return {"msg": f"Passed: {', '.join(passed) or 'none'}. Did not pass: {', '.join(failed) or 'none'}."}


def _context(arg, ports, facts):
    ports.restart(arg)
    return {"msg": "Ollama is restarting with the new notebook size."}


def _restart(arg, ports, facts):
    ports.restart(None)
    return {"msg": "Ollama is restarting."}


def _stop(arg, ports, facts):
    if arg == "uninstall":  # the uninstall removes the project's files, so nothing is written for it now
        ports.cut_now()
        getattr(ports, "skip_save", lambda: None)()
        ports.request_stop()
        return {"msg": "Stopping for uninstall. Nothing is saved, then Homeport closes and frees its ports."}
    if arg == "now":
        ports.cut_now()
    ports.request_stop()
    if arg == "now":
        return {"msg": "Stopping now. An answer being written is cut off, then Homeport closes and frees its ports."}
    return {"msg": "Stopping. Answers in progress get half a minute, then Homeport closes and frees its ports."}


def _start(arg, ports, facts):
    ports.start()
    return {"msg": "Starting Ollama. The model loads on the next request."}


def _login(arg, ports, facts):
    now = ports.login(arg == "on")
    if not now["available"]:
        return {"msg": f"Start at login isn't available yet. {now['reason']}"}
    return {"msg": "Homeport starts when you log in to Windows." if now["on"]
            else "Homeport won't start at login. run.py still starts it."}


def _reindex(arg, ports, facts):
    try:
        done = ports.reindex()
    except Exception:  # a child that ran past its time limit, or could not start
        done = False
    return {"msg": "The memory index is rebuilt." if done
            else "The memory index didn't rebuild. Run python memory.py with your project to see why."}


def _rewire(arg, ports, facts):
    changed = ports.rewire(arg)
    if changed is None:  # nothing loaded and no LOCAL_LLM_MODEL: there is no model to point the agent at
        return {"msg": "Load a model first, so the agent has one to use. Type switch and press Tab."}
    return {"msg": f"{arg} now uses the pass-through. Restart it to pick that up." if changed
            else f"{arg} already used the pass-through."}


def _log(arg, ports, facts):
    found = ports.read_log()
    if not found["lines"]:
        return {"msg": f"No log yet today. It would be at {found['path']}", "log": found}
    return {"msg": f"Log file: {found['path']}", "log": found}


def _get(arg, ports, facts):
    if flags.offline(os.environ):
        return {"msg": flags.offline_pull_line(arg)}
    ports.pull(arg)
    return {"msg": f"Downloading {arg} in the background. It shows up under switch when it is done."}


ACTIONS = {"unload": _unload, "switch": _switch, "keep": _keep, "test": _test, "context": _context,
           "restart": _restart, "stop": _stop, "start": _start, "login": _login, "reindex": _reindex,
           "rewire": _rewire, "log": _log, "get": _get}


def _decide_and_act(name, arg, confirm, ports):
    # Only switch and test read a model's fit, which costs an /api/show per installed model. The rest don't wait.
    read = ports.facts if name in commands.NEEDS_FIT else getattr(ports, "quick_facts", ports.facts)
    facts = read()
    decision = commands.decide(name, arg, facts)
    if "msg" in decision:
        if "switched" in decision:
            switched_model.note(decision["switched"])
        return {"msg": decision["msg"]}
    if "ask" in decision and not confirm:
        return {key: decision[key] for key in ("ask", "raw", "alt") if key in decision}
    try:
        return ACTIONS[decision["run"]](decision["arg"], ports, facts)
    except Exception as exc:  # a dead Ollama or a refused call must come back as words, not as a crash
        return {"msg": f"That didn't work ({exc.__class__.__name__}). Check that Ollama is running."}


def run(line, confirm, *, ports):
    """{"msg": ...} or {"ask": ...} for one typed line. A question is answered by sending the same line again
    with confirm=True. A second command while one runs gets the busy message."""
    name, arg = commands.parse(line)
    if not name:
        return {"msg": ""}
    if not _LOCK.acquire(blocking=False):
        return {"msg": BUSY_MSG}
    try:
        return _decide_and_act(name, arg, confirm, ports)
    finally:
        _LOCK.release()
