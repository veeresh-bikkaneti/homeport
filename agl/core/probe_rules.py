"""Rules for the live tool probe: the prompt, the tool schemas, the request and reply shapes, the tool-call
bookkeeping, the verdict and the result. Stdlib only, no I/O: the file work lives in agl/platform/probe_files.py.
"""
import json
import re
from dataclasses import dataclass

REASON_CAP = 200
PROMPT = ("Use your tools. First call read_file with path seed.md; it holds one line of the form MARKER=<value>. "
          "Then call write_file with path output.md and content set to just the <value> part, nothing else. "
          "Do not explain, just make the two tool calls.")
TOOLS = [
    {"type": "function", "function": {
        "name": "read_file", "description": "Read a text file from the working folder.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "write_file", "description": "Write a text file in the working folder.",
        "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                       "required": ["path", "content"]}}},
]


@dataclass
class ProbeState:
    """Everything the loop learns: token and call counts, the flags, the server's exception name."""

    tokens: int = 0
    calls: int = 0
    tool_seen: bool = False
    outside: bool = False
    looped: bool = False
    malformed: bool = False
    timed_out: bool = False
    errored: str = ""
    errored_reason: str = ""
    wrote_as_text: bool = False


def clean_path(path):
    """The path as a relative, slash-separated text, or None when its text alone would land outside the folder
    (absolute, a drive letter, a "..")."""
    if not isinstance(path, str) or not path.strip() or "\x00" in path:
        return None
    # Same answer on every OS: a backslash is a separator, and a drive letter, a leading slash or any ".." is out.
    path = path.replace("\\", "/")
    if path.startswith("/") or re.match(r"[A-Za-z]:", path) or ".." in path.split("/"):
        return None
    return path


def function_of(call):
    """The call's function object, or None when the model sent something else (a string, a list, null)."""
    fn = call.get("function")
    return fn if isinstance(fn, dict) and isinstance(fn.get("name"), str) else None


def tool_args(fn):
    """The call's arguments as a dict, or None when they are not one (bad JSON, a list, a number)."""
    raw = fn.get("arguments")
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw) if isinstance(raw, str) else None
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def request_body(model, messages):
    """The chat-completions body the probe sends on every turn."""
    return {"model": model, "messages": messages, "tools": TOOLS, "stream": False, "temperature": 0}


def parse_reply(reply):
    """(message, raw tool_calls, completion tokens) from a chat reply. Raises ValueError when the shape is wrong."""
    message = reply["choices"][0]["message"]
    if not isinstance(message, dict):
        raise ValueError("message is not an object")
    raw_calls = message.get("tool_calls") or []
    if not isinstance(raw_calls, list):
        raise ValueError("tool_calls is not a list")
    used = (reply.get("usage") or {}).get("completion_tokens")
    tokens = used if isinstance(used, int) and not isinstance(used, bool) and used > 0 else 0
    return message, raw_calls, tokens


def run_calls(messages, folder, tool_calls, state, max_calls, run_tool):
    """Run each tool call with run_tool(folder, name, args) -> (text, outside flag) and append its result.
    Stops on the first outside, looped or malformed call."""
    for call in tool_calls:
        state.calls += 1
        if state.calls > max_calls:
            state.looped = True
            return
        fn = function_of(call)
        if fn is None:
            state.malformed = True
            return
        text, bad_path = run_tool(folder, fn["name"], tool_args(fn))
        if bad_path:
            state.outside = True
            return
        messages.append({"role": "tool", "tool_call_id": call.get("id") or f"call_{state.calls}", "content": text})


def error_reason(exc_name, body, model):
    """Plain-words probe failure reason parsed from an HTTP error body, or '' to use the generic message."""
    if not body:
        return ""
    text = body
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
            text = parsed["error"]
    except Exception:
        pass
    if "does not support tools" in text.lower():
        return f"{model} does not support tool calls, so the probe can't run"
    return ""


def verdict_of(state, max_calls, timeout):
    """The first failed check as (verdict, reason), in the spec's order. None means: check output.md."""
    # The spec's order: time, server, path outside the folder, name, no tool call, loop.
    if state.timed_out:
        return "fail", f"timed out after {timeout} s"
    if state.errored_reason:
        return "fail", state.errored_reason
    if state.errored:
        return "fail", f"the server did not answer properly ({state.errored})"
    if state.outside:
        return "fail", "a tool call asked for a path outside the working folder"
    if state.malformed:
        return "fail", "a tool call had no usable function name"
    if not state.tool_seen:
        return "fail", "no structured tool call" + (" (it wrote the call out as plain text)"
                                                    if state.wrote_as_text else "")
    if state.looped:
        return "fail", f"tool-call loop: more than {max_calls} tool calls"
    return None


def make_result(verdict, reason, marker, tokens, started, clock, calls):
    """The dict the probe returns. The marker is scrubbed from the reason and the reason is capped."""
    reason = str(reason).replace(marker, "<marker>")[:REASON_CAP]
    elapsed = clock() - started
    tok_s = round(tokens / elapsed, 1) if tokens > 0 and elapsed > 0 else None
    return {"verdict": verdict, "reason": reason, "tok_s": tok_s, "calls": calls}
