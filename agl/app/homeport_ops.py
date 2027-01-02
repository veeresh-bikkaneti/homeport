"""Homeport ops: the actions the command engine and the page can take on Ollama, the agents and the login.

Platform work arrives through `host` (the adapters the shell wires in) and `ports` (the snapshot reads). This
module imports only agl.core, the sibling app modules and the standard library.
"""

import functools
import time
import types

from agl.app import homeport_facts, homeport_life as life_app
from agl.core import homeport_commands, homeport_settings


def wait_service(host, base, tries=15, sleep=None):
    """True once Ollama answers on `base`, looking once a second for up to `tries` seconds."""
    sleep = sleep or time.sleep
    for _ in range(tries):
        if host.ollama.check_service(base, timeout=1):
            return True
        sleep(1)
    return False


def agent_test(host, name):
    """One live agent test through the probe, recorded in the ledger."""
    result = host.run_probe(host.base, name)
    host.ledger.append(name, result["verdict"], result["reason"])
    return result


def restart_ollama(ports, host, control, context):
    """Restart the Ollama we started, with the `context` word's size (None for a plain restart), then load the
    model that was loaded. Raises OSError when it is not ours: the engine already refuses that before asking."""
    ports.begin()
    rows = ports.ollama.loaded_models()
    model = rows[0]["name"] if rows else None
    base = host.base
    steps = types.SimpleNamespace(
        read_state=host.state, pid_alive=host.life.pid_alive,
        stop_pid=host.life.stop_pid, start_ollama=host.life.start_ollama, merge_state=host.life.merge_state,
        wait_service=lambda: wait_service(host, base), preload=functools.partial(host.ollama.preload, base_url=base))
    keep = homeport_settings.merge(ports.store.load())["keep"]
    life_app.restart_ollama(steps, homeport_commands.CONTEXT_TOKENS.get(context), model=model, keep=keep)
    control.loaded = model or control.loaded


def start_ollama(host):
    """Start Ollama when nothing answers; from then on it is ours to stop and restart."""
    host.life.merge_state({"owns_ollama": True, "ollama_pid": host.life.start_ollama(None)})


def set_login(ports, host, on):
    """Write or remove the Startup-folder file, and keep the `start` setting in step with it."""
    now = host.life.login_set(on)
    if now["available"]:
        ports.store.save(dict(ports.store.load(), start="boot" if now["on"] else "demand"))
    return now


def write_pass_through(write, name, model, url):
    """Write one agent's config to point at `url`. True when a file changed."""
    return bool(write(name, model, url).changed)


def rewire(host, ports, live, name):
    """Point one agent's config at the pass-through. True when a file changed. None when there is no model to name:
    nothing is loaded and LOCAL_LLM_MODEL is not set, so the caller tells the person to load one first."""
    rows = ports.ollama.loaded_models()
    model = rows[0]["name"] if rows else host.configured_model()
    if not model:
        return None
    port = homeport_facts.pass_port(host, live, host.state())
    return write_pass_through(host.write_config, name, model, f"http://{host.server.HOST}:{port}/v1")


def action_ports(ports, host, live, control=None):
    """The ports the command engine runs through, built from the platform adapters the shell passed in."""
    base, control = host.base, control or homeport_facts.Control()

    def mark_loaded(name):
        control.loaded = name

    def facts(fits=True):
        return dict(homeport_facts.facts(ports, host, live, host.state(), fits), project=control.project)

    return types.SimpleNamespace(
        facts=facts, quick_facts=functools.partial(facts, fits=False),
        unload=functools.partial(host.ollama.unload, base_url=base),
        preload=functools.partial(host.ollama.preload, base_url=base),
        keep=lambda: homeport_settings.merge(ports.store.load())["keep"],
        test_model=lambda name: agent_test(host, name),
        restart=lambda context: restart_ollama(ports, host, control, context),
        request_stop=control.stopping.set, cut_now=functools.partial(setattr, control, "cut", True),
        skip_save=functools.partial(setattr, control, "no_save", True),
        start=lambda: start_ollama(host), login=lambda on: set_login(ports, host, on),
        mark_loaded=mark_loaded, pull=lambda tag: host.life.start_pull(tag), read_log=lambda: homeport_facts.read_log(host),
        reindex=lambda: host.life.index_memory(control.project, timeout=host.life.REINDEX_TIMEOUT_S),
        rewire=lambda name: rewire(host, ports, live, name),
        choices=lambda: homeport_commands.choices(homeport_facts.facts(ports, host, live, fits=False)["installed"],
                                                  homeport_facts.rewirable(host)))
