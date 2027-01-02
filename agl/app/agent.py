"""Agent session use case (Phase 5b): demo and interactive shell.

Nothing here writes directly to stdout: output goes through `out`.
Input is read via `input_fn` (defaults to builtin `input`).
Collaborators are injected through `ports`.
"""
import asyncio
import contextlib
import functools
import json
import logging
import os
import re

from agl.app import agent_code, agent_policy, agent_state, app_choice, big_prompt, homeport_life, recover, step_shell, turn_gate
from agl.app.verifier import bind_verify_claims
from agl.core import capabilities as core_capabilities
from agl.core import checkpoint, flags, paths, prompt_fit, shell_detect, tool_prompts
from agl.core.agent_config import receives_window
from agl.core.verification_prompts import MAIN_SYSTEM_PROMPT

MAX_SHELL_FAILURES = 3  # consecutive per-turn shell errors before the session stops; ports read this knob

# Tool names the shell offers. A reply that is only a JSON object naming one of these is the model
# writing a tool call out as plain text: the call never ran, so saying so beats a silent no-op.
# SHELL_TOOLS are the names we ask the SDK for; the model sees the SDK's own names, listed after the older ones.
_KNOWN_TOOLS = frozenset(core_capabilities.SHELL_TOOLS) | frozenset({
    "write_to_file", "edit_file", "read_file", "list_dir", "send_message", "verify_claims",
    "grep_search", "manage_task", "replace_file_content"})

# Small models also write only a call's arguments, with no name (#407). The SDK adds these two to every tool's
# arguments, so an object holding both is a call. The first argument found names the tool.
_CALL_MARKS = frozenset({"toolAction", "toolSummary"})
_NAMED_BY = (("CommandLine", "run_command"), ("TargetFile", "write_to_file"), ("AbsolutePath", "view_file"))
MAX_REASKS = 2
_REASK = ("Your last reply was a tool call written out as text, so nothing ran. "
          "Make that call with the tool itself, then finish the task.")

_HOME_CHAT_WORDS = frozenset({"home chat", "home", "tool home"})


# A ``` or ```json fence, or a <tool_call> tag, around the whole reply. fullmatch() anchors both ends,
# so prose outside the wrapper, or a second wrapper, makes the match fail.
_FENCED_CALL = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)
_TAGGED_CALL = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)


def _tool_name(body):
    """The tool name when `body` is one JSON object naming a known tool, else None."""
    try:
        parsed = json.loads(body)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    if _CALL_MARKS <= parsed.keys():
        return next((tool for argument, tool in _NAMED_BY if argument in parsed), "tool")
    name = parsed.get("name")
    return name if isinstance(name, str) and name in _KNOWN_TOOLS else None


def raw_tool_call_name(text):
    """The tool name when a whole reply is exactly one raw tool call, else None. The call may be bare JSON,
    a ``` or ```json fenced block, or JSON inside <tool_call> tags; nothing else may sit outside it."""
    stripped = (text or "").strip()
    if stripped.startswith("{"):
        return _tool_name(stripped)
    match = _FENCED_CALL.fullmatch(stripped) or _TAGGED_CALL.fullmatch(stripped)
    return _tool_name(match.group(1)) if match else None


def tool_call_hint(name, model):
    """One actionable line for a raw-JSON tool call: check the model, or switch to its base tag."""
    base = (model or "").split("-ctx")[0]
    hint = (f"That reply was a plain-text {name} call, so nothing ran. "
            f"Check this model with: python run.py --probe {model}")
    if base and base != model:
        hint += f" Or switch back to the base model {base}, which keeps its tool-calling template."
    return hint


def is_home_chat_request(text):
    """True for the exact Home Chat words typed at the You > prompt (not for sentences about homes)."""
    return " ".join((text or "").strip().lower().split()) in _HOME_CHAT_WORDS


