"""Homeport serving: the page and the pass-through start beside each other, the state file records who is running,
and a stop (a command, a signal or Ctrl+C) runs the stopping steps in order.

Platform work arrives through `host` (the adapters the shell wires in). This module imports only agl.core, the
sibling app modules and the standard library.
"""

import contextlib
import functools
import json
import os
import signal
import time
import types

from agl.app import homeport as snapshot_app
from agl.app import homeport_actions, homeport_facts, homeport_life as life_app, homeport_ops
from agl.core import home_chat as home_chat_core, homeport_settings, homeport_view, redesign_seams, relay_trim, requests, switched_model, telemetry

DEFAULT_PORT = 11436
PORT_SCAN = 19  # try this many ports after the first one
STOP_LOOKS = 200  # `homeport.py stop` looks every half second for 100 s: answers in flight (30) plus the index save (60)


def capture(meta, data):
    """Keep one request as it was sent, in memory only. Agent requests are kept only while the page asks."""
    meta["id"] = redesign_seams.SESSION.new_id()
    source = redesign_seams.HOME_CHAT if meta.get("agent") == "home-chat" else redesign_seams.AGENT
    redesign_seams.SESSION.record(meta["id"], source, data)
    if source == redesign_seams.HOME_CHAT:
        meta.update(_split(data))


