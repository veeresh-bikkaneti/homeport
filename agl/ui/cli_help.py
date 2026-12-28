"""CLI help text for run.py's argument parser.

The ui layer owns terminal text, so the parser in the shell stays thin: it wires the
options and their validation, the sentences a user reads live here.
"""

import argparse
import os

from agl.core.flags import CPU_ONLY_FLAG, OFFLINE_FLAG

HELP = {
    "model": "Ollama model to use (pulled if missing)",
    "model_flag": "same as the positional model",
    "serve": "start the Memory Search web page + API (search only, not chat; needs no Ollama)",
    "host": "with --serve: bind address",
    "port": "with --serve: port (default: a free one)",
    "check_upgrades": (
        "list catalog models that beat your best installed one and fit this PC; "
        "report only, never pulls"
    ),
    "probe": (
        "run one live tool call against the model and record pass or fail "
        "in the local ledger, then exit"
    ),
    "scan_library": (
        "also list models read off ollama.com/library (reads HTML, so it can break; "
        "the curated list stays)"
    ),
    "yes": (
        "skip the menu and every question: use the best installed model, or exit 1 "
        "and print the ollama pull command. Never downloads"
    ),
    "sync_memory": "re-index the memory fabric and exit",
    "plain": "no colour, no art, ASCII only (NO_COLOR does the same)",
    "agent": (
        "coding agent to land in: shell (Antigravity SDK), or pi / opencode / codex / claude "
        "pre-configured for your local model. Without it, the first setup run asks and saves "
        "the answer as HOMEPORT_CODING_APP in .env"
    ),
    "agent_config_only": (
        "with --agent, or the app saved as HOMEPORT_CODING_APP: write the agent's config, "
        "print how to start it, and exit"
    ),
    "workspace": (
        "with --agent, or the app saved as HOMEPORT_CODING_APP: the project folder the agent works in (default: the folder you "
        "ran this from, or this repo's workspace/ folder when you run it from here)"
    ),
    "continue_local": (
        "with --agent, or the app saved as HOMEPORT_CODING_APP: start with the prompt that makes the agent read HANDOFF.md and carry on"
    ),
    "coding_apps": (
        "print how to connect VS Code, Continue, terminal agents, Antigravity and "
        "Gemini CLI to your model, then exit"
    ),
    "doctor": (
        "with --agent claude: read-only check for settings that send normal Claude "
        "Code sessions to a local model"
    ),
    "setup_doctor": (
        "check Python, the virtual environment, Ollama, the installed and loaded models (with window) and the log folder, "
        "print one next command, then exit. After a crash, attach logs/errors.log to the bug report too"
    ),
    "copy_user_settings": (
        "with --agent claude: copy (once) a safe slice of ~/.claude into ~/.claude-local"
    ),
    "resume_from": (
        "with --agent claude: EXPERIMENTAL, fork a Claude Code session into the local model"
    ),
    "monitor": (
        "after step 2, run the Homeport terminal deck in this window until Ctrl+C "
        "(no background Homeport this run, and the model picker is skipped)"
    ),
    "no_monitor": "do not start Homeport in the background for this run",
    "answers": (
        "answer each question from FILE, one line per question, in order, as if you typed it (not with --yes)"
    ),
    "script": (
        "type the chat's lines from FILE, one line per message, in order; "
        "when the file ends the chat says goodbye (not with --yes)"
    ),
    "transcript": (
        "write every prompt and reply, with a timestamp and tokens hidden, to FILE (needs --script)"
    ),
    "offline": "no online lookups and no model downloads (same as HOMEPORT_OFFLINE=1)",
    "cpu": "CPU only: fit models to RAM, send num_gpu: 0 on relay calls, and offer a -cpu copy for the coding shell (same as HOMEPORT_CPU_ONLY=1)",
    "uninstall": (
        "remove Homeport's own runtime state (venv, .env, logs, caches and the data folder), "
        "show the exact paths first and ask before deleting; your workspace/ projects are kept"
    ),
}

class _Offline(argparse.Action):
    """Sets the variable as it parses, so the whole process and its children see it."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, default=False, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        os.environ[OFFLINE_FLAG] = "1"
        setattr(namespace, self.dest, True)


class _Cpu(argparse.Action):
    """Sets HOMEPORT_CPU_ONLY=1 as it parses, so the whole process and its children see it."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, default=False, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        os.environ[CPU_ONLY_FLAG] = "1"
        setattr(namespace, self.dest, True)


_TRUE = {"action": "store_true"}
_SHELL_AGENTS = ["shell", "pi", "opencode", "codex", "claude"]

# One row per run.py option: (names, add_argument keywords). run.py loops over this table so the parser
# stays a few lines; the order is the order --help prints.
FLAGS = (
    (("model",), {"nargs": "?", "help": HELP["model"]}),
    (("--model",), {"dest": "model_flag", "metavar": "TAG", "help": HELP["model_flag"]}),
    (("--serve",), {**_TRUE, "help": HELP["serve"]}),
    (("--host",), {"help": HELP["host"]}),
    (("--port",), {"type": int, "help": HELP["port"]}),
    (("--check-upgrades",), {**_TRUE, "help": HELP["check_upgrades"]}),
    (("--probe",), {**_TRUE, "help": HELP["probe"]}),
    (("--scan-library",), {**_TRUE, "help": HELP["scan_library"]}),
    (("-y", "--yes"), {**_TRUE, "help": HELP["yes"]}),
    (("--sync-memory",), {**_TRUE, "help": HELP["sync_memory"]}),
    (("--plain",), {**_TRUE, "help": HELP["plain"]}),
    (("--offline",), {"action": _Offline, "help": HELP["offline"]}),
    (("--cpu",), {"action": _Cpu, "help": HELP["cpu"]}),
    (("--agent",), {"choices": _SHELL_AGENTS, "default": None, "help": HELP["agent"]}),
    (("--agent-config-only",), {**_TRUE, "help": HELP["agent_config_only"]}),
    (("--workspace",), {"metavar": "PATH", "help": HELP["workspace"]}),
    (("--continue-local",), {**_TRUE, "help": HELP["continue_local"]}),
    (("--coding-apps",), {**_TRUE, "help": HELP["coding_apps"]}),
    (("--doctor",), {**_TRUE, "help": HELP["doctor"]}),
    (("--setup-doctor",), {**_TRUE, "help": HELP["setup_doctor"]}),
    (("--copy-user-settings",), {**_TRUE, "help": HELP["copy_user_settings"]}),
    (("--resume-from",), {"metavar": "ID|latest", "help": HELP["resume_from"]}),
    (("--monitor",), {**_TRUE, "help": HELP["monitor"]}),
    (("--no-monitor",), {**_TRUE, "help": HELP["no_monitor"]}),
    (("--answers",), {"metavar": "FILE", "help": HELP["answers"]}),
    (("--script",), {"metavar": "FILE", "help": HELP["script"]}),
    (("--transcript",), {"metavar": "FILE", "help": HELP["transcript"]}),
    (("--uninstall",), {**_TRUE, "help": HELP["uninstall"]}),
    # hidden: setup.bat calls it to refuse a Windows system folder before any setup step
    (("--check-install-dir",), {**_TRUE, "help": argparse.SUPPRESS}),
)
