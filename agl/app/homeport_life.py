"""Homeport lifecycle, app side: reuse a healthy Homeport or start one, stop in order, restart an owned Ollama.

Every effect goes through a ports object (the platform module in real runs, a fake in tests). No I/O here.
"""
import functools
import time

HOST = "127.0.0.1"
WAIT_TRIES = 150  # how often run.py looks for the new Homeport's state file ...
WAIT_STEP = 0.4  # ... and how long it sleeps between looks: a minute at most
STOP_WAIT_S = 30  # answers in flight get this long to finish before the pass-through closes
ADDRESS_LINE = "Homeport is running at {url}. Type stop there, or run python homeport.py stop, to end it."
DECK_LINE = "Want it in a terminal too? Run python run.py --monitor in a second window."
LATE_LINE = "Homeport didn't come up in time. Run python homeport.py to see why."
NO_SHOW_LINE = "Homeport didn't come up in time{why}. Its start log is {log}"
LOCKED_LINE = "Homeport's old state file is locked; starting a new one over it."


def _usable(life, state):
    return life.pid_alive(state.get("pid")) and life.healthy(state.get("page_port"))


def _wait_for_state(life, sleep, stale, child=None):
    """The new Homeport's state, or None once the minute is up or the process we started has exited."""
    for _ in range(WAIT_TRIES):
        gone = isinstance(child, int) and not life.pid_alive(child)  # asked first, so a last write is still read
        state = life.read_state()
        if state and state.get("page_port") and state != stale:  # a locked old file is not an answer
            return state
        if gone:
            break
        sleep(WAIT_STEP)
    return None


def _late_line(life):
    """Why the new Homeport never showed: its last logged line, and where the log is."""
    log = life.start_log_path()
    if not log:
        return LATE_LINE
    reason = life.last_reason(log).rstrip(".")
    return NO_SHOW_LINE.format(why=f": {reason}" if reason else "", log=log)


def ensure(life, *, owned_pid=None, project=None, open_browser, sleep, out):
    """Reuse a healthy Homeport or start one. Prints one line, opens the browser with a fresh one-time link, returns the page URL
    (None when a new Homeport never came up). `owned_pid` is the `ollama serve` pid run.py started, if any."""
    state, stale = life.read_state(), None
    if state is not None and not _usable(life, state):
        if not life.delete_state():
            out(LOCKED_LINE)
            stale = state
        state = None
    if state is None:
        why = life.cannot_start()
        if why:  # a child could not record itself either, and would linger with no way to stop it
            out(why)
            return None
        log = life.start_log_path()
        child = life.spawn(["--background"] + (["--ollama-pid", str(owned_pid)] if owned_pid else [])
                   + (["--project", project] if project else []), **({"log": log} if log else {}))
        state = _wait_for_state(life, sleep, stale, child)
        if state is None:
            out(_late_line(life))
            return None
    elif owned_pid:
        life.merge_state({"owns_ollama": True, "ollama_pid": owned_pid})
    url = f"http://{HOST}:{state['page_port']}"
    out(ADDRESS_LINE.format(url=url))
    open_browser(life.page_url(state))  # every launch: the sign-in lives in one tab, so a closed tab needs a new link
    return url


def after_step_2(args, backend, *, ports, out):
    """The one call run.py's step 2 makes once Ollama answers. Nothing starts with --monitor (the deck runs in
    the foreground instead), with --no-monitor, for a server that is not Ollama, or when no port is wired."""
    life = getattr(ports, "homeport", None)
    if life is None or backend == "openai" or getattr(args, "monitor", False) or getattr(args, "no_monitor", False):
        return None
    find = getattr(ports, "homeport_project", None)
    url = ensure(life, owned_pid=getattr(ports, "owned_ollama_pid", None), open_browser=ports.open_browser,
                 project=find(getattr(args, "workspace", None)) if find else None, sleep=ports.time.sleep, out=out)
    if url:
        out(DECK_LINE)
    return url


def _server_root(url):
    return url.rstrip("/").removesuffix("/v1").replace("//localhost:", "//127.0.0.1:")


def chat_endpoint(base_url, *, ports):
    """Where the built-in shell sends its chat calls: a running Homeport's pass-through, so they reach the
    Timeline, when `base_url` is the Ollama that Homeport forwards to; otherwise `base_url` unchanged."""
    life, config = getattr(ports, "homeport", None), getattr(ports, "config", None)
    if life is None or config is None or _server_root(base_url) != _server_root(config.ollama_api_base()):
        return base_url
    state = life.read_state()
    if not state or not state.get("pass_port") or not life.pid_alive(state.get("pid")):
        return base_url
    return f"http://127.0.0.1:{state['pass_port']}/v1"


def lost_pass_through(base_url, endpoint, *, ports):
    """What to tell a shell whose chat calls go to a pass-through that is no longer there, else ""."""
    if endpoint == base_url or chat_endpoint(base_url, ports=ports) == endpoint:
        return ""
    return "Homeport has stopped, and this chat was going through it: type exit, then run Homeport's shell again.\n"


def stop(steps, facts, trace=None):
    """The stopping path, in order: refuse new requests, wait for answers in flight, close the pass-through,
    unload the model only if Homeport loaded it, stop Ollama only if run.py or Homeport started it (that pid
    only), save the memory index, delete the state file, free the ports. A failing step never skips the last
    three: a stale state file or a held port is worse than an unloaded model. `trace(step, seconds)` hears how
    long each step took, so a slow stop shows which step held it."""
    timed = functools.partial(_timed, trace or (lambda *_: None))
    timed("refuse_new", steps.refuse_new)
    timed("wait_idle", steps.wait_idle, STOP_WAIT_S)
    timed("close_passthrough", steps.close_passthrough)
    name = steps.loaded_by_us()
    if name:
        timed("unload", _try, steps.unload, name)
    if facts.get("owns_ollama") and facts.get("ollama_pid"):
        timed("stop_ollama", _try, steps.stop_ollama, facts["ollama_pid"])
    for label, last in (("save_index", steps.save_index), ("delete_state", steps.delete_state),
                        ("free_ports", steps.free_ports)):
        timed(label, _try, last)


def _timed(trace, label, step, *args):
    began = time.monotonic()
    try:
        return step(*args)
    finally:
        trace(label, time.monotonic() - began)


def _try(step, *args):
    try:
        step(*args)
    except Exception:  # one failed step must not skip the ones after it
        pass


def restart_ollama(ports, context, *, model, keep):
    """Restart the Ollama this tool started: stop the recorded pid only, start a new one (with the context size
    in its environment when given), record its pid, wait for it to answer, then load `model` again.
    Raises OSError when Ollama is not ours, or does not come back."""
    state = ports.read_state() or {}
    pid = state.get("ollama_pid")
    if not (state.get("owns_ollama") and pid and ports.pid_alive(pid)):
        raise OSError("Ollama is not ours to restart")
    ports.stop_pid(pid)
    ports.merge_state({"ollama_pid": ports.start_ollama(context)})
    if not ports.wait_service():
        raise OSError("Ollama did not come back")
    if model:
        ports.preload(model, keep)
