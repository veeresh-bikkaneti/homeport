#!/usr/bin/env python3
"""Homeport - Developer Coding Agent CLI & Interactive Shell (google-antigravity + Ollama, with project memory).
The session lives in agl/app/agent_code.py and the text in agl/ui/agent_print.py. Try --task "Build a FastAPI API".
"""

import argparse
import asyncio
import functools
import os
import sys

try:  # load .env next to this script, not from the working folder
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass

if sys.platform == "win32":  # UTF-8 console output, so charmap errors cannot stop a reply
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    from agl.app import agent_code, agent_state
    from agl.app.agent_session import resolve_model
    from agl.platform import config, http, ollama, step_io, task_report, userdata
    from agl.ui import agent_print, cli_help, crash
    import agent_setup  # the stage 4 window reader; `/steps` reads the window when it runs
except ImportError:  # a bare copy of this script, with no agl/ beside it (tests copy it that way)
    agent_code = agent_state = http = config = ollama = step_io = task_report = userdata = cli_help = agent_setup = crash = None
try:
    import memory
    from agl.platform.embeddings import EmbeddingProvider
    from agl.platform.memory_store import MemoryDatabase
    from memory import MemorySearcher, WIKI_DIR
except ImportError:  # the memory engine is optional: without it /memory says so and tasks run without it
    memory = None
    WIKI_DIR = None
_BASE_HELP = (f"OpenAI-compatible server endpoint (e.g., {config.LLM_BASE_URL})." if config
              else "OpenAI-compatible server endpoint.")

def _memory_search(query, limit):
    """Ranked memory hits for a query, or None when the memory engine is not available."""
    if memory is None:
        return None
    return MemorySearcher(MemoryDatabase(memory.DB_PATH), EmbeddingProvider(memory.OLLAMA_API_BASE)).search(query, limit=limit)


def _sdk(show=None):
    """The SDK, imported lazily so --help works without it. Missing: say so and stop."""
    try:
        from google.antigravity import Agent, LocalOpenAIAgentConfig
        from google.antigravity.hooks import policy
        from google.antigravity.types import CapabilitiesConfig
    except ImportError as exc:
        agent_print.missing_sdk(detail=str(exc))
        sys.exit(1)
    os.environ.update(http.loopback_no_proxy(os.environ))  # the SDK's calls stay on this PC
    return agent_code.Sdk(Agent, agent_state.with_state(LocalOpenAIAgentConfig, userdata.data_dir), policy, CapabilitiesConfig,
                          show and functools.partial(agent_code.reported_capabilities, show))


def _steps_cfg(model, base_url):
    win = lambda: None if agent_setup is None or os.environ.get("LOCAL_LLM_BACKEND") == "openai" else agent_setup.live_window(model, base_url)  # noqa: E731
    return {"ports": argparse.Namespace(step_io=step_io, task_report=task_report), "window_of": win}

async def run_interactive_session(base_url, model, workspace_dir, with_memory=False, show=None):
    await agent_code.run_interactive_session(base_url, model, workspace_dir, with_memory, sdk=_sdk(show),
                                             input_fn=input, memory_search=_memory_search, wiki_dir=WIKI_DIR,
                                             view=agent_print, steps=_steps_cfg(model, base_url))

async def run_one_shot(base_url, model, workspace_dir, task, with_memory=False, show=None):
    steps = _steps_cfg(model, base_url)
    await agent_code.run_one_shot(base_url, model, workspace_dir, task, with_memory, sdk=_sdk(show),
                                  memory_search=_memory_search, task_report=task_report, view=agent_print,
                                  input_fn=input, window_of=steps["window_of"], steps=steps)


def _parser():
    parser = argparse.ArgumentParser(description="Homeport Developer Coding Agent",
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--workspace", "-w", help="Target workspace directory where the agent reads and writes code.",
                        default=os.environ.get("WORKSPACE_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "workspace")))
    parser.add_argument("--task", "-t", default=None, help="One-shot autonomous coding task. If omitted, starts interactive shell.")
    parser.add_argument("--model", "-m", default=None, help="Model name (e.g., qwen2.5:14b, llama3.1:8b, mistral-nemo).")
    parser.add_argument("--base-url", "-u", default=None, help=_BASE_HELP)
    parser.add_argument("--with-memory", action="store_true",
                        help="Augment tasks with relevant project memory from SQLite hybrid store.")
    parser.add_argument("--cpu", action=cli_help._Cpu if cli_help else "store_true",
                        help=cli_help.HELP["cpu"] if cli_help else "CPU only (same as HOMEPORT_CPU_ONLY=1).")
    return parser
def _bare_copy(args):
    """No agl/ beside this script: only the no-model answer works. Exit 2 like the full shell."""
    if args.model or os.environ.get("LOCAL_LLM_MODEL"):
        sys.stderr.write("agl/ is missing next to code_agent.py, so the coding shell cannot start.\n")
        return 1
    sys.stdout.write("No model chosen yet. Run python run.py first, or pass --model.\n")
    return 2


def main():
    args = _parser().parse_args()
    if agent_code is None:
        sys.exit(_bare_copy(args))
    args.model, args.base_url = resolve_model(args.model, environ=os.environ, default_base_url=config.LLM_BASE_URL,
                                               cli_base_url=args.base_url)
    if not args.model:
        agent_print.no_model()
        sys.exit(2)
    args.model = agent_code.maybe_cpu_copy(args.model, args.base_url, environ=os.environ, ollama_mod=ollama)
    if args.task:
        asyncio.run(run_one_shot(args.base_url, args.model, args.workspace, args.task, with_memory=args.with_memory, show=ollama.show))
    else:
        asyncio.run(run_interactive_session(args.base_url, args.model, args.workspace, with_memory=args.with_memory, show=ollama.show))


if __name__ == "__main__":
    crash.guard(main) if crash else main()