def print_home_chat_hint(*, out):
    """Where Home Chat actually lives, and the exact restart that turns it on."""
    out("Home Chat lives on the Homeport page, not in this terminal chat.")
    out("  Open the Homeport page printed at startup (http://127.0.0.1:11436 is the usual address).")
    out("  Home Chat is on by default. If the page says it is off, restart Homeport:")
    out("    python homeport.py stop")
    out("    python homeport.py --home-chat")
    out("  Or set AGL_HOME_CHAT=1 in .env. Nothing was sent to the model.")


def _is_harness_error(exc):
    """True for the SDK's execution error. Matched by class name, so an SDK module move cannot break the CLI."""
    return any(cls.__name__ == "AntigravityExecutionError" for cls in type(exc).__mro__)


def _set_sdk_error(ports, detail):
    try:
        ports._last_sdk_error = detail
    except AttributeError:
        pass


def _get_sdk(ports):
    """Access the agent SDK through ports, falling back to sys.modules for tests."""
    import sys

    _set_sdk_error(ports, None)
    sdk_key = "google." + "antigravity"
    sys_mod = getattr(ports, "sys", None)
    sys_modules = getattr(sys_mod, "modules", None)
    if not isinstance(sys_modules, dict):
        sys_modules = sys.modules
    if sdk_key in sys_modules:
        return sys_modules[sdk_key]
    if hasattr(ports, "agent_sdk"):
        try:
            sdk = ports.agent_sdk()
            if hasattr(sdk, "_mock_return_value") and "Agent" not in getattr(sdk, "__dict__", {}):
                return sys_modules.get(sdk_key, sdk)
            return sdk
        except Exception as exc:
            _set_sdk_error(ports, str(exc))
    return sys_modules.get(sdk_key)


def _setup_only_path(model, base_url, *, ports, out):
    """Context check and stage reporting when terminal interaction is disabled."""
    ports.stage(4, 5, "CONTEXT", "check the context window the coding agent needs")
    checked = ports.context_check(interactive=False, model=model, base_url=base_url)
    ports.stage(5, 5, "LAUNCH", "skipped: no terminal, so the chat does not start. Run python run.py in a terminal to chat")
    ports.level_clear(model, "built-in shell", ready=f"Ready: {model} at {base_url}. Run python run.py in a terminal to chat.", window=checked)


def _open_demo_page(path, *, ports, out):
    """Open the demo page in the default browser. If that fails, give the full path so the user can open it by hand."""
    try:
        ports.open_page(path)
    except Exception:
        out(f"Could not open it for you. Path: {path}")
        out("Double-click it in File Explorer.\n")
        return
    out(f"Opened workspace/{os.path.basename(path)} in your browser. Path: {path}\n")


async def _run_demo(agent, workspace_dir, *, ports, out, model):
    """Autonomous Demonstration creating workspace/index.html, in the session that just opened. A workspace that
    already has the user's own index.html gets the demo under a new name."""
    name = paths.demo_page_name(workspace_dir)
    mine = paths.page_bytes(workspace_dir) if name != paths.DEMO_PAGE else None
    target_demo = ports.path_join(workspace_dir, name)
    if mine is not None:
        out(f"Your workspace/index.html stays as it is. The demo writes workspace/{name} instead.")
    out(f"▶ Running quick autonomous demonstration (Agent creating 'workspace/{name}')...")
    demo_prompt = tool_prompts.demo_instructions(target_demo)

    ports.task_report.set_aside(target_demo)
    before = ports.task_report.snapshot(workspace_dir)
    response = await agent.chat(demo_prompt)
    chunks = []
    async for chunk in response:
        chunks.append(chunk)
        out(step_shell.plain_text(str(chunk), keep_newlines=True), end="", flush=True)
    created, changed = ports.task_report.summarize(before, ports.task_report.snapshot(workspace_dir))
    if paths.put_page_back(workspace_dir, mine):
        out("\n\nThe demo touched your workspace/index.html, so it was put back as it was.")
    if name in created + changed and ports.task_report.demo_page_ok(target_demo):
        if hasattr(ports.task_report, "ensure_demo_csp"):
            ports.task_report.ensure_demo_csp(target_demo)
        paths.mark_demo_page(workspace_dir, name)  # uninstall removes this page while it stays unchanged
        out(f"\n\n✅ Demonstration complete! File generated at: workspace/{name}\n")
        _open_demo_page(target_demo, ports=ports, out=out)
    else:
        out(f"\n\n⚠️ The agent finished, but it did not write a dark-mode page to workspace/{name}.")
        out("Small local models sometimes answer without writing anything. Try the same prompt below.\n")
        raw_name = raw_tool_call_name("".join(str(c) for c in chunks))
        if raw_name:
            out(f"  {tool_call_hint(raw_name, model)}\n")