def _split(data):
    """About how many tokens of a Home Chat request are persona notes and how many are chat. Numbers only,
    at four characters a token, which is why the page says "about"."""
    try:
        messages = json.loads(data.decode("utf-8"))["messages"]
        sizes = [(m.get("role") == "system", len(str(m.get("content") or ""))) for m in messages]
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}
    return {"notes_tokens": sum(n for system, n in sizes if system) // 4,
            "chat_tokens": sum(n for system, n in sizes if not system) // 4}


def _keep_error(meta, final):
    """Hold the error text in memory. It can quote the prompt, so it never goes into a row or a view."""
    message = final.get("error") if isinstance(final, dict) else None
    status = meta.get("http_status")
    if not message and not (isinstance(status, int) and status >= 400):
        return
    if meta.get("id"):
        source = redesign_seams.HOME_CHAT if meta.get("agent") == "home-chat" else redesign_seams.AGENT
        redesign_seams.SESSION.record_error(meta["id"], message or f"The model service answered HTTP {status}.",
                                            source=source, status=status)


GONE = {"not_reported": "Homeport no longer holds this. It keeps the last 20, until it stops."}


def exact(method, path, data):
    """(status, payload) for /api/exact and /api/error. The server has already checked the token and origin."""
    session = redesign_seams.SESSION
    if method == "POST":
        if path != "/api/exact" or not isinstance(data, dict) or not isinstance(data.get("agents"), bool):
            return 400, {"not_reported": "Send agents as true or false."}
        session.set_agent_capture(data["agents"])
        return 200, {"agents": session.agent_capture()}
    kind, _, request_id = path[len("/api/"):].partition("/")
    if kind == "error":
        message = session.error(request_id)
        return (404, GONE) if message is None else (200, {"id": request_id, "message": message})
    entry = session.exact(request_id)
    if entry is None:
        return 404, GONE
    text = entry["request"].decode("utf-8", "replace")
    return 200, {"id": request_id, "source": entry["source"], "request": text}


def hooks(tracker, append):
    """The pass-through's two hooks: count a request in, then log its row and count it out."""
    def on_request(meta):
        tracker.started(meta)

    def on_done(meta, final):
        _keep_error(meta, final)
        row = requests.row_for(meta, final)
        with contextlib.suppress(OSError):  # a full disk must not leave the request counted as running
            row = append(row)
        tracker.finished(meta, row)

    return on_request, on_done


def history(ports, host):
    """The rows the request log kept from earlier runs, so the timeline survives a restart."""
    days = homeport_settings.merge(ports.store.load())["log_days"]
    try:
        return host.log.load(days)
    except OSError:
        return []


def snapshot(ports, live=None):
    """Start this refresh's platform reads, then build the snapshot from them."""
    ports.begin()
    if live is None:
        return snapshot_app.snapshot(ports)
    return snapshot_app.snapshot(ports, requests=live.rows(), in_flight=live.tracker.in_flight, pass_port=live.port)


def window(ports, host):
    """The loaded model's real window when Ollama reports one the relay can trim to, else relay.py's default.
    The relay calls this on every request, so a model or context change reaches the next request."""
    ports.begin()
    rows = ports.ollama.loaded_models()
    length = rows[0].get("context_length") if rows else None
    usable = isinstance(length, int) and not isinstance(length, bool) and length > relay_trim.RESERVE
    return length if usable else host.relay_window


def start_relay(ports, host, tracker, out):
    """Start the pass-through on the first free port from relay.PORT. A busy range never stops Homeport."""
    on_request, on_done = host.hooks(tracker)
    measured = relay_trim.Measured()
    try:
        return host.relay.serve(host.relay_port, host.base, functools.partial(window, ports, host),
                                trim=measured.trim, learn=measured.learn, patch_show=relay_trim.patch_show,
                                chat_paths=relay_trim.CHAT_PATHS, loopback_host=relay_trim.loopback_host,
                                log=out, on_request=on_request, on_done=on_done, on_sent=capture, scan=host.relay_scan)
    except OSError:
        out(f"The pass-through could not start: ports {host.relay_port} to {host.relay_port + host.relay_scan} "
            "are all in use. Homeport still runs, without live requests.")
        return None, None


def address_line(host, port, relay_port):
    page = f"Homeport on http://{host.server.HOST}:{port}."
    if relay_port is None:
        return f"{page} Ctrl+C stops it."
    return f"{page} Pass-through on http://{host.relay.HOST}:{relay_port}. Ctrl+C stops it."


def start_port(args, ports):
    """--port wins, then the saved port setting when it is a number, then the default."""
    if args.port:
        return args.port
    saved = homeport_settings.merge(ports.store.load())["port"]
    return saved if isinstance(saved, int) else DEFAULT_PORT


def running_url(host):
    """The page address of a healthy Homeport the state file points at, or None."""
    saved = host.life.read_state()
    if saved and host.life.pid_alive(saved.get("pid")) and host.life.healthy(saved.get("page_port")):
        return f"http://{host.server.HOST}:{saved['page_port']}"
    return None


def open_page(host, out):
    """`python homeport.py open`: a fresh one-time link to the Homeport that is running."""
    url = running_url(host)
    if not url:
        out("Homeport isn't running. Start it with run.bat, or python homeport.py.")
        return 1
    host.life.open_browser(host.life.page_url(host.life.read_state()))
    out(f"Opening Homeport at {url} in your browser.")
    return 0


def record_state(host, port, pass_port, token, ollama_pid):
    """Write homeport-state.json: who we are, where we listen, the token, and the Ollama we may restart (the one
    run.py just told us about, else the one an earlier state file recorded). False when the disk refuses."""
    old = host.life.read_state() or {}
    owned = ollama_pid or (old.get("ollama_pid") if old.get("owns_ollama") else None)
    try:
        host.life.write_state({"pid": os.getpid(), "page_port": port, "pass_port": pass_port, "token": token,
                               "started": int(time.time()), "owns_ollama": bool(owned), "ollama_pid": owned})
    except OSError:
        return False
    return True


def _shut(servers, name, close):
    running = servers.get(name)
    if running is not None:
        (running.server_close if close else running.shutdown)()


def _wait_idle(control, live, seconds):
    end = time.monotonic() + seconds
    while not control.cut and live is not None and live.tracker.in_flight and time.monotonic() < end:
        time.sleep(0.25)


def _save_index(host, control):
    if control.project and not getattr(control, "no_save", False):
        host.life.index_memory(control.project, timeout=host.life.SAVE_TIMEOUT_S, keep_vectors=True)


def stop_steps(host, control, live, servers, wrote_state):
    """The stopping steps wired to what this process holds. `servers` maps "relay" and "page" to running servers."""
    shut = functools.partial(_shut, servers)
    return types.SimpleNamespace(
        refuse_new=lambda: shut("relay", False), wait_idle=functools.partial(_wait_idle, control, live),
        close_passthrough=lambda: shut("relay", True), loaded_by_us=lambda: control.loaded,
        unload=functools.partial(host.ollama.unload, base_url=host.base), stop_ollama=host.life.stop_pid,
        save_index=functools.partial(_save_index, host, control),
        delete_state=host.life.delete_state if wrote_state else (lambda: None),
        free_ports=lambda: (shut("page", False), shut("page", True)))


def wait_for_stop(control, wait_fn):
    """Block until a stop is asked for: a `stop` command, a signal, or Ctrl+C (which raises here)."""
    if wait_fn:
        wait_fn()
        return
    for name in ("SIGTERM", "SIGBREAK"):
        sig = getattr(signal, name, None)
        if sig is not None:
            with contextlib.suppress(ValueError, OSError):
                signal.signal(sig, lambda *_: control.stopping.set())
    while not control.stopping.wait(1.0):  # a timed wait, so Ctrl+C still gets through on Windows
        pass


def wants_cut(host, saved, ask):
    """True when an answer is being written and the person at the terminal says cut it. Waiting is the default."""
    if "alt" not in (host.life.post_run(saved, "stop", False) or {}):
        return False
    try:
        answer = ask("An answer is still being written. Cut it off now instead of waiting? [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


def _stopped(host, pid):
    return host.life.read_state() is None or not host.life.pid_alive(pid)


def stop_running(host, out, sleep=None, ask=None):
    """`python homeport.py stop`: ask the running Homeport through the loopback API with the state file's token,
    fall back to a signal, then wait for its state file to go."""
    sleep = sleep or time.sleep
    saved = host.life.read_state()
    if not saved or not host.life.pid_alive(saved.get("pid")):
        host.life.delete_state()
        out("Homeport isn't running.")
        return 0
    send = host.life.request_cut if ask and wants_cut(host, saved, ask) else host.life.request_stop
    if not send(saved):
        host.life.signal_stop(saved["pid"])
    for _ in range(STOP_LOOKS):
        if _stopped(host, saved["pid"]):
            out("Homeport stopped.")
            return 0
        sleep(0.5)
    out("Homeport is still stopping. Answers in progress get half a minute; run python homeport.py stop again to check.")
    return 1


def page_handlers(ports, host, live, control, actions, chat=None):
    """The page's request handlers: the snapshot (cached per refresh), the view and the command engine.

    `chat` is an optional Home Chat handler (method, path, headers, body) -> (status, payload).
    On by default; AGL_HOME_CHAT=0 turns it off.
    """
    session = redesign_seams.SESSION
    snap = host.server.cached(lambda: dict(homeport_facts.extras(
        ports, host, snapshot(ports, live), control.project, live.port), sysload=host.sysload(),
        held=session.held_ids(), errored=session.error_ids(), record_text=session.agent_capture(),
        switched_model=switched_model.current()))
    handlers = {"snapshot": snap,
                "telemetry": lambda: telemetry.build(snap()),
                "view": lambda: {**homeport_view.build(snap()), "login": homeport_facts.login_view(host)},
                "run": lambda line, confirm: homeport_actions.run(line, confirm, ports=actions),
                "exact": exact}
    if chat is not None:
        handlers["chat"] = chat
    return handlers


def _listen(ports, host, args, live, control, out, chat=None):
    """The page server on the first free port from the start port; None (and a line to `out`) when all are busy."""
    actions = homeport_ops.action_ports(ports, host, live, control)
    token = host.server.new_token()
    handler = host.server.make_handler(
        handlers=page_handlers(ports, host, live, control, actions, chat=chat),
        assets=host.server.load_assets(host.web_dir), token=token, loopback_host=relay_trim.loopback_host)
    start = start_port(args, ports)
    try:
        server, port = host.server.serve(start, scan=PORT_SCAN, handler=handler)
    except OSError:
        out(f"Homeport could not start: ports {start} to {min(start + PORT_SCAN, 65535)} are all in use. "
            "Close the program that holds one, or pass --port N.")
        return None
    return server, port, token


def serve(args, ports, host, out, wait_fn):
    """Serve the page, start the pass-through beside it, record the state file, and stop in order when a `stop`
    command, a signal or Ctrl+C asks."""
    out = (lambda *_: None) if args.background else out
    running = running_url(host)
    if running:
        out(f"Homeport is already running at {running}. Run python homeport.py stop to end it.")
        return 0
    chat_on = home_chat_core.chat_enabled(flag=getattr(args, "home_chat", False), env=os.environ)
    # The shell wires platform adapters into host.make_chat; app never imports platform.
    chat = host.make_chat(out) if chat_on else None
    tracker = host.log.Tracker()
    live = homeport_facts.Live(tracker, host.history(ports))
    control = homeport_facts.Control(args.project)
    listening = _listen(ports, host, args, live, control, out, chat=chat)
    if listening is None:
        return 1
    server, port, token = listening
    relay_srv, live.port = host.start_relay(ports, tracker, out)
    wrote = record_state(host, port, live.port, token, args.ollama_pid)
    out(address_line(host, port, live.port))
    out("To open the page, run: python homeport.py open")
    if chat_on:
        out(f"Home Chat is on at http://{host.server.HOST}:{port}/ (this PC only).")
    with contextlib.suppress(KeyboardInterrupt):
        wait_for_stop(control, wait_fn)
    guard = _deadline(host, wrote)
    try:
        life_app.stop(stop_steps(host, control, live, {"relay": relay_srv, "page": server}, wrote),
                      host.state() if wrote else {}, trace=getattr(host, "stop_trace", None) if args.background else None)
    finally:
        if guard is not None:
            guard.cancel()
    out("Homeport stopped.")
    return 0


def _deadline(host, wrote):
    """The stop's time limit: past it the process deletes its state file and ends anyway (None when the host
    gives no limit, as in tests)."""
    exit_later = getattr(host, "exit_later", None)
    return exit_later(before=host.life.delete_state if wrote else None) if exit_later else None

