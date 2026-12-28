"""Hand-off CLI shell: turn a Claude Code transcript or .agl/checkpoint.md into HANDOFF.md.

`python run.py handoff [--transcript PATH | --session ID|latest] [--from-checkpoint] [--install-hook]`
"""

import argparse
import os
import sys
from pathlib import Path

from agl.ui import crash
from agl.app import agent_session
from agl.core import handoff as core_handoff
from agl.core.handoff import BACKUP_SUFFIX, MARKER, MAX_TEXT, HandoffError
from agl.platform import agent_files, agent_proc

RUN_PY = Path(__file__).resolve().parent / "run.py"
STDIN_WAIT = agent_proc.STDIN_WAIT

read_records = agent_files.read_records
summarize = core_handoff.summarize_transcript
project_dir_name = core_handoff.project_dir_name
config_dirs = core_handoff.config_dirs
repo_root = agent_proc.repo_root
is_tracked = agent_proc.is_tracked
ensure_ignored = agent_proc.ensure_ignored

def find_transcript(session, repo, home=None, environ=None):
    return agent_files.find_transcript(
        session, repo, Path(home) if home else Path.home(), os.environ if environ is None else environ)

def render(info, transcript, repo, now=None, git_run=None):
    return core_handoff.render(info, transcript, repo, now=now,
                               git_text=lambda args, r: agent_proc.git(args, r, git_run))

def read_hook_stdin(stdin, wait=None):
    return agent_proc.read_hook_stdin(stdin, STDIN_WAIT if wait is None else wait)

def _io_ports():
    return dict(is_tracked=agent_proc.is_tracked, backup_path=agent_files.backup_path, copy2=agent_files.copy2,
                read_existing=agent_files.read_text_if_exists, write_file=agent_files.write_text, marker=MARKER)

def write_handoff(transcript, repo, now=None, git_run=None, out=print):
    return agent_session.write_handoff(
        transcript, repo, now=now, git_run=git_run, out=out,
        read_records=agent_files.read_records, summarize=core_handoff.summarize_transcript,
        render=lambda info, tr, rp, now=None: render(info, tr, rp, now=now, git_run=git_run), **_io_ports())

def write_from_checkpoint(repo, now=None, git_run=None, out=print):
    return agent_session.write_from_checkpoint(
        repo, now=now, git_run=git_run, out=out, read_text=agent_files.read_text_or,
        render=lambda text, src, rp, now=None: core_handoff.render_checkpoint(
            text, src, rp, now=now, git_text=lambda args, r: agent_proc.git(args, r, git_run)),
        **_io_ports())

def hook_command():
    return core_handoff.hook_command(RUN_PY, sys.platform)

def merge_hooks(settings):
    return core_handoff.merge_hooks(settings, hook_command())

def install_hook(repo, input_fn=None, out=print):
    return agent_session.install_hook(
        repo, input_fn=input_fn, out=out, hook_cmd=hook_command, merge=core_handoff.merge_hooks,
        read_text=agent_files.read_text_or, atomic_text_write=agent_files.write_text_atomic,
        copy2=agent_files.copy2, mkdir=agent_files.mkdir, backup_suffix=BACKUP_SUFFIX,
        record=agent_files.record_setup)


def main(argv=None, stdin=None, input_fn=None, home=None, environ=None, cwd=None, git_run=None, out=print):
    ap = argparse.ArgumentParser(prog="run.py handoff",
                                 description="Write HANDOFF.md from a Claude Code transcript (no model call).")
    ap.add_argument("--transcript", metavar="PATH", help="a transcript .jsonl to read")
    ap.add_argument("--session", metavar="ID", help="a session id, or 'latest' (the default)")
    ap.add_argument("--from-checkpoint", action="store_true",
                    help="build HANDOFF.md from .agl/checkpoint.md (works for every coding app)")
    ap.add_argument("--workspace", metavar="PATH",
                    help="with --from-checkpoint: the project folder that holds .agl/checkpoint.md (default: the "
                         "folder the coding app works in)")
    ap.add_argument("--install-hook", action="store_true",
                    help="add rate-limit and pre-compact hooks to this project's .claude/settings.local.json")
    args = ap.parse_args(argv)
    cwd = Path(cwd) if cwd else Path.cwd()
    try:
        repo = repo_root(cwd, git_run)
        if args.install_hook:
            install_hook(repo, input_fn=input_fn, out=out)
            return 0
        if args.from_checkpoint:
            folder = core_handoff.checkpoint_folder(cwd, repo, RUN_PY.parent, args.workspace, is_file=Path.is_file)
            if args.workspace and not folder.is_dir():
                raise HandoffError(f"The --workspace folder was not found: {folder}")
            target = write_from_checkpoint(folder, git_run=git_run, out=out)
            out(f"Wrote {target} from .agl/checkpoint.md")
            ensure_ignored(folder, git_run=git_run, out=out)
            return 0
        payload = {} if (args.transcript or args.session) else read_hook_stdin(stdin if stdin is not None else sys.stdin)
        if payload.get("cwd") and not args.transcript:
            repo = repo_root(payload["cwd"], git_run)
        if args.transcript:
            transcript = Path(args.transcript)
        elif isinstance(payload.get("transcript_path"), str):
            transcript = Path(payload["transcript_path"])
        else:
            transcript = find_transcript(args.session or "latest", repo, home=home, environ=environ)
        if not transcript.is_file():
            raise HandoffError(f"Transcript not found: {transcript}")
        target = write_handoff(transcript, repo, git_run=git_run, out=out)
        out(f"Wrote {target} from {transcript}")
        ensure_ignored(repo, git_run=git_run, out=out)
        out("HANDOFF.md can hold command output and secrets from that transcript. Keep it out of commits.")
        return 0
    except HandoffError as e:
        out(f"[handoff] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(crash.guard(main))
