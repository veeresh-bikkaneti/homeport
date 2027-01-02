#!/usr/bin/env python3
"""Homeport: a live page for your local model service, on this PC only.

`python homeport.py --once` prints the verdict and the readings and exits. `python homeport.py` starts the
page on 127.0.0.1 and prints the address actually used. Ports are scanned: the saved `port` setting (or
11436) first, then the next 19 when one is busy. `python homeport.py stop` ends a running Homeport. Homeport
only restarts or stops an Ollama that run.py (or Homeport itself) started; any other Ollama is left alone.

This file is the shell: it parses arguments, wires the platform adapters into the app layer and calls
agl.app.homeport_cli. The logic lives in agl/app/homeport_*.py.
"""
import argparse
import collections
import os
import sys
import threading
import time
import types

from agl.ui import crash  # first: it catches errors in the imports below
import agent_setup
import probe
import relay
from agl.app import home_chat_http, homeport_actions, homeport_cli, homeport_facts, homeport_ops, homeport_serve, scripted_input
from agl.app import homeport_life as life_app
from agl.platform import download_size, home_chat_model, home_chat_store, homeport_exit, homeport_life as life, homeport_log, homeport_server, homeport_wiring, ollama, relay_server, runlog
from agl.platform.home_chat_store import PersonaStore
from agl.platform import state as ledger, sysload
from agl.ui import homeport_deck

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agl", "ui", "homeport_web")
STOP_LOOKS = homeport_serve.STOP_LOOKS  # re-exported: the stop tests read it here
Control, Live = homeport_facts.Control, homeport_facts.Live


def _ports():
    """The snapshot reads: Ollama, the GPU and the saved settings, begun once per refresh."""
    return homeport_wiring.wire()


def _hooks(tracker):
    """The pass-through's two hooks, logging each finished row through the platform append."""
    return homeport_serve.hooks(tracker, lambda row: homeport_log.append(row))


def _host(base=None):
    """The platform adapters and the root helpers the app layer calls, wired here and nowhere else."""
    resolved = base or homeport_wiring.ollama_base()
    call, stream = home_chat_model.relay_calls(resolved, life.read_state, os.getpid())
    return types.SimpleNamespace(
        life=life, ollama=ollama, log=homeport_log, server=homeport_server, relay=relay_server, ledger=ledger,
        base=resolved, configured_model=homeport_wiring.configured_model,
        write_config=agent_setup.write_config, opencode_schema=agent_setup.OPENCODE_SCHEMA,
        resolve_size=download_size.resolve, log_path=runlog.log_path, run_probe=probe.run_probe,
        relay_port=relay.PORT, relay_scan=relay.SCAN, relay_window=relay.WINDOW, web_dir=WEB_DIR, hooks=_hooks,
        history=lambda ports: _history(ports), start_relay=lambda ports, tracker, out: _start_relay(ports, tracker, out),
        sysload=sysload.SAMPLER.sample, agent_texts=lambda: _agent_texts(), state=lambda: _state(), exit_later=homeport_exit.exit_later, stop_trace=homeport_exit.trace,
        make_chat=lambda out: home_chat_http.bound_handler(
            PersonaStore(home_chat_store.default_dir(), home_chat_model.chat_embedder, answer=home_chat_model.answering),
            call, out, model_stream=stream, window_of=home_chat_model.chat_window))


def _stdin_lines():
    """A getter for the lines typed since the last call. A daemon thread reads them; the deck never blocks."""
    waiting = collections.deque()

    def read():
        for raw in sys.stdin:
            waiting.append(raw.rstrip("\n"))

    threading.Thread(target=read, daemon=True).start()
    return lambda: [waiting.popleft() for _ in range(len(waiting))]


def _parser():
    ap = argparse.ArgumentParser(prog="homeport.py", description="Homeport: a live page for your local model service.")
    ap.add_argument("--port", type=int, default=None, help="the first port to try (default: the saved port, else 11436)")
    ap.add_argument("--once", action="store_true", help="print the verdict and the readings once, then exit")
    ap.add_argument("--deck", action="store_true", help="draw the terminal deck and refresh it until Ctrl+C")
    ap.add_argument("--commands", metavar="FILE", default=None, help="with --deck: run each line of FILE as a deck command, in order")
    ap.add_argument("--plain", action="store_true", help="no colour, ASCII only (NO_COLOR also sets this)")
    ap.add_argument("--drawer", type=int, choices=range(6), default=0, metavar="N", help="deck drawer 0-5 (default 0)")
    ap.add_argument("command", nargs="?", choices=["open", "stop"],
                    help="open: show the running page in your browser; stop: end the Homeport that is running")
    ap.add_argument("--background", action="store_true", help="print nothing (run.py and start at login use this)")
    ap.add_argument("--ollama-pid", type=int, default=None, help="the pid of the Ollama run.py started, so Homeport may restart it")
    ap.add_argument("--project", default=None, help="a project folder: its memory index is saved when Homeport stops")
    ap.add_argument("--home-chat", action="store_true", help="turn on Home Chat (family web chat with personas) even if AGL_HOME_CHAT=0; on by default")
    return ap


def main(argv=None, out=print, wait=None, sleep=None, commands=None, ask=None, env_file=None):
    args = _parser().parse_args(argv)
    if env_file:  # only the command line passes it, so tests never read a real .env
        ledger.load_env(env_file)
    typed = commands or scripted_input.deck_commands(args) or (_stdin_lines() if args.deck and sys.stdin.isatty() else None)
    return homeport_cli.run(args, _ports(), _host(), out=out, wait=wait, sleep=sleep, typed=typed, ask=ask,
                            render=homeport_deck.render)


# Names that tests and older callers reach through this module. Each keeps its old signature and wires the host.
_deck_command = homeport_cli.deck_command
_facts = lambda ports, live, state=None: homeport_facts.facts(ports, _host(), live, state)  # noqa: E731
_state = lambda: homeport_facts.saved_state(_host())  # noqa: E731
_agent_texts = lambda: homeport_facts.agent_texts(_host())  # noqa: E731
_start_relay = lambda ports, tracker, out: homeport_serve.start_relay(ports, _host(), tracker, out)  # noqa: E731
_history = lambda ports: homeport_serve.history(ports, _host())  # noqa: E731
_pull_plan = lambda tag, resolve=None, disk=None: homeport_facts.pull_plan(_host(), tag, resolve, disk)  # noqa: E731
_action_ports = lambda ports, live, control=None: homeport_ops.action_ports(ports, _host(), live, control)  # noqa: E731
_set_login = lambda ports, on: homeport_ops.set_login(ports, _host(), on)  # noqa: E731
_test_model = lambda base, name: homeport_ops.agent_test(_host(base), name)  # noqa: E731
_restart_ollama = lambda ports, control, base, context: homeport_ops.restart_ollama(ports, _host(base), control, context)  # noqa: E731
_stop_steps = lambda control, live, servers, base, wrote: homeport_serve.stop_steps(_host(base), control, live, servers, wrote)  # noqa: E731
_rewire = lambda write, name, model, port: homeport_ops.write_pass_through(  # noqa: E731
    write, name, model, f"http://{homeport_server.HOST}:{port}/v1")


if __name__ == "__main__":
    homeport_exit.end_process(crash.guard(main, ask=input if sys.stdin and sys.stdin.isatty() else None,
                  env_file=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")))