async def _run_shell(model, agent_config, leave, *, ports, out, input_fn=None, workspace=None, window=None,
                     fixed=None, lost=str):
    """Interactive Agent Shell. `/steps <task>` runs step mode (agl/app/step_shell.py)."""
    sdk = _get_sdk(ports)
    Agent = getattr(sdk, "Agent")

    _input = input_fn or input
    out("=============================================================================")
    out(" 💬 Interactive Local Agent Shell (Type 'exit' or 'quit' to leave)")
    out(f"    Active Model: {model} (Prompt your agent to write code or inspect files)")
    out("=============================================================================")
    out("💡 Example prompts to try:")
    out("   - 'What files are in this repository?'")
    out("   - 'Create a python script called calculator.py with basic math functions.'")
    out("   - 'Create about.html, a small page with a heading and one paragraph.'")
    out("   - '/steps <task>' walks a long task one step at a time, each in a fresh chat.\n")
    steps_kw = {"new_agent": lambda: Agent(agent_config), "workspace": workspace,
                "window": step_shell.window_from(window), "ports": ports, "out": out, "input_fn": _input}
    await _resume(steps_kw, out)

    failures, history, chat = 0, 0, turn_gate.Session()  # errors in a row (a dead backend must stop); chat's tokens
    stack = contextlib.AsyncExitStack()
    agent = await _open_shell_session(stack, Agent, agent_config, ports=ports, out=out)
    if agent is None:
        return
    async with stack:
        while True:
            try:
                user_input = _input("You > ").strip()
                if not user_input:
                    continue
                if user_input.lower() in ["exit", "quit", "q"]:
                    out("\n👋 Goodbye! Happy agent coding.\n")
                    leave["left"] = True
                    break

                if _local_command(user_input, workspace, out):
                    continue
                if step_shell.is_steps(user_input):
                    await step_shell.handle(user_input, **steps_kw)
                    continue
                held = await _send_turn(agent, paths.relative_file_urls(user_input, workspace), model, steps_kw, window=window, fixed=fixed, history=history, chat=chat)
                if held is None:
                    continue
                history, failures = held, 0
            except (KeyboardInterrupt, EOFError):
                out("\n\n👋 Goodbye!\n")
                leave["left"] = True
                break
            except Exception as exc:
                out(f"\n❌ Error during response: {exc}\n{lost()}")
                failures += 1
                getattr(_input, "failed", lambda: None)()  # --script counts failed turns for its exit code
                if failures >= ports.MAX_SHELL_FAILURES:
                    out(f"Stopping after {failures} errors in a row. Check that Ollama is running.\n")
                    break


def _local_command(user_input, workspace, out):
    """Answer the shell's own words without the model: the Home Chat hint and /files. True when answered."""
    if is_home_chat_request(user_input):
        print_home_chat_hint(out=out)
        return True
    if user_input.lower() == "/files" and workspace:
        _print_files(workspace, out)
        return True
    return False


