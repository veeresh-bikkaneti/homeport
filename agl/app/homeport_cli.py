"""Homeport's front door: `stop`, `--once`, the terminal deck, or the page server. The shell parses the arguments and
wires the ports, the host adapters, the deck's drawing function and the typed-line source. This module decides
which path runs. Drawing happens through the injected `render`; nothing here prints.
"""

import os
import time

from agl.app import homeport_facts, homeport_life as life_app, homeport_ops, homeport_serve as serve_app
from agl.core import homeport_commands, homeport_view
from agl.app import homeport_actions


def print_once(ports, out):
    view = homeport_view.build(serve_app.snapshot(ports))
    out(f"{view['word']}. {view['verdict']}")
    for line in view["lines"]:
        out(f"- {line['plain']}")
        if line["raw"]:
            out(f"  {line['raw']}")
    return 0


def answer(line, pending):
    """(line to run, confirmed). A pending question takes y or yes, or `now` after `stop`; anything else cancels
    it, and (None, False) says so."""
    if pending is None:
        return line, False
    word = line.strip().lower()
    if word == "now" and pending.strip().lower() == "stop":
        return "stop now", True
    if word in ("y", "yes"):
        return pending, True
    return None, False


def deck_command(line, pending, actions):
    """(message, pending line) after one typed line. A question waits for y or yes; anything else cancels it."""
    if pending is None and line.endswith("\t"):
        found = homeport_commands.complete(line.rstrip("\t"), actions.choices())
        return ("  |  ".join(found) if found else "Nothing completes that."), None
    line, confirm = answer(line, pending)
    if line is None:
        return "Cancelled.", None
    reply = homeport_actions.run(line, confirm, ports=actions)
    if "ask" in reply:
        more = " Type now to cut it off." if "alt" in reply else ""
        question = f"{reply['ask']} Type y to go ahead, anything else cancels.{more}"
        return ([question, reply["raw"]] if reply.get("raw") else question), line
    if reply.get("log", {}).get("lines"):
        return [reply.get("msg", ""), *reply["log"]["lines"]], None
    return reply.get("msg", ""), None


def _frame(ports, host, args, render, plain, message):
    snap, port = serve_app.snapshot(ports), homeport_facts.pass_port(host, None, host.state())
    if port:
        snap = dict(snap, pass_port=port)  # the deck has none of its own
    view = homeport_view.build(homeport_facts.extras(ports, host, snap, args.project, port))
    return view, "\n".join(render(view, drawer=args.drawer, plain=plain, message=message))


def deck(ports, host, args, out, sleep, plain, commands, render):
    """Draw the terminal deck once per refresh until Ctrl+C or a `stop`: one out() call per frame. Typed lines
    (Enter) run through the command engine; the answer shows under the prompt."""
    clear = "" if plain else "\x1b[H\x1b[2J"
    control = homeport_facts.Control(args.project)
    actions, message, pending = homeport_ops.action_ports(ports, host, None, control), "", None
    try:
        while True:
            batch_msgs = []
            for line in commands() if commands else []:
                message, pending = deck_command(line, pending, actions)
                if message:
                    batch_msgs.extend([message] if isinstance(message, str) else list(message))
            if control.stopping.is_set():
                life_app.stop(serve_app.stop_steps(host, control, None, {}, False), host.state())
                for msg in batch_msgs:
                    out(msg)
                out("Homeport stopped.")
                return 0
            view, text = _frame(ports, host, args, render, plain, message)
            out(clear + text)
            sleep(view["refresh_s"])
    except KeyboardInterrupt:
        return 0


def run(args, ports, host, *, out, wait, sleep, typed, ask, render):
    """Pick the path: stop, --once, --deck, or the page server (the default)."""
    if args.command == "stop":
        return serve_app.stop_running(host, out, sleep=sleep, ask=ask)
    if args.command == "open":
        return serve_app.open_page(host, out)
    if args.once:
        return print_once(ports, out)
    if args.deck:
        plain = args.plain or bool(os.environ.get("NO_COLOR"))
        return deck(ports, host, args, out, sleep or time.sleep, plain, typed, render)
    return serve_app.serve(args, ports, host, out, wait)
