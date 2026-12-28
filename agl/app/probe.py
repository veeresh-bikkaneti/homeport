"""Probe and memory use cases (Phase 5b): live tool-call probe and memory indexing.

Nothing here writes directly to stdout: output goes through `out`.
Collaborators are injected through `ports`. The probe's HTTP call, its files and its clock come in as arguments
(the shell wires agl/platform), so this module imports only the stdlib and agl/core.
"""
import os
import secrets

from agl.core import flags, ranking
from agl.core import ledger as core_ledger
from agl.core.probe_rules import (PROMPT, ProbeState, error_reason, make_result, parse_reply, request_body,
                                   run_calls, verdict_of)


def _read_error_body(exc):
    """Read a short UTF-8 body from an HTTP error object without importing urllib."""
    read = getattr(exc, "read", None)
    if not callable(read):
        return ""
    try:
        raw = read(2048)
    except Exception:
        return ""
    return raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")


class _Run:
    """One probe run: the URL, the marker, the folder, the clock and everything the loop learns."""

    def __init__(self, base_url, model, *, chat, files, clock, timeout, max_calls):
        self.url = _chat_url(base_url)
        self.model, self.chat, self.files, self.clock = model, chat, files, clock
        self.timeout, self.max_calls = timeout, max_calls
        self.marker = secrets.token_hex(16)  # only the model sees it, through read_file
        self.folder = files.make_folder()
        self.started = clock()
        self.state = ProbeState()
        self.messages = [{"role": "user", "content": PROMPT}]

    def done(self, verdict, reason):
        return make_result(verdict, reason, self.marker, self.state.tokens, self.started, self.clock,
                           self.state.calls)

    def ask(self):
        """One chat round trip: (message, tool calls), or None when time is up or the server failed."""
        left = self.timeout - (self.clock() - self.started)
        if left <= 0:
            self.state.timed_out = True
            return None
        try:  # transport, HTTP status, bad JSON, missing fields: all "the server did not work"
            message, raw_calls, used = parse_reply(
                self.chat(self.url, request_body(self.model, self.messages), left))
        except Exception as exc:
            self.state.errored = type(exc).__name__
            self.state.errored_reason = error_reason(self.state.errored, _read_error_body(exc), self.model)
            return None
        self.state.tokens += used
        return message, [c for c in raw_calls if isinstance(c, dict)]

    def step(self):
        """One turn: ask, then run its tool calls. True when the loop should go on."""
        asked = self.ask()
        if asked is None:
            return False
        message, tool_calls = asked
        if not tool_calls:
            text = message.get("content") if isinstance(message.get("content"), str) else ""
            self.state.wrote_as_text = "read_file" in text or "write_file" in text
            return False
        self.state.tool_seen = True
        self.messages.append({"role": "assistant", "content": message.get("content") or "", "tool_calls": tool_calls})
        run_calls(self.messages, self.folder, tool_calls, self.state, self.max_calls, self.files.run_tool)
        return not (self.state.outside or self.state.looped or self.state.malformed)

    def judge_output(self):
        """The verdict after the loop: the tool checks first, then what output.md holds."""
        verdict = verdict_of(self.state, self.max_calls, self.timeout)
        if verdict is not None:
            return self.done(*verdict)
        written = self.files.read_output(self.folder)
        if written is None:
            return self.done("fail", "output.md was not written")
        if not written:
            return self.done("fail", "output.md is empty")
        if written != self.marker and written != self.marker + "\n":  # one trailing newline is tolerated (a DEFAULT)
            return self.done("fail", "output.md does not hold the marker")
        return self.done("pass", "read the marker and wrote it back through tools")

    def run(self):
        try:
            self.files.write_seed(self.folder, self.marker)
            while self.step():
                pass
            return self.judge_output()
        finally:
            self.files.remove_folder(self.folder)


def _chat_url(base_url):
    base = base_url.rstrip("/")
    return (base if base.endswith("/v1") else base + "/v1") + "/chat/completions"


def run_probe(base_url, model, *, chat, files, clock, timeout=120, max_calls=8):
    """Run the probe. Returns {"verdict": "pass"|"fail", "reason", "tok_s" (float or None), "calls"}. Never raises
    for a server or tool problem. `chat(url, body, seconds)` returns the parsed reply; `files` is the file adapter
    (make_folder, remove_folder, write_seed, read_output, run_tool)."""
    return _Run(base_url, model, chat=chat, files=files, clock=clock, timeout=timeout, max_calls=max_calls).run()


INDEX_NEXT = "Check that you can write to that folder, then run again."


def _skipped(exc, ports):
    """The skipped line, always naming the index file and what to do next."""
    line = f"Memory index skipped: {exc}"
    root = getattr(ports, "PROJECT_DIR", None)
    if not root:
        return line
    path = os.path.join(root, ".memory", "index.sqlite")
    return line if path in line else f"{line} (index: {path}). {INDEX_NEXT}"


