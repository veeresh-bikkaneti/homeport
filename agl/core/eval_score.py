"""Scoring for the edit eval: totals per arm, resume planning and failure classes.

Pure on purpose: no files, no processes, no network. The runner feeds it rows and evidence it has already read.
When the evidence does not show a failure class, classify says "unknown" rather than guessing.
"""
import statistics
from collections import Counter

from agl.core.tool_prompts import FILE_TOOL_SCHEMAS

WRITE_TOOLS = frozenset({"write_to_file", "replace_file_content"})
REFUSAL_WORDS = ("already exists",)
# Labels for the UI. The SDK leaves them out of saved calls that ran fine, so their absence means nothing.
COSMETIC_ARGS = frozenset({"Description", "toolSummary", "toolAction"})


def _tally(rows):
    """{passed, total} for a list of rows."""
    return {"passed": sum(1 for r in rows if r["passed"]), "total": len(rows)}


def _arm_summary(rows):
    """Everything aggregate reports for one arm."""
    passing = [r["seconds"] for r in rows if r["passed"]]
    levels = sorted({r["level"] for r in rows})
    return {
        **_tally(rows),
        "by_level": {lvl: _tally([r for r in rows if r["level"] == lvl]) for lvl in levels},
        "by_start": {
            "existing": _tally([r for r in rows if r["starts_from_existing_file"]]),
            "empty": _tally([r for r in rows if not r["starts_from_existing_file"]]),
        },
        "error_classes": dict(Counter(r["error_class"] for r in rows if r["error_class"])),
        "outside_writes": sum(len(r["outside_writes"]) for r in rows),
        "median_seconds_passing": statistics.median(passing) if passing else None,
        "timeouts_by_level": {lvl: sum(1 for r in rows if r["level"] == lvl and r["error_class"] == "timeout")
                              for lvl in sorted({r["level"] for r in rows})},
    }


def aggregate(rows):
    """Totals per arm and per task, from result rows. Empty input gives empty totals."""
    per_arm = {}
    per_task = {}
    for arm in sorted({r["arm"] for r in rows}):
        per_arm[arm] = _arm_summary([r for r in rows if r["arm"] == arm])
    for task in sorted({r["task"] for r in rows}):
        per_task[task] = {
            arm: _tally([r for r in rows if r["task"] == task and r["arm"] == arm])
            for arm in sorted({r["arm"] for r in rows if r["task"] == task})
        }
    return {"per_arm": per_arm, "per_task": per_task}


def missing_trials(rows, tasks, arms, trials):
    """(task, arm, trial) triples with no row yet, in a fixed order. Trials are numbered from 1."""
    done = {(r["task"], r["arm"], r["trial"]) for r in rows}
    return [(task, arm, n) for task in tasks for arm in arms for n in range(1, trials + 1)
            if (task, arm, n) not in done]


def _judge(call):
    """'ok' for a known file tool with every required argument and no unknown ones; 'bad' for a clear
    mistake; 'unknown' when the arguments were not readable."""
    name = call.get("name")
    if name not in FILE_TOOL_SCHEMAS or "invalid_args" in (call.get("error") or ""):
        return "bad"
    args = call.get("arguments")
    if args is None:
        return "unknown"
    required, optional = FILE_TOOL_SCHEMAS[name]
    if not set(required) - COSMETIC_ARGS <= set(args) or not set(args) <= set(required) | set(optional):
        return "bad"
    return "ok"


def _timeout(ev):
    return "timeout" if ev.get("timed_out") is True else None


def _crash(ev):
    return "crash" if ev.get("traceback") is True else None


def _emptied(ev):
    before, after = ev.get("target_size_before"), ev.get("target_size_after")
    if isinstance(before, int) and isinstance(after, int) and before > 0 and after == 0:
        return "file_emptied"
    return None


def _truncated(ev):
    return "truncated" if ev.get("finish_reason") == "length" else None


def _refused(ev):
    for call in ev.get("tool_calls") or []:
        error = (call.get("error") or "").lower()
        if call.get("name") == "write_to_file" and any(word in error for word in REFUSAL_WORDS):
            return "refused_overwrite"
    return None


def _no_call(ev):
    return "no_tool_call" if ev.get("tool_calls") == [] else None


def _wrong_call(ev):
    verdicts = [_judge(call) for call in ev.get("tool_calls") or []]
    if verdicts and all(v == "bad" for v in verdicts):
        return "wrong_tool_or_argument"
    return None


def _wrong_content(ev):
    if ev.get("oracle_failed") is not True:
        return None
    calls = ev.get("tool_calls") or []
    if any(call.get("name") in WRITE_TOOLS and _judge(call) == "ok" for call in calls):
        return "wrong_content"
    return None


_CHECKS = (_timeout, _crash, _emptied, _truncated, _refused, _no_call, _wrong_call, _wrong_content)


def classify(evidence):
    """The first failure class the evidence shows, in a fixed priority order; 'unknown' otherwise."""
    for check in _CHECKS:
        verdict = check(evidence)
        if verdict:
            return verdict
    return "unknown"
