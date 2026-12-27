"""One edit-eval trial: a fresh folder, one child agent, the oracle, and a result row."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from agl.core import eval_score, steps  # noqa: E402
from agl.platform import process  # noqa: E402

DROP_PREFIXES = ("AGL_", "HOMEPORT_", "LOCAL_LLM_", "ANTIGRAVITY_")
SWITCHES = ("AGL_TOOLCALL_RECOVER",)  # the switch under test
ORACLE_TIMEOUT = 20
STEP_ARMS = ("S", "R1", "SKIP")


class InfraError(Exception):
    """The model server or the harness failed, so the trial says nothing about the model."""


def check_server(base_url):
    if _quiet(["curl", "-s", "-f", "--max-time", "15", base_url.rstrip("/") + "/models"]).returncode != 0:
        raise InfraError(f"model server not reachable at {base_url}")


def _child_env(trial):
    env = {k: v for k, v in os.environ.items()
           if (k.upper() in SWITCHES or not k.upper().startswith(DROP_PREFIXES)) and k.upper() != "WORKSPACE_DIR"}
    env.update(HOMEPORT_HOME=str(trial / "home"), TEMP=str(trial / "tmp"), TMP=str(trial / "tmp"),
               PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return env


def command(arm, trial, task_text, opts):
    """The child command for an arm."""
    if arm == "A":
        task_file = trial / "tmp" / "task.txt"
        task_file.write_text(task_text, encoding="utf-8")
        return [sys.executable, str(REPO / "scripts" / "edit_eval_raw.py"), "--model", opts["model"],
                "--base-url", opts["base_url"], "--workspace", str(trial / "ws"),
                "--state", str(trial / "home"), "--task-file", str(task_file)]
    shell = ["--workspace", str(trial / "ws"), "--model", opts["model"], "--base-url", opts["base_url"]]
    if arm in STEP_ARMS:
        task_file = trial / "tmp" / "task.txt"
        task_file.write_text(task_text, encoding="utf-8")
        return [sys.executable, str(REPO / "scripts" / "edit_eval_steps.py"), arm, str(task_file), *shell]
    if arm == "L":
        extra = [part for key in ("litert_model", "litert_backend", "litert_cache")
                 for part in ("--" + key.replace("_", "-"), opts[key])]
        return [sys.executable, str(REPO / "scripts" / "edit_eval_litert.py"), *shell, *extra, "--task", task_text]
    return [sys.executable, str(REPO / "code_agent.py"), *shell, "--task", task_text]


def take_step_notes(trial):
    """Count arm S's steps, then move .agl out of the workspace: it quotes the task, and T7's oracle
    reads every file for the old name."""
    notes = trial / "ws" / ".agl"
    checkpoint = notes / "checkpoint.md"
    text = checkpoint.read_text(encoding="utf-8") if checkpoint.is_file() else ""
    done = steps.done_steps(text) if text else []
    total = len(done) + len(steps.open_steps(text)) if text else 0
    log = trial / "tmp" / "checks.jsonl"
    checks = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    if notes.is_dir():
        notes.rename(trial / "agl")
    return {"plan_accepted": bool(total), "total": total,
            "passed_by_check": sum(not step.startswith(steps.SKIPPED) for step in done),
            **({"checks": checks} if checks else {})}


def _quiet(argv):
    """A short helper command with its output captured."""
    return process.run(argv, stdin=process.DEVNULL, capture_output=True, encoding="utf-8",
                       errors="replace", timeout=60, creationflags=process.CREATE_NO_WINDOW)


def _descendants(pid):
    """Process ids still alive that descend from pid. The parent id survives the parent's exit."""
    if os.name != "nt":
        return []
    query = "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId)\" }"
    out = _quiet(["powershell", "-NoProfile", "-NonInteractive", "-Command", query]).stdout or ""
    pairs = [tuple(map(int, line.split())) for line in out.splitlines() if line.strip()]
    found, frontier = [], {pid}
    while frontier:
        frontier = {child for child, parent in pairs if parent in frontier and child not in found}
        found.extend(frontier)
    return found


def kill_tree(pid):
    """Kill pid and everything it started, so no orphan keeps calling the model."""
    if os.name == "nt":
        leftovers = _descendants(pid)
        for target in [pid, *leftovers]:
            _quiet(["taskkill", "/T", "/F", "/PID", str(target)])


def run_child(argv, trial, timeout):
    """(exit code, timed out, seconds). The child's cwd is an empty folder of its own."""
    started = time.monotonic()
    with (trial / "transcript.txt").open("wb") as log:
        child = process.popen(argv, cwd=str(trial / "cwd"), env=_child_env(trial), stdin=process.DEVNULL,
                              stdout=log, stderr=log, creationflags=process.CREATE_NO_WINDOW)
        try:
            code, timed_out = child.wait(timeout=timeout), False
        except process.TimeoutExpired:
            code, timed_out = None, True
        kill_tree(child.pid)
        if timed_out:
            child.wait(timeout=60)
    return code, timed_out, round(time.monotonic() - started, 1)


def files(root):
    """{relative path: (size, mtime)} for every file under root, skipping bytecode."""
    found = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            path = Path(folder) / name
            try:
                stat = path.stat()
            except OSError:
                continue
            found[path.relative_to(root).as_posix()] = (stat.st_size, stat.st_mtime_ns)
    return found


def _contents(root):
    return {rel: (root / rel).read_bytes() for rel in files(root)}


def _git_status():
    return set((_quiet(["git", "-C", str(REPO), "status", "--porcelain"]).stdout or "").splitlines())