def _print_files(workspace, out):
    """The /files list, the same lines code_agent.py's shell prints (agl/ui/agent_print.py files)."""
    names = []
    for root, _, filenames in os.walk(workspace):
        names.extend(os.path.relpath(os.path.join(root, f), workspace) for f in filenames)
    out(f"\n📂 Files currently in {workspace} ({len(names)} total):")
    if not names:
        out("   (Workspace is currently empty)")
    for name in sorted(names):
        out(f"   - {name}")
    out("")


async def _stream_reply(agent, user_input, model, *, out):
    """Stream one reply and return it.
    Thinking is shown as a dim short block when enabled (AGL_SHOW_THINKING!=0) and never returned in history."""
    show_think = step_shell.show_thinking_enabled()
    splitter = step_shell.ThinkStreamSplitter()
    think_parts, ans_parts = [], []
    response = await agent.chat(user_input)
    printed_prompt = False
    async for chunk in response:
        th, tx = step_shell.extract_chunk_thinking(chunk)
        if th:
            think_parts.append(th)
        th2, tx2 = splitter.feed(tx)
        if th2:
            think_parts.append(th2)
        if tx2:
            if not printed_prompt:
                if show_think and think_parts:
                    out(step_shell.format_thinking_block("".join(think_parts)))
                    think_parts.clear()
                out("\nAgent > ", end="", flush=True)
                printed_prompt = True
            ans_parts.append(tx2)
            out(step_shell.plain_text(tx2, keep_newlines=True), end="", flush=True)
    th_end, tx_end = splitter.flush()
    if th_end:
        think_parts.append(th_end)
    if show_think and think_parts:
        out(step_shell.format_thinking_block("".join(think_parts)))
    if not printed_prompt:
        out("\nAgent > ", end="", flush=True)
    if tx_end:
        ans_parts.append(tx_end)
        out(step_shell.plain_text(tx_end, keep_newlines=True), end="", flush=True)
    out("\n")
    return "".join(ans_parts)


async def _open_shell_session(stack, Agent, agent_config, *, ports, out):
    """Open the shell's own session on `stack`. Its config already survived the first open (or
    had its tools stripped by that open's fallback), so there is no second retry: a failure here
    is explained in plain words, the trace goes to logs/, and None ends the run quietly."""
    try:
        return await stack.enter_async_context(recover.LiveAgent(lambda: Agent(agent_config)))
    except Exception as exc:
        if _is_harness_error(exc):
            raise  # run_agent explains backend errors
        logging.getLogger("agl.session").exception("Shell session did not open")
        _explain_open_failure(exc, ports=ports, out=out)
        return None


async def _send_once(agent, task, message, model, *, workspace, out):
    """Send `message` and return the reply, keeping the work done if a bad tool call forces a fresh agent."""
    async def ask(text):
        return await recover.send(agent, task, lambda live, t: _stream_reply(live, t, model, out=out),
                                  environ=os.environ, default_on=True, first=text, tell=lambda line: out(f"\n  {line}"),
                                  progress=(lambda: recover.snapshot(workspace)) if workspace else None,
                                  say=lambda n, limit: out(f"\n  {recover.notice(n, limit)}"))

    return await ask(message)


async def _send_turn(agent, user_input, model, steps_kw, *, window, fixed, history, chat=None):
    """Send one typed prompt to the chat. Over the window the shell asks first (big_prompt.ask).
    Returns the tokens the chat holds afterwards, or None when nothing was sent."""
    choice = big_prompt.ask(user_input, big_prompt.known_window(window), fixed=fixed, history=history,
                            input_fn=steps_kw["input_fn"], out=steps_kw["out"])
    if choice == big_prompt.STEPS:
        await step_shell.handle(f"{step_shell.COMMAND} {user_input}", **steps_kw)
    if choice != big_prompt.SEND:
        return None
    out = steps_kw["out"]
    message = user_input
    with turn_gate.turn(user_input, chat):  # once for the turn: a re-ask stays in it
        for asked in range(MAX_REASKS + 1):
            reply = await _send_once(agent, user_input, message, model, workspace=steps_kw.get("workspace"), out=out)
            history += checkpoint.tokens(message) + checkpoint.tokens(reply)
            raw_name = raw_tool_call_name(reply)
            if not raw_name:
                if chat:
                    chat.reply = reply  # a tool call written as text is never kept: it would unlock "yes"
                break
            if asked < MAX_REASKS:  # asked again, not run here: the real call still goes through approvals
                out(f"  That was a tool call written as text, so nothing ran. Asking again ({asked + 1} of {MAX_REASKS}).")
                message = _REASK
            else:
                out(f"  {tool_call_hint(raw_name, model)}\n")
                getattr(steps_kw["input_fn"], "failed", lambda: None)()  # --script counts it for its exit code
    return history