def check_or_update_memory(*, ports, out):
    """Ensure the 3-Tier Memory Fabric (.memory/index.sqlite) is indexed and up to date."""
    try:
        stats = ports.index_memory()
        if stats and stats.get("indexed", 0) > 0:
            out(f"[*] Memory Fabric auto-indexed {stats['indexed']} updated files ({stats['chunks']} chunks).")
    except Exception as exc:
        out(_skipped(exc, ports))  # the run goes on without the index


def run_probe_command(args, *, ports, out):
    """`python run.py --probe [model]`: one live tool call, recorded in the local ledger. Returns the exit code.
    It runs before the venv step and never starts or pulls anything: it only talks to a server that is already up."""
    ports._load_env()
    base_api = ports.config.llm_base_url()
    backend = ports.detect_backend(base_api)
    if backend is None:
        out(f"❌ Nothing answered at {base_api}. Start your model server, then run --probe again.")
        return 1
    host = base_api.replace("/v1", "").rstrip("/")
    entries = ports.get_ledger_entries()
    model = args.model or ports.environ_get("LOCAL_LLM_MODEL")
    if not model and backend == "ollama":
        names = sorted(n for n in ports.get_installed_ollama_models(host) if ":" in n or "/" in n)
        best = ports.ranking.best_for_agent(
            ports._installed_candidates(names, ports.get_installed_details(host), ports.get_hardware_profile(), entries)
        )
        model = best["tag"] if best else None
    if not model:
        out("❌ No model to probe. Name one: python run.py --probe <model>")
        return 1
    out(f"🔬 Probing {ports._printable_tag(model)}: one live tool call (read a file, write a file)...")
    if ports.ledger.fresh_pass(model, entries):
        out("       It passed a few minutes ago, so we are not repeating it (a pass is trusted for 5 minutes).")
        return 0
    result = ports.probe.run_probe(base_api, model)
    ok, warning = ports.ledger.append(model, result["verdict"], result["reason"], runtime=backend, harness="probe")
    if result["verdict"] == "pass":
        out(f"       ✅ Passed: {result['reason']}.")
    else:
        out(f"       ❌ Failed: {result['reason']}.")
        out("          Models that fail are ranked below ones we have not tried, but you can still pick them.")
    if result["tok_s"] is not None:
        out(f"       slow on this PC ({result['tok_s']} tok/s)" if result["tok_s"] < 5 else f"       Speed: {result['tok_s']} tok/s")
    if not ok:
        out(f"       Warning: {warning}")
    return 0 if result["verdict"] == "pass" else 1


def pick_check(backend, ports):
    """The first-pick check a pick will run, or None: none wired, not Ollama, or AGL_CHECK_ON_PICK=0."""
    env = getattr(ports, "environ_get", None)
    if backend != "ollama" or (env and env("AGL_CHECK_ON_PICK") == "0"):
        return None
    return getattr(ports, "check_on_pick", None)


def check_on_pick(model, base_api, backend, *, ports, out):
    """Run the probe on a picked model this PC has never checked. It only informs: the pick stands whatever happens."""
    try:
        entries = ports.get_ledger_entries()
        if core_ledger.status(model, entries) != "unproven":
            return
        if ports.ollama.show(model, base_api.rstrip("/").removesuffix("/v1")) is None:
            return  # Ollama cannot be asked: a fail recorded now would stick to a model never tried
        out(f"🔬 Checking {ports._printable_tag(model)} on this PC (first time only). This takes up to 2 minutes...")
        try:
            result = ports.probe.run_probe(base_api, model)
        except Exception as exc:
            result = {"verdict": "fail", "reason": f"the check could not run ({type(exc).__name__}: {exc})"[:200]}
        ok, warning = ports.ledger.append(model, result["verdict"], result["reason"], runtime=backend, harness="probe")
        if result["verdict"] == "pass":
            out("       ✅ Works with Homeport (checked on this PC).")
        else:
            out(f"       ❌ This model failed Homeport's quick check on this PC: {result['reason']}. Edits may not work.")
            _suggest(model, entries, ports=ports, out=out)
        if not ok:
            out(f"       Warning: {warning}")
    except Exception as exc:
        out(f"       Quick check skipped: {type(exc).__name__}: {exc}")


def _suggest(model, entries, *, ports, out):
    """Name the recommended model, only when it fits this PC and is not the one that just failed."""
    best = ranking.MEASURED_PICK
    vram = 0.0 if flags.cpu_only(os.environ) else ports.get_hardware_profile().get("vram_gb") or 0.0
    if model != best and ranking.is_measured_pick(best, vram, core_ledger.status(best, entries)):
        out(f"          Try the recommended model: {best}")