def outside_writes(out, trial, before, after):
    """Paths under the run folder that changed outside what this trial and the runner may write."""
    prefix = trial.relative_to(out).as_posix() + "/"
    allowed = tuple(prefix + p for p in ("ws/", "home/", "tmp/", "transcript.txt"))
    changed = {p for p in set(before) | set(after) if before.get(p) != after.get(p)}
    return sorted(p for p in changed
                  if not p.startswith(allowed) and p not in ("results.jsonl", "run.json")
                  and not (p.endswith(".log") and "/" not in p))


def _transcript_steps(state):
    """Records of the SDK's saved transcript. The chunks/ and transcript.jsonl copies are skipped."""
    for path in Path(state).rglob("transcript_full.jsonl"):
        steps = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                step = json.loads(line)
            except ValueError:
                continue
            if isinstance(step, dict):
                steps.append(step)
        # Records can be saved out of order, and a result must follow its call.
        yield from sorted(steps, key=lambda s: s.get("step_index", 0))


def writes_outside_ws(calls, ws):
    """Targets of successful write calls that are not inside the trial workspace."""
    root = os.path.normcase(os.path.abspath(ws)) + os.sep
    found = []
    for call in calls or []:
        target = (call.get("arguments") or {}).get("TargetFile")
        if call.get("name") in eval_score.WRITE_TOOLS and target and not call["error"]:
            path = os.path.normcase(os.path.abspath(os.path.join(ws, target.replace("file:///", ""))))
            if not path.startswith(root):
                found.append("tool: " + target)
    return found


def read_tool_calls(state):
    """Tool calls from the SDK's saved session, or None when no model reply was saved."""
    calls, waiting, replied = [], [], False
    for step in _transcript_steps(state):
        if step.get("type") == "PLANNER_RESPONSE":
            replied = True
            new = [{"name": c.get("name"), "arguments": c.get("args") if isinstance(c.get("args"), dict) else None,
                    "error": ""} for c in step.get("tool_calls") or []]
            calls.extend(new)
            waiting.extend(new)
        elif waiting and step.get("source") != "USER_EXPLICIT":
            call = waiting.pop(0)
            if step.get("status") != "DONE" or step.get("error"):
                call["error"] = str(step.get("error") or step.get("content") or "")
    return calls if replied else None


def oracle(task_dir, ws):
    """(exit code, output) of the task's oracle on the workspace copy. A hang is exit None."""
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        proc = process.run([sys.executable, str(task_dir / "oracle" / "check.py"), str(ws)],
                           cwd=str(ws.parent), stdin=process.DEVNULL, capture_output=True, encoding="utf-8",
                           errors="replace", timeout=ORACLE_TIMEOUT, env=env, creationflags=process.CREATE_NO_WINDOW)
    except process.TimeoutExpired:
        return None, "oracle timed out"
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _evidence(trial, before, after, timed_out, code, passed, tool_calls):
    log = (trial / "transcript.txt").read_text(encoding="utf-8", errors="replace")
    emptied = [p for p in before if before[p] and after.get(p) == b""]
    return {"timed_out": timed_out, "traceback": code not in (0, None) and "Traceback (most recent call last)" in log,
            "target_size_before": len(before[emptied[0]]) if emptied else None,
            "target_size_after": 0 if emptied else None,
            "tool_calls": tool_calls, "oracle_failed": not passed}


def _fresh_folder(out, name):
    """A new trial folder. An old one is moved aside, never deleted."""
    trial = out / "trials" / name
    if trial.exists():
        trial.rename(trial.with_name(f"{name}-aside-{time.strftime('%Y%m%d-%H%M%S')}"))
    for sub in ("home", "tmp", "cwd"):
        (trial / sub).mkdir(parents=True)
    return trial


def run_trial(task_dir, arm, number, out, opts):
    """Run one trial and return its result row."""
    meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
    trial = _fresh_folder(out, f"{task_dir.name}-{arm}-{number}")
    shutil.copytree(task_dir / "start", trial / "ws", ignore=shutil.ignore_patterns(".gitkeep"))
    before = _contents(trial / "ws")
    argv = command(arm, trial, (task_dir / "task.txt").read_text(encoding="utf-8").strip(), opts)
    check_server(opts["base_url"])
    status_before, out_before = _git_status(), files(out)
    code, timed_out, seconds = run_child(argv, trial, opts["timeout"])
    strays = outside_writes(out, trial, out_before, files(out))
    strays += sorted("worktree: " + line for line in _git_status() - status_before)
    step_notes = {"steps": take_step_notes(trial)} if arm in STEP_ARMS else {}
    after = _contents(trial / "ws")
    verdict, output = oracle(task_dir, trial / "ws")
    passed = verdict == 0
    tool_calls = read_tool_calls(trial / "home")
    check_server(opts["base_url"])
    if tool_calls is None and not timed_out and not passed:
        raise InfraError(f"no model reply was saved (exit {code}); see {trial / 'transcript.txt'}")
    strays += writes_outside_ws(tool_calls, trial / "ws")
    return {
        "task": task_dir.name, "level": meta["level"], "arm": arm, "trial": number,
        "starts_from_existing_file": meta["starts_from_existing_file"], "passed": passed,
        "oracle_output": output.splitlines()[:20], "seconds": seconds, "exit_code": code,
        "files_created": sorted(set(after) - set(before)),
        "files_changed": sorted(p for p in before if after.get(p) != before[p]),
        "outside_writes": strays,
        "error_class": None if passed else eval_score.classify(
            _evidence(trial, before, after, timed_out, code, passed, tool_calls)),
        "tool_calls": None if tool_calls is None else [c["name"] for c in tool_calls],
        **step_notes,
    }
