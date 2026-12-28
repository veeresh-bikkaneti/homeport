import argparse
import asyncio
import os
import sys

try:
    from agl.ui import crash
except ImportError:  # a bare copy of this script, with no agl/ beside it
    crash = None

# Ensure UTF-8 console output on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Load environment variables from .env file if available
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))  # next to this script, not the cwd
except ImportError:
    pass

try:
    from agl.app.agent_session import resolve_model  # Phase 6c: the one model/base-url path for the side scripts
    from agl.platform import task_report
except ImportError:  # a bare copy of this script (no agl/ next to it, as tests copy it) must still answer
    task_report = None
    def resolve_model(cli_model, *, environ, default_base_url):
        return (cli_model or environ.get("LOCAL_LLM_MODEL") or None,
                environ.get("LOCAL_LLM_BASE_URL", default_base_url))

_parser = argparse.ArgumentParser(description="Local agent demo: creates index.html in the workspace.")
_parser.add_argument("model", nargs="?", default=None, help="Model name (default: $LOCAL_LLM_MODEL, saved by run.py).")
_parser.add_argument("--autonomous", action="store_true",
                     help="Run shell commands without asking. Same as AGL_AUTONOMOUS=1.")
ARGS = _parser.parse_args()  # before the SDK import so --help works without it
model, _ = resolve_model(ARGS.model, environ=os.environ, default_base_url=None)
if not model:
    print("No model chosen yet. Run python run.py first, or pass --model.")
    sys.exit(2)

# Verify dependencies
try:
    from google.antigravity import Agent, LocalOpenAIAgentConfig
    from google.antigravity.hooks import policy
except ImportError:
    print("\n❌ [ERROR] Missing dependency: 'google-antigravity' is not installed.")
    print("👉 Run: pip install -r requirements.txt\n")
    sys.exit(1)

async def main():
    from agl.app import agent_policy, agent_state, step_shell
    from agl.platform import config, http, userdata  # the one default lives in agl.platform.config
    os.environ.update(http.loopback_no_proxy(os.environ))
    model, base_url = resolve_model(ARGS.model, environ=os.environ, default_base_url=config.LLM_BASE_URL)
    workspace_dir = os.environ.get(
        "WORKSPACE_DIR",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "workspace"),
    )
    os.makedirs(workspace_dir, exist_ok=True)

    autonomous = agent_policy.is_autonomous(os.environ, flag=ARGS.autonomous)
    config = agent_state.with_state(LocalOpenAIAgentConfig, userdata.data_dir)(
        model=model,
        base_url=base_url,
        workspaces=[workspace_dir],
        policies=agent_policy.policies_for(policy, os.environ, flag=ARGS.autonomous, warn=print),
    )

    print("==================================================")
    print(" Homeport - Local Autonomous Agent")
    print("==================================================")
    print(f"Server Endpoint : {base_url}")
    print(f"Inference Model : {model}")
    print(f"Agent Workspace : {workspace_dir}")
    if autonomous:
        print("Security Policy : autonomous (shell commands run without asking)")
    else:
        print("Security Policy : asks [y/N] before each shell command")
    print("Task            : Create index.html with a modern dark-mode toggle.\n")
    
    target_file = os.path.join(workspace_dir, "index.html")
    prompt = (
        f"Create an index.html file with a modern dark-mode toggle at path {target_file}. "
        "Call the write_to_file tool with TargetFile, CodeContent, and Overwrite=true."
    )
    
    task_report.set_aside(target_file)
    before = task_report.snapshot(workspace_dir)
    try:
        async with Agent(config) as agent:
            response = await agent.chat(prompt)
            async for chunk in response:
                print(step_shell.plain_text(str(chunk), keep_newlines=True), end="", flush=True)
            created, changed = task_report.summarize(before, task_report.snapshot(workspace_dir))
            if "index.html" in created + changed and task_report.demo_page_ok(target_file):
                task_report.ensure_demo_csp(target_file)
                print("\n\n✅ Agent task completed successfully.")
                print(f"📁 Output file generated: {target_file}")
            else:
                print("\n\n⚠️ The agent finished, but it did not write a dark-mode page to index.html.")
                print("Small local models sometimes answer without writing anything. Run the same command again.")
    except Exception as exc:
        print(f"\n❌ [ERROR] Agent execution failure: {exc}")
        print("\n💡 Troubleshooting Tips:")
        print(f"   - Tool calling models supported: nanbeige (4.1/2-16B), qwen2.5 (14b/32b), llama3.1:8b (not gemma2)")
        print(f"   - Is Ollama active? Run: ollama serve")
        print(f"   - Pull the model: Run: ollama pull {model}\n")
        sys.exit(1)

if __name__ == "__main__":
    crash.guard(asyncio.run, main()) if crash else asyncio.run(main())