async def _resume(steps_kw, out):
    """Offer to finish open checkpoint steps before the first prompt. Ctrl+C here just skips the offer."""
    try:
        await step_shell.offer_resume(**steps_kw)
    except (KeyboardInterrupt, EOFError):
        out("")


def _shell_config(model, base_url, workspace_dir, policy, capabilities, ports, custom_tools=True):
    """Config kwargs. system_instructions always. tools= only when capabilities is None and custom_tools is on."""
    kwargs = {
        "model": model,
        "base_url": base_url,
        "workspaces": [workspace_dir],
        "policies": agent_policy.policies_for(policy, os.environ, warn=agent_policy.announce),
        "capabilities": capabilities,
        "system_instructions": MAIN_SYSTEM_PROMPT,
    }
    if custom_tools:
        tools = _custom_tools(capabilities, ports)
        if tools:
            kwargs["tools"] = tools
    return kwargs


def _offered(capabilities, CapabilitiesConfig):
    """What the SDK may offer the model: `capabilities` when tools are held back, else our named tools."""
    if capabilities is not None or CapabilitiesConfig is None:
        return capabilities
    return CapabilitiesConfig(enabled_tools=list(core_capabilities.SHELL_TOOLS))


def _custom_tools(capabilities, ports):
    """The tools we hand the SDK: none when capabilities are held back (Gemma under Ollama)."""
    return [bind_verify_claims(ports)] if capabilities is None else []


def _log_dir(ports):
    return ports.path_join(ports.PROJECT_DIR, "logs")


def _short_cause(exc):
    """One line of what went wrong: the exception type and the first line of its message."""
    first = (str(exc).strip().splitlines() or [""])[0][:200]
    return f"{type(exc).__name__}: {first}" if first else type(exc).__name__


def _next_step(exc):
    """The next-step line for a start failure, picked from what the exception looks like (R23)."""
    text = f"{type(exc).__name__} {exc}".lower()
    if any(word in text for word in ("connect", "connection", "refused", "unreachable", "timed out", "timeout")):
        return ("start the model server (for example: ollama serve), then start again. "
                "If it stops again, send the log file when you ask for help:")
    if any(word in text for word in ("tool", "claims", "schema", "function parsing")):
        return ("this model could not load the agent's tools, so pick a tool-capable model, then start again. "
                "If it stops again, send the log file when you ask for help:")
    return ("run git pull, then start again. If it stops again, "
            "send the log file when you ask for help:")


def _explain_open_failure(exc, *, ports, out):
    log = ports.runlog.log_path(_log_dir(ports))
    out(f"\n⚠️ The agent could not start. Cause: {_short_cause(exc)}")
    out(f"   Next step: {_next_step(exc)}")
    out(f"   {log}")
    for name, launch, activate in _shell_hint(ports) or ():
        out(f"   In {name}: start again with {launch} (activate: {activate}).")
    out("")


def _shell_hint(ports):
    """Both Windows shells with their commands, from ports.sys, or None off Windows or without it."""
    sys_mod = getattr(ports, "sys", None)
    if sys_mod is None:
        return None
    return shell_detect.windows_shells(getattr(sys_mod, "platform", ""))


