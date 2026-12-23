"""Terminal text for the coding shell (code_agent.py). The ui layer owns every line it shows; the use cases in
agl/app/agent_code.py call these functions through a `view` argument and never print themselves.
"""

_OUT = print  # the terminal writer; the only handle this module needs (ruff's T201 flags the call form)


def session_header(base_url, model, workspace, with_memory, autonomous=False):
    _OUT("\n" + "=" * 76)
    _OUT(" 🚀 Homeport - Local Developer Coding Shell")
    _OUT("=" * 76)
    _OUT(f" • Server Endpoint : {base_url}")
    _OUT(f" • Active Model    : {model}")
    _OUT(f" • Active Workspace: {workspace}")
    _OUT(" • Shell commands  : " + ("run without asking (AGL_AUTONOMOUS=1)" if autonomous else "asks first, Run it? [y/N]"))
    _OUT(f" • Memory Fabric   : {'ACTIVE (Auto-Retrieval Enabled)' if with_memory else 'AVAILABLE (/memory, /wiki)'}")
    _OUT("=" * 76)
    _OUT(" Type your coding request below (e.g., 'Create a calculator CLI in Python').")
    _OUT(" Commands: /memory <query>, /wiki [topic], /files, /clear, /help, exit/quit")
    _OUT("=" * 76 + "\n")


def task_header(base_url, model, workspace, task, with_memory):
    _OUT("\n" + "=" * 76)
    _OUT(" 🎯 Homeport - Autonomous Task Execution")
    _OUT("=" * 76)
    _OUT(f" • Endpoint : {base_url}")
    _OUT(f" • Model    : {model}")
    _OUT(f" • Workspace: {workspace}")
    _OUT(f" • Task     : {task}")
    _OUT(f" • Memory   : {'ENABLED' if with_memory else 'OFF'}")
    _OUT("=" * 76 + "\n")


def help():
    _OUT("\n💡 Available Commands & Tips:")
    _OUT("   - Type any natural language task: 'Create app.py with Flask'")
    _OUT("   - '/memory <query>' : Search project memory (BM25 + Vector)")
    _OUT("   - '/wiki [topic]'   : Read canonical domain knowledge pages")
    _OUT("   - '/files'          : View all files created so far in workspace")
    _OUT("   - '/steps <task>'   : Walk a long task one step at a time, each step in a fresh chat")
    _OUT("   - '/clear'          : Reset the conversation (fresh agent session)")
    _OUT("   - 'exit'            : Quit the coding session\n")


def step_out(text="", end="\n", flush=False):
    """Step mode's print-style writer: the runner streams a reply without a newline, then ends the line."""
    _OUT(text, end=end, flush=flush)


def files(workspace, names):
    _OUT(f"\n📂 Files currently in {workspace} ({len(names)} total):")
    if not names:
        _OUT("   (Workspace is currently empty)")
    for f in names:
        _OUT(f"   - {f}")
    _OUT("")


def memory_usage():
    _OUT("\nUsage: /memory <search query>\n")


def memory_unavailable():
    _OUT("\nMemory engine not available.\n")


def memory_results(query, results):
    _OUT("\n" + "-" * 60)
    _OUT(f"🔍 Memory Search: '{query}'")
    _OUT("-" * 60)
    if not results:
        _OUT("No relevant memory found.")
    for i, r in enumerate(results or [], start=1):
        _OUT(f"[{i}] [{r['category'].upper()}] {r['title']} ({r['path']}#L{r['start_line']}-L{r['end_line']})")
        for line in r["content"].strip().splitlines()[:4]:
            _OUT(f"    | {line}")
    _OUT("-" * 60 + "\n")


def wiki_topics(names):
    _OUT("\n📚 Available Wiki Topics (.wiki/):")
    for name in names:
        _OUT(f"   - {name}")
    _OUT("Usage: /wiki <topic>\n")


def wiki_missing(topic):
    _OUT(f"\nTopic '{topic}' not found in .wiki/\n")


def wiki_page(stem, text):
    _OUT("\n" + "=" * 60)
    _OUT(f"📖 Wiki: {stem.upper()}")
    _OUT("=" * 60)
    _OUT(text)
    _OUT("=" * 60 + "\n")


def wiki_context_added(stem, *, truncated=False, limit=2400):
    if truncated:
        _OUT(f"Added '{stem}' as reference context for your next request (first {limit:,} chars).\n")
    else:
        _OUT(f"Added '{stem}' as reference context for your next request.\n")


def thinking_block(text):
    _OUT(text)


def answer_prompt():
    _OUT("\nCodeAgent [Local LLM] > ", end="", flush=True)


def chunk(text):
    _OUT(text, end="", flush=True)


def end_answer():
    _OUT("\n")


def goodbye():
    _OUT("\n👋 Happy coding! All files saved in workspace.\n")


def interrupted():
    _OUT("\n\n👋 Exiting session.\n")


def task_error(exc):
    _OUT(f"\n❌ Error during task execution: {exc}\n")


def cleared():
    _OUT("\n🧹 Conversation cleared. Fresh session started.\n")


def task_report(lines):
    _OUT("\n".join(lines) + "\n")


def missing_sdk(detail=None, out=None):
    emit = out or _OUT
    emit("\n❌ [ERROR] Missing dependency: 'google-antigravity' is not installed or could not load.")
    if detail:
        emit(f"   Cause: {detail}")
    emit("👉 Run: .\\run.bat (or pip install -r requirements.txt). See docs/FIRST_RUN_WINDOWS.md.\n")


def no_model():
    _OUT("No model chosen yet. Run python run.py first, or pass --model.")
