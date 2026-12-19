#!/usr/bin/env python3
"""Homeport: 1-Command Plug & Play Bootstrap (write_to_file)."""

import argparse
import os
import sys

import app_roots, runlog
from agl.app import agent, app_choice, bootstrap, doctor, pick, ports as app_ports, scripted_input
from agl.app import probe as probe_app, server, uninstall
from agl.platform import uninstall_ops
from agl.platform import config, hardware, homeport_life, http, ollama, process, state, userdata
from agl.ui import banner, pick_menu
from agl.ui.cli_help import FLAGS

banner.setup_console()
banner.use_agent_setup(app_roots.agent_setup)
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
UPGRADE_STATE_FILE = os.path.join(PROJECT_DIR, ".antigravity_upgrade_state.json")
_SETUP_ONLY = False

def build_ports():
    """One explicit ports object per call: run globals are read here, at call time."""
    from agl.platform import claim_store, step_io, web_search
    return app_ports.AppPorts(
        banner,
        pick_menu,
        config,
        hardware,
        ollama,
        process,
        state,
        http,
        roots=app_roots, project_dir=PROJECT_DIR, open_page=homeport_life.open_file,
        env_file=os.path.join(PROJECT_DIR, ".env"),
        upgrade_state_file=UPGRADE_STATE_FILE,
        setup_only=_SETUP_ONLY,
        out=banner.out,
        index_memory=_index_memory, claim_store=None,
        open_claim_store=lambda: claim_store.ClaimStore(
            os.path.join(PROJECT_DIR, ".claim_cache.sqlite")),
        web_search=web_search, step_io=step_io,
        homeport=homeport_life, open_browser=homeport_life.open_browser,
    )

def _index_memory():
    import memory  # lazy: the memory index loads only when the shell asks for it
    return memory.index_for_probe()

def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Plug-and-play bootstrap for Homeport with a local Ollama model."
    )
    for names, kwargs in FLAGS:
        ap.add_argument(*names, **kwargs)
    args = ap.parse_args(argv)
    if args.monitor and args.no_monitor:
        ap.error("--monitor and --no-monitor do opposite things; pick one")
    if args.model and args.model_flag and args.model != args.model_flag:
        ap.error("give the model once: python run.py <tag> or --model <tag>")
    args.model = args.model_flag or args.model
    # No --agent: the app may still come from .env, so handle_agent refuses a shell choice later.
    if args.agent == "shell" and app_choice.refused_flag(args):
        ap.error(app_choice.refusal(app_choice.refused_flag(args)))
    claude_flags = (("--doctor", args.doctor), ("--copy-user-settings", args.copy_user_settings),
                    ("--resume-from", args.resume_from))
    for flag, on in claude_flags:
        if on and args.agent != "claude":
            ap.error(f"{flag} needs --agent claude")
    if args.resume_from and args.continue_local:
        ap.error("--resume-from and --continue-local do different things; pick one")
    return args

def _dispatch_simple(args, ports):
    if args.check_install_dir:
        return bootstrap.check_safe_install_dir(ports.PROJECT_DIR, ports=ports, out=banner.out)
    if getattr(args, "uninstall", False):
        sys.exit(uninstall.run_uninstall(
            project_dir=PROJECT_DIR, data_dir=userdata.data_dir(), yes=args.yes,
            out=banner.out, stop_server=homeport_life.stop_running, system=uninstall_ops,
            remove_startup=lambda: homeport_life.login_set(False)))
    if args.coding_apps:
        import coding_apps

        backend = "openai" if ports.environ_get("LOCAL_LLM_BACKEND") == "openai" else "ollama"
        model = args.model or ports.environ_get("LOCAL_LLM_MODEL") or "<your-model>"
        text = "\n".join(coding_apps.lines(model, config.llm_base_url(), backend))
        banner.safe_print(text, out=banner.out)
        return True
    if args.doctor:
        import agent_setup

        return agent_setup.claude_doctor() or True
    if args.setup_doctor:
        sys.exit(doctor.run_doctor(ports=ports, out=banner.out))
    if args.probe:
        sys.exit(probe_app.run_probe_command(args, ports=ports, out=banner.out))
    if args.check_upgrades:
        sys.exit(pick.run_check_upgrades(ports=ports, out=banner.out))
    if args.sync_memory:
        import memory  # lazy, like the index call: sqlite loads only when this runs
        try:
            memory.cmd_sync(argparse.Namespace())
        except Exception as exc:
            banner.out(f"Error syncing memory: {exc}")
        return True
    return False