async def _open_first_session(stack, Agent, make_config, *, tools, ports, out):
    """Open the first agent session on `stack`. If it fails while custom tools are attached, say so in one
    line and retry once without them. Returns (agent, config), or None after explaining why it could not open.
    The SDK's own trace goes to logs/ (see runlog.file_logging); the screen gets plain lines."""
    attempts = (True, False) if tools else (False,)
    for position, with_tools in enumerate(attempts):
        config = make_config(with_tools)
        try:
            return await stack.enter_async_context(Agent(config)), config
        except Exception as exc:
            if _is_harness_error(exc):
                raise  # run_agent explains backend errors
            logging.getLogger("agl.session").exception("Agent session did not open (custom tools: %s)", with_tools)
            if position == len(attempts) - 1:
                _explain_open_failure(exc, ports=ports, out=out)
                return None
            out(f"\nThe session did not start with the extra fact-check tool ({_short_cause(exc)}), "
                "so this one runs without it. Chat and file edits still work.")
    return None


def _known_window(checked):
    """The window stage 4 read, or None when it read nothing."""
    if isinstance(checked, tuple) and checked and isinstance(checked[0], int) and checked[0] > 0:
        return checked[0]
    return None


def _sdk_parts(ports):
    """(sdk, LocalOpenAIAgentConfig, CapabilitiesConfig, policy) as the SDK offers them; a missing piece is None."""
    import importlib

    sdk = _get_sdk(ports)
    sys_mod = getattr(ports, "sys", None)
    sys_modules = getattr(sys_mod, "modules", {}) if sys_mod else {}

    def submodule(name):
        found = getattr(sdk, name, None) or sys_modules.get("google." + "antigravity." + name)
        if found is None:
            try:
                found = importlib.import_module("google." + "antigravity." + name)
            except ImportError:
                pass
        return found

    types_mod, hooks_mod = submodule("types"), submodule("hooks")
    userdata = getattr(ports, "userdata", None)
    config_cls = getattr(sdk, "LocalOpenAIAgentConfig", None)
    if userdata is not None:
        config_cls = agent_state.with_state(config_cls, userdata.data_dir)
    return (sdk, config_cls,
            getattr(types_mod, "CapabilitiesConfig", None) if types_mod else None,
            getattr(hooks_mod, "policy", None) if hooks_mod else None)


def _print_ready(model, base_url, workspace_dir, *, out):
    out("=============================================================================")
    ready = ("Autonomous Agent Ready!" if agent_policy.is_autonomous(os.environ)
             else "Agent ready, it asks before running commands.")
    out(f" ✨ System Online: {ready}")
    out(f"    - Endpoint  : {base_url.replace('//localhost:', '//127.0.0.1:')}")
    out(f"    - Model     : {model}")
    out(f"    - Workspace : {workspace_dir}")
    out("=============================================================================\n")


async def _run_agent_session(model, base_url, leave, *, ports, out, input_fn=None):
    """Run autonomous demonstration and interactive shell."""
    if ports._SETUP_ONLY:
        _setup_only_path(model, base_url, ports=ports, out=out)
        return
    ports.stage(4, 5, "CONTEXT", "check the context window the coding agent needs")
    checked = ports.context_check(interactive=True, model=model, base_url=base_url)
    model = _switch_to_copy(checked, model, ports=ports)
    ports.stage(5, 5, "LAUNCH", "start the agent")
    if agent_policy.is_autonomous(os.environ):
        agent_policy.announce(agent_policy.WARNING, out)

    sdk, LocalOpenAIAgentConfig, CapabilitiesConfig, policy = _sdk_parts(ports)
    if sdk is None or getattr(sdk, "Agent", None) is None:
        detail = getattr(ports, "_last_sdk_error", None)
        ports.missing_sdk(detail=detail, out=out)
        sys_mod = getattr(ports, "sys", None)
        if sys_mod is not None and hasattr(sys_mod, "exit"):
            sys_mod.exit(1)
        raise SystemExit(1)

    workspace_dir = ports.path_join(ports.PROJECT_DIR, "workspace")
    ports.makedirs(workspace_dir, exist_ok=True)

    # No tools for a model that cannot call them (the rule is core capabilities.tools_off)
    held = core_capabilities.tools_off(model, _capabilities_of(model, base_url, ports))
    capabilities = CapabilitiesConfig(enabled_tools=[]) if held else None

    endpoint = homeport_life.chat_endpoint(base_url, ports=ports)

    def make_config(with_tools):
        kwargs = _shell_config(
            model, endpoint, workspace_dir, policy, capabilities, ports, custom_tools=with_tools)
        return LocalOpenAIAgentConfig(**{**kwargs, "capabilities": _offered(capabilities, CapabilitiesConfig)})

    tools = _custom_tools(capabilities, ports)
    fixed = prompt_fit.fixed_tokens(MAIN_SYSTEM_PROMPT, tools)
    warning = prompt_fit.fit_warning(fixed, _known_window(checked))
    if warning:
        out(f"  {warning}")

    Agent = getattr(sdk, "Agent")
    stack = contextlib.AsyncExitStack()
    opened = await _open_first_session(stack, Agent, make_config, tools=bool(tools), ports=ports, out=out)
    if opened is None:
        return
    agent, agent_config = opened
    try:
        async with stack:  # closes the session even if the next print or the demo fails
            ports.level_clear(model, "built-in shell", window=checked)
            _print_ready(model, base_url, workspace_dir, out=out)
            await _run_demo(agent, workspace_dir, ports=ports, out=out, model=model)
    except Exception as exc:
        logging.getLogger("agl.session").exception("Demo did not finish")
        out(f"\n⚠️ Demo notice: {_short_cause(exc)}\n")
    lost = functools.partial(homeport_life.lost_pass_through, base_url, endpoint, ports=ports)
    await _run_shell(model, agent_config, leave, lost=lost, ports=ports, out=out, input_fn=input_fn,
                     workspace=workspace_dir, window=checked, fixed=fixed)


async def run_agent(model, base_url, *, ports, out, input_fn=None):
    """Run the demo and the shell. Leaving (exit word or Ctrl+C) ends quietly; the SDK's close-time error is not shown."""
    leave = {"left": False}  # set once the user chose to leave; Agent.__aexit__ may fail after that
    if flags.cpu_only(os.environ) and getattr(ports, "ollama", None) is not None:
        # The shell talks to Ollama's /v1 endpoint, which ignores per-request GPU options: use a -cpu copy.
        model = agent_code.maybe_cpu_copy(model, base_url, environ=os.environ, ollama_mod=ports.ollama,
                                          input_fn=input_fn or input, out=out)
    try:
        with ports.runlog.file_logging(_log_dir(ports)):  # the SDK's traces go to logs/, not the screen
            await _run_agent_session(model, base_url, leave, ports=ports, out=out, input_fn=input_fn)
    except KeyboardInterrupt:
        out("\n\n👋 Goodbye!\n")
    except Exception as exc:
        if not _is_harness_error(exc):
            raise
        if leave["left"]:
            return  # the goodbye is already printed
        if isinstance(exc.__context__, (KeyboardInterrupt, asyncio.CancelledError)):
            # Ctrl+C during the demo (on Python 3.11+ it can arrive as a task cancel), and the SDK failed while closing
            out("\n\n👋 Goodbye!\n")
            return
        log = ports.runlog.log_path(ports.path_join(ports.PROJECT_DIR, "logs"))
        out(f"\n⚠️ The agent backend stopped unexpectedly. Log: {log}\n")


def _switch_to_copy(checked, model, *, ports):
    """After stage 4 made a copy, run with it and save it the way stage 3 saves a pick."""
    if not (isinstance(checked, tuple) and len(checked) > 2 and checked[2]):
        return model
    if hasattr(ports, "update_env_model"):
        ports.update_env_model(checked[2])
    return checked[2]