def _deck_in_foreground(plain):
    """`--monitor`: the terminal deck in this window until Ctrl+C."""
    import homeport

    return homeport.main(["--deck"] + (["--plain"] if plain else []))

def _monitor(args):
    return args.monitor and _deck_in_foreground(args.plain) is not None

def _run_serve(args):
    if not args.serve:
        return False
    import serve

    argv = ["--host", args.host] if args.host else []
    argv += ["--port", str(args.port)] if args.port is not None else []
    return serve.main(argv) or True

def _run_shell(model, base_api, ports):
    import asyncio
    try:
        result = agent.run_agent(model, base_api, ports=ports, out=banner.out,
                                 input_fn=scripted_input.chat_input())
        if asyncio.iscoroutine(result):
            asyncio.run(result)
    except KeyboardInterrupt:
        banner.out("\n\n👋 Goodbye!\n")
        sys.exit(0)

def _main(argv=None):
    raw = sys.argv[1:] if argv is None else list(argv)
    if raw and raw[0] == "handoff":
        import handoff
        sys.exit(handoff.main(raw[1:]))
    args, ports = parse_args(argv), build_ports()
    banner.set_plain(args.plain)
    scripted_input.apply(args, banner.out)  # --answers: no flag, no change
    if _dispatch_simple(args, ports):
        return
    ports.print_header()
    bootstrap.check_safe_install_dir(ports.PROJECT_DIR, ports=ports, out=banner.out)
    if not bootstrap.is_in_venv():
        bootstrap.bootstrap_venv(ports=ports, out=banner.out)
        return
    if _run_serve(args):
        return
    setup = server.setup_backend(args, ports=ports, out=banner.out)
    if setup is None:
        sys.exit(1)
    base_api, host, backend, interactive = setup
    if _monitor(args):
        return
    try:
        if backend == "openai":
            model = pick_menu.select_openai_model(
                base_api, args.model, ports=ports, out=banner.out, interactive=interactive
            )
        else:
            ask = lambda *a, **k: pick_menu.ask_which_model(*a, ports=ports, out=banner.out, **k)
            model = pick.select_and_pull_model(
                host,
                args.model,
                interactive=interactive,
                scan_library=args.scan_library,
                ports=ports,
                out=banner.out,
                ask=ask,
                stage=banner.stage,
            )
    except KeyboardInterrupt:
        banner.out("\nStopped with Ctrl+C. Nothing was saved. Run python run.py to start again.")
        sys.exit(130)
    if not model:
        sys.exit(1)
    agent.handle_agent(args, model, base_api, interactive, ports=ports, out=banner.out)
    probe_app.check_or_update_memory(ports=ports, out=banner.out)
    _run_shell(model, base_api, ports)

def main(argv=None):
    state.load_env(os.path.join(PROJECT_DIR, ".env"))
    # Raw scan: the log tee would recreate logs/ (uninstall deletes it); the parser runs later.
    off = os.environ.get("HOMEPORT_NO_RUN_LOG") or os.environ.get("ANTIGRAVITY_NO_RUN_LOG")
    no_log = off or "--uninstall" in (sys.argv[1:] if argv is None else argv)
    with scripted_input.guard():  # input() and stdout come back however the run ends
        if no_log:
            return _main(argv)  # no log tee: uninstall deletes logs/, so it must not recreate it
        with runlog.tee(os.path.join(PROJECT_DIR, "logs")):
            return _main(argv)

if __name__ == "__main__":
    main()