def _offer_vscode(agent_setup, result, model, base_url, workspace, *, out):
    offer = getattr(agent_setup, "offer_vscode", None)
    if offer is not None:
        offer(result, model, base_url, workspace, out=out)


def _offer_checkpoint(agent_setup, workspace, app, *, out):
    offer = getattr(agent_setup, "offer_checkpoint", None)
    if offer is not None:
        offer(workspace, app=app, out=out)


def handle_agent(args, model, base_api, interactive, *, ports, out):
    """Configure external coding agent (--agent pi/opencode/codex/claude) and hand over."""
    saved = ports.environ_get(app_choice.CHOICE_KEY) if hasattr(ports, "environ_get") else None
    args.agent = app_choice.chosen_app(getattr(args, "agent", None), saved, interactive, out=out,
                                       save=getattr(ports, "update_env_value", None))
    if args.agent == "shell":
        flag = app_choice.refused_flag(args)
        if flag:  # the app came from .env or the question, so parse_args could not catch it
            print(app_choice.refusal(flag), file=ports.sys.stderr)  # an error, like parse_args' refusal
            ports.sys.exit(2)
        return
    if hasattr(ports, "check_or_update_memory"):
        ports.check_or_update_memory(ports=ports, out=out)
    else:
        from agl.app import probe
        probe.check_or_update_memory(ports=ports, out=out)

    agent_setup = ports.agent_setup

    cwd = ports.os.getcwd() if hasattr(ports, "os") else ""
    project_dir = getattr(ports, "PROJECT_DIR", "")
    try:
        workspace = agent_setup.resolve_workspace(args.workspace, cwd, project_dir)
    except agent_setup.AgentSetupError as e:
        out(f"\n[agent setup] {e}")
        ports.sys.exit(e.code)

    finder = None
    if getattr(args, "resume_from", None):
        handoff = ports.handoff

        def finder(ident):
            try:
                return handoff.find_transcript(ident, handoff.repo_root(workspace))
            except handoff.HandoffError as e:
                raise agent_setup.AgentSetupError(str(e))

    ports.stage(4, 5, "CONTEXT", "check the context window the coding agent needs")
    told = receives_window(args.agent, getattr(args, "agent_config_only", False))
    result = ports.context_check(interactive=interactive, model=model, base_url=base_api, told=told)
    model = _switch_to_copy(result, model, ports=ports)
    if interactive:
        _offer_vscode(agent_setup, result, model, base_api, workspace, out=out)
        _offer_checkpoint(agent_setup, workspace, args.agent, out=out)
    ports.level_clear(model, args.agent, window=result)
    ports.sys.exit(
        agent_setup.run(
            args.agent,
            model,
            base_api,
            workspace,
            config_only=getattr(args, "agent_config_only", False),
            continue_local=getattr(args, "continue_local", False),
            resume_from=getattr(args, "resume_from", None),
            copy_settings=getattr(args, "copy_user_settings", False),
            find_transcript=finder,
            window_of=getattr(agent_setup, "live_window", None),
        )
    )


def run_shell(model, base_api, *, ports, out, input_fn=None):
    """Run the agent. On Python 3.11+ asyncio.run turns the first Ctrl+C into a task cancel and re-raises
    KeyboardInterrupt once the task ends, outside run_agent, so it is caught here: Goodbye and exit 0."""
    try:
        asyncio.run(run_agent(model, base_api, ports=ports, out=out, input_fn=input_fn or input))
    except KeyboardInterrupt:
        out("\n\n👋 Goodbye!\n")
        ports.sys.exit(0)


def _capabilities_of(model, base_url, ports):
    """What Ollama reports the model can do, or None when nobody says (another server, an old Ollama)."""
    return agent_code.reported_capabilities(lambda *a: ports.ollama.show(*a), model, base_url)
