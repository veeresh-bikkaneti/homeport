# From zero to start coding with Homeport

> A start-to-finish guide to setting up and using a private AI pair programmer on your own machine. It runs on the official Google Antigravity SDK (`google-antigravity`) and local open-source models (Ollama, LM Studio, vLLM).

---

## Table of Contents
1. [What can this agent do?](#1-what-can-this-agent-do)
2. [Prerequisites & system architecture](#2-prerequisites--system-architecture)
3. [Zero setup (3-minute quickstart, plus the model download the first time)](#3-zero-setup-3-minute-quickstart-plus-the-model-download-the-first-time)
4. [Start coding: interactive pair-programmer shell](#4-start-coding-interactive-pair-programmer-shell)
5. [Start coding: one-shot autonomous task CLI](#5-start-coding-one-shot-autonomous-task-cli)
6. [3 end-to-end real world coding recipes](#6-3-end-to-end-real-world-coding-recipes)
   - [Recipe 1: Scaffold a complete FastAPI backend microservice](#recipe-1-scaffold-a-complete-fastapi-backend-microservice)
   - [Recipe 2: Write automated unit tests for existing code](#recipe-2-write-automated-unit-tests-for-existing-code)
   - [Recipe 3: Refactor legacy code & modernize architecture](#recipe-3-refactor-legacy-code--modernize-architecture)
7. [The developer SDK handbook (writing your own agents in Python)](#7-the-developer-sdk-handbook-writing-your-own-agents-in-python)
8. [Advanced backend integration (LM Studio, vLLM & Google Research Harness)](#8-advanced-backend-integration-lm-studio-vllm--google-research-harness)
9. [Troubleshooting & pro-tips](#9-troubleshooting--pro-tips)
10. [Docker clean-room test drive](#10-docker-clean-room-test-drive)
11. [Product specification & consensus governance](#11-product-specification--consensus-governance)
12. [Web check (optional)](#12-web-check-optional)

---

## 1. What can this agent do?

Unlike web-based chat interfaces or API-metered plugins, this agent runs on your own hardware. Here is what that gets you:
- Private by default: no telemetry. Your chats, code and files stay on this PC. The model menu looks up model sizes, upgrades and search results online unless you use `--offline` (or `HOMEPORT_OFFLINE=1`), and a model downloads only when you say yes. If you set up the optional fact check, it sends the claim it checks, unless offline is on. Ollama is a separate program and may contact its own servers; Homeport does not make or control those connections. Setup downloads packages, Ollama, and the model.
- Zero fees: No monthly subscription ($0/mo) and no token billing.
- Real disk access: The agent inspects folders, reads your source code, writes new files, and applies changes directly in your project workspace.
- Model freedom: swap models whenever you like. With 15.5 GB of VRAM or more the quickstart's tier table picks `gpt-oss:20b`; smaller machines get `qwen2.5-coder` or `llama3.2`. Use `qwen2.5:14b` for code reasoning, `llama3.1:8b` for lightweight laptops, or `gemma2:27b` for creative design. The examples in this guide and the `.env` default use `qwen2.5:14b`, which also runs the agent. Heads up: gemma2:27b holds only about 8K tokens at once, which is too small for coding apps, so use it for chat and ideas, not for editing files.

---

## 2. Prerequisites & system architecture

### Hardware matrix
| Component | Minimum | Recommended | Notes |
| :--- | :--- | :--- | :--- |
| **OS** | Windows 10/11, macOS, Linux | Any modern 64-bit OS | Native setup tested on Windows 11 only. The Docker image runs on Linux in CI. |
| **RAM** | 8 GB | 16 GB - 32 GB | System memory is used for CPU offloading |
| **GPU** | None (runs on CPU) | NVIDIA RTX (8GB+) or Apple Silicon | GPU accelerates token generation |
| **Python** | 3.11, 3.12 or 3.13 | 3.12 or 3.13 | Global or managed via `uv` / `pyenv` |
| **Inference Server** | [Ollama](https://ollama.com) | Ollama running locally | Serves OpenAI-compatible REST API |

### How it works under the hood
```
  Developer (Terminal / Python Script)
                │
                ▼
   ┌──────────────────────────────────────────────┐
   │ code_agent.py (Developer CLI & Shell)        │
   └──────────────────────┬───────────────────────┘
                          │ passes prompt + workspace paths
                          ▼
   ┌──────────────────────────────────────────────┐
   │ Google Antigravity SDK (`google-antigravity`) │
   └──────────────────────┬───────────────────────┘
                          │ LocalOpenAIConnectionStrategy (POST /v1/chat/completions)
                          ▼
   ┌──────────────────────────────────────────────┐
   │ Ollama Inference Engine (127.0.0.1:11434)    │
   │ Models: qwen2.5:14b / llama3.1:8b            │
   └──────────────────────┬───────────────────────┘
                          │ Model emits function call: write_to_file(TargetFile, CodeContent)
                          ▼
   ┌──────────────────────────────────────────────┐
   │ Safety policy: shell commands ask first      │
   └──────────────────────┬───────────────────────┘
                          │ Writes file directly to disk
                          ▼
   ┌──────────────────────────────────────────────┐
   │ Target Project Workspace (e.g., ./my-app)    │
   └──────────────────────────────────────────────┘
```

---

## 3. Zero setup (3-minute quickstart, plus the model download the first time)

Goal: go from nothing to your first AI-written file. The setup itself takes a few minutes. Add the model download if you have no model yet. The download is roughly 14 GB for `gpt-oss:20b` (15.5 GB of VRAM or more), or 9 GB or less for the smaller picks.

> Pre-flight checklist
> - Windows 11 is the only system we tested natively. macOS and Linux should work, and we have not checked.
> - Free disk: about 15 GB for `gpt-oss:20b`, or 10 GB for a 14B model.
> - RAM: 16 GB or more is comfortable. With 8 GB, use a 3B or 7B model, and let `run.py` pick.
> - Python 3.11, 3.12 or 3.13, and git.
> - Ollama: install it from [ollama.com/download](https://ollama.com/download) (Windows, macOS, and Linux installers are all there).
> - Time: a few minutes of setup plus the download, and the first run goes quiet while packages install.

### Which terminal am I in? (Windows)

Check this before you type the first command. Windows has two text windows that look alike.

| The line starts with | You are in | Launch with | Activate the environment with |
|---|---|---|---|
| `PS C:\Users\you>` | PowerShell | `.\run.bat` | `.\venv\Scripts\Activate.ps1` |
| `C:\Users\you>` (no `PS`) | Command Prompt | `run.bat` | `venv\Scripts\activate.bat` |

A `.ps1` file only works in PowerShell. You rarely need to activate by hand, because the launcher does it for you.

### Step 1: Install
Install three things: Python, git and Ollama. Most of the waiting is downloads.

1. Check that Python and git are installed (use `python3` instead of `python` on macOS and Linux):
   ```bash
   python --version
   git --version
   ```
   You should see Python 3.11, 3.12 or 3.13, and a git version. If Python is missing, install 3.12 from [python.org](https://www.python.org) or run `winget install -e --id Python.Python.3.12 --source winget`.
2. Download Ollama from [ollama.com/download](https://ollama.com/download) and install it.
3. Start it. On Windows it runs from the system tray on its own. Otherwise run `ollama serve` in a terminal and leave that window open.
4. Check that it answers:
   ```bash
   ollama --version
   ```

You should see a version number. If you get "command not found", close the terminal and open a new one. The installer updates your PATH, and an old terminal doesn't know yet.

### Step 2: Clone and run
The bootstrap takes about 3 minutes the first time, not counting any model download, and under a minute after that.

1. Get the code. On Windows, start from your own folder in a normal (non-Admin) terminal: PowerShell folks run `cd $HOME` first, Command Prompt folks run `cd /d %USERPROFILE%`. Please do not clone into a Windows system folder like System32 or Program Files; the setup cannot live there.
   ```bash
   git clone https://github.com/veeresh-bikkaneti/homeport.git
   ```
2. Step into the folder and stay there for the rest of this guide:
   ```bash
   cd homeport
   ```
3. Run the one-click bootstrap. First check which terminal you are in. A line that starts with `PS C:\...>` is PowerShell. A line like `C:\...>` with no `PS` is Command Prompt. Then pick the line that matches. The [Windows step-by-step guide](docs/FIRST_RUN_WINDOWS.md) shows what you should see after each step.
   - Windows, PowerShell (the line starts with `PS`):
     ```powershell
     .\run.bat
     ```
   - Windows, Command Prompt (no `PS`):
     ```cmd
     run.bat
     ```
   - macOS / Linux:
     ```bash
     chmod +x run.sh && ./run.sh
     ```
4. Wait. The middle of the run is quiet, because the packages install silently. It looks stuck, but it isn't. On Windows the first run took a few minutes, so go make a coffee.

From here the bootstrap runs five stages, and Homeport starts right after the Server stage. The next sections walk through each one in order. Each stage gets its own frame on screen, and you only answer questions in Stage 3 (the model menu) and Stage 4 (the offers).

#### Stage 1 of 5: Environment
It creates your Python virtual environment (`venv`), copies `.env.example` to `.env` if you don't have one yet, and installs the packages if `google.antigravity` won't import. Then it relaunches itself with the venv's Python. The first run does all of this. Later runs skip this stage, because they already run inside the venv.

#### Stage 2 of 5: Server
It checks that Ollama answers. If it doesn't, the bootstrap starts `ollama serve` for this PC only (bound to `127.0.0.1`) and waits up to 12 seconds for it to answer. If Ollama isn't installed at all, it prints the install line and stops, so go back to Step 1. If your `.env` points at an OpenAI-compatible server such as LM Studio or vLLM (see [section 8](#8-advanced-backend-integration-lm-studio-vllm--google-research-harness)), this check is skipped and nothing is downloaded.

#### Homeport: starts after Server
Once Ollama answers, the launcher starts Homeport, a small live page about your model, and prints one line:

```
Homeport is running at http://127.0.0.1:<port>. Type stop there, or run python homeport.py stop, to end it.
```

The browser opens once. A second run reuses the Homeport that is already up. To stop it, type `stop` in the Homeport page or run `python homeport.py stop`. Homeport doesn't start with `--monitor`, `--no-monitor`, or an OpenAI-compatible server. [The Homeport guide](docs/HOMEPORT.md) has the details.

#### Stage 3 of 5: Model
**Optional: you can skip this one.** Stage 3 picks a model that fits your machine and offers to download it if you have none (nothing downloads until you type y), and it reuses any capable model you already have, so nothing downloads twice. On a normal terminal, stage 3 shows a short menu, and Enter takes the pick for your machine. `--yes` skips the menu and never downloads. If you want the default pick for your hardware, skip ahead.

Want to choose the model yourself? Pull the one `run.py` would pick for your machine, or any tool-capable model. The download time depends on your connection.
```bash
# What run.py picks when no model is installed:
#   15.5 GB+ VRAM:                             ollama pull gpt-oss:20b         (about 14 GB)
#   15 GB VRAM (or 8 GB VRAM and 32 GB RAM):   ollama pull qwen2.5-coder:14b   (about 9 GB; no tool calls in our tests)
#   8 GB+ VRAM or 16 GB+ RAM:                  ollama pull qwen2.5-coder:7b    (not measured)
#   anything smaller:                          ollama pull llama3.2:3b   (may give poor chat answers and fail coding tasks)
```

You should see the model in `ollama list`.

When the model menu shows up, each row says how the model fits: `fits GPU` (fits in your graphics card), `part on CPU` or `mostly CPU`. It is an estimate from size and memory, and `edits files` or `chat only` tells you whether the model can change files. Enter keeps the model marked `current`. The README has a sample menu.

#### Stage 4 of 5: Context
It reads the context window your model really has, and checks it against what your graphics card can hold. Once in a real terminal, it may offer a larger copy of the model, sized to your GPU. With `--agent`, this stage also offers VS Code and a small checkpoint file, `.agl/checkpoint.md`, that keeps your plan and progress in one place.

#### Stage 5 of 5: Launch
It starts the built-in shell. With `--agent pi`, `opencode`, `codex` or `claude`, your chosen coding agent starts instead, and the one-job demo below does not run.

In the built-in shell, the agent does one small job first: it writes `workspace/index.html`, the file gets checked, and you see either "Demonstration complete" or a plain note that nothing was written. A lot of HTML scrolls past while the model writes the demo page, and that is normal. You then land at a `You >` chat prompt. Type `exit` for now. Section 4 shows how to use it properly.

No terminal at all (piped input, CI, or `--yes`)? Stage 5 is skipped. The run ends in the LEVEL CLEAR box with a `Ready:` line, and it never runs the demo or the chat.

Prefer a browser? `python run.py --serve` starts a memory search page on a free port. On its first run it builds its own virtual environment and installs packages, so expect a wait. It has no login, so keep it on your own machine.

#### Two errors you may meet
- `No module named 'google'`: you are outside the virtual environment. Activate it (see the start of section 4), then run the command again.
- `Connection refused` on `127.0.0.1:11434`: Ollama is not running. Start the Ollama app, or run `ollama serve` in a terminal and leave it open.

---

## 4. Start coding: interactive pair-programmer shell

The interactive shell lets you chat with your local agent about any project folder on your machine. Prefer working inside an editor? See [Use your local model from Antigravity or VS Code](README.md#use-your-local-model-from-antigravity-or-vs-code).

Long tasks can outgrow the window, and that is normal. Stage 4 of 5 can offer a small file, `.agl/checkpoint.md`, that keeps your plan and progress in one place. Your coding app reads it first and updates it before it stops, so a fresh session can carry on where the last one left off. Say no and nothing changes.

### Before you start: activate the virtual environment

Using `run.bat`, `run.ps1` or `run.sh`? Skip this: they handle the environment for you. You only need it when you run `code_agent.py` yourself.
Do this once per terminal window, from inside the `homeport` folder. After that, plain `python` is the right command for everything below.
- Windows PowerShell (the line starts with `PS`): `.\venv\Scripts\Activate.ps1` (if PowerShell blocks scripts, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first)
- Windows Command Prompt: `venv\Scripts\activate.bat`
- Git Bash on Windows: `source venv/Scripts/activate`
- macOS / Linux: `source venv/bin/activate`

You should see `(venv)` at the start of your prompt.

### Launch on any project folder:
```powershell
# Start here: work inside the local workspace folder:
python code_agent.py --workspace ./workspace

# Later, point it at your own project:
python code_agent.py --workspace "C:\path\to\my-app"
```

### Example interactive session:
```text
============================================================================
 🚀 Homeport - Local Developer Coding Shell
============================================================================
 • Server Endpoint : http://127.0.0.1:11434/v1
 • Active Model    : qwen2.5:14b
 • Active Workspace: C:\path\to\homeport\workspace
 • Shell commands  : asks first, Run it? [y/N]
 • Memory Fabric   : AVAILABLE (/memory, /wiki)
============================================================================
 Type your coding request below (e.g., 'Create a calculator CLI in Python').
 Commands: /memory <query>, /wiki [topic], /files, /clear, /help, exit/quit
============================================================================

CodeAgent [You] > Create a python module database.py with an SQLite helper class that handles creating tables and inserting records safely.

CodeAgent [Local LLM] > I have created `database.py` in your workspace with parameterized queries, context manager connection handling, and error logging.

CodeAgent [You] > /files
📂 Files currently in ./workspace (3 total):
   - .gitkeep
   - database.py
   - index.html

CodeAgent [You] > Now create a test_database.py using pytest to verify table creation and inserts.

CodeAgent [Local LLM] > Created `test_database.py` with in-memory SQLite fixtures and test assertions.
```

Your model's wording will differ a little. `/files` also lists `index.html`, which the setup demo wrote.

One limit before you try this on real code. Creating a new file from a plain prompt, as above, mostly works. Editing an existing file is less reliable. Measured 2026-12-26 and 27 on a 16 GB card, one try per task: `qwen2.5:14b-ctx16k` passed 8 of 30 trials (5 of 21 on existing files) and `gpt-oss:20b-ctx16k` passed 20 of 30 (12 of 21). On multi-file tasks `gpt-oss:20b-ctx16k` passed only 3 of 12, or 4 of 12 with `/steps`, still under half. Many of the failed `/steps` runs in later tries died on an Ollama error: it could not read the model's tool call. `qwen2.5-coder:14b` made no tool call in 30 of 30. Commit first and check `git diff`.

### Built-in shell commands:
- `/memory <query>` : Searches your project notes and docs and shows the best matches.
- `/wiki [topic]`   : With no topic, lists the pages in `.wiki/`. With a topic, such as `/wiki architecture`, prints that page.
- `/files`          : Lists all files currently created in your workspace directory.
- `/clear`          : Resets the conversation with a fresh agent session.
- `/help`           : Displays tips and syntax guides.
- `exit` or `quit`  : Closes the coding session.

### Automatic memory augmentation:
Launch with `--with-memory` to prepend the top 2 most relevant project memory chunks (1,200 characters each at most) to the model's context for each coding task, which keeps the token window small:
```powershell
python code_agent.py --workspace ./workspace --with-memory
```

### Step mode: `/steps <task>`

Got a task too big for the window? In the shell (the one `python run.py` opens, or `code_agent.py`), type `/steps <task>`. It makes a plan of 2 to 8 steps, and you type `y` to start. Each step runs in a fresh chat, so the model only sees the checkpoint and that step. Quit whenever you like: the next start offers to resume. You can also type a test command after the plan; a step passes only when the model says yes and the test exits 0.

---

## 5. Start coding: one-shot autonomous task CLI

Want to hand the agent one job and let it finish without chatting? Use the same terminal as section 4 (the one showing `(venv)`) and pass the `--task` flag:

```powershell
python code_agent.py --workspace "./my-project" --task "Build a CLI tool in cli.py using argparse that converts JSON files to CSV."
```

The agent writes the code, saves `cli.py` to your workspace with its `write_to_file` tool, prints its reply, and exits. You should see `Task completed. Created 1, changed 0.` and the new file listed.

See a warning that no files were created instead? The model answered without writing anything, which small local models do now and then. Run the same command again, or name the file in the task, for example "Create hello.py that prints hi".

If the workspace folder doesn't exist yet, it is created for you. You may also see a line such as "The workflow is running in the background ... task logs are available at file:///...". That is the SDK's own task log, not an error. Look in your workspace folder for the new file.

**What works best.** Small local models do one-step jobs best, such as creating a new file from a clear prompt. Measured 2026-12-26 and 27 on a 16 GB card, one try per task: `qwen2.5:14b-ctx16k` passed 8 of 30 trials (5 of 21 on existing files) and `gpt-oss:20b-ctx16k` passed 20 of 30 (12 of 21). On multi-file tasks `gpt-oss:20b-ctx16k` passed only 3 of 12, or 4 of 12 with `/steps`, still under half. Many of the failed `/steps` runs in later tries died on an Ollama error: it could not read the model's tool call. `qwen2.5-coder:14b` made no tool call in 30 of 30. Commit before you start, and run `git diff` after every task.

---

### Use a better coding agent

The built-in shell is a solid first friend, but sometimes you want a sturdier sidekick. One command wires a terminal agent to the model you already have:

```bash
python run.py --agent pi          # tiny and focused, great with small local models
python run.py --agent opencode    # more features: MCP, LSP, sub-agents
python run.py --agent codex       # no config file at all
python run.py --agent claude      # Claude Code on your local model, with its own config folder
```

It asks before it installs anything (`[y/N]`, and the default is no), merges a provider entry into the agent's own config while keeping everything else you had, and starts the agent in the folder you ran it from. One catch: `run.py` lives in homeport, and `run.sh` and `run.bat` always start there. Run from inside homeport and the agent works in the `workspace/` folder, so it cannot wander into this repo's own files. To work on your own project, add `--workspace <path to your project>` (Windows: `run.bat --agent pi --workspace C:\path\to\project`), or run `python <path-to>/homeport/run.py --agent pi` from inside your project. Every run prints the folder it picked. Just want the config? Add `--agent-config-only` and it prints the start command instead of launching.

One gotcha that trips almost everyone, so you are in good company: these agents do best with a **64k-token context window**, and Ollama starts smaller than that on most PCs. You do not have to guess: setup's CONTEXT stage says the window your model runs with and the largest one your GPU can hold (8K, 16K, 32K or 64K). Under about 20 GB of VRAM that is often 16K, and `/steps <task>` splits a long task to fit. It can make a copy of your model with that window, with no download. If you would rather set it yourself, use the Ollama app's settings, or `OLLAMA_CONTEXT_LENGTH=<size> ollama serve` in bash (`$env:OLLAMA_CONTEXT_LENGTH=<size>; ollama serve` in PowerShell), with a size the CONTEXT stage said fits. Too small and the agent can seem forgetful, because it is. The full table of agents, licenses and the Antigravity-specific caveats lives in [the README](README.md#pick-a-coding-agent).

Got a Claude subscription and want to try Claude Code on your local model? `--agent claude` keeps everything in a separate `~/.claude-local` folder and one child process, so your normal sessions stay on your subscription. If you ever wonder whether something rerouted them, `python run.py --agent claude --doctor` checks without changing anything. The [README section](README.md#claude-code-with-your-local-model) covers the details, plus what to do when your limit hits mid-task (`python run.py handoff`).

---

## 6. 3 end-to-end real world coding recipes

Here are three copy-paste workflows you can run right now:

### Recipe 1: Scaffold a complete FastAPI backend microservice

Run this single command:
```powershell
python code_agent.py --workspace "./api_backend" --task "Build a complete FastAPI REST API in main.py for a Task Manager with endpoints: GET /tasks, POST /tasks, GET /tasks/{id}, and DELETE /tasks/{id}. Include Pydantic schemas for input validation and SQLite for storage."
```

The agent generates this inside `./api_backend/main.py`:
- Pydantic models: `TaskBase`, `TaskCreate`, `TaskResponse`.
- SQLite database initialization with auto-created tables.
- FastAPI dependency injection for database connections.
- JSON responses with HTTP status codes (200, 201, 404).

---

### Recipe 2: Write automated unit tests for existing code

Suppose you have an existing file `calculator.py` in your project folder. Tell the agent to inspect it and write tests.

> Heads-up: this recipe starts from an existing file, which is the weak spot of `qwen2.5:14b`. It may write nothing or write the wrong thing. Commit first, and see the note in section 5.

```powershell
python code_agent.py --workspace "./my_codebase" --task "Inspect calculator.py and create tests/test_calculator.py with full pytest unit tests, including tests for boundary conditions, invalid types, and zero-division errors."
```

Then run your tests immediately:
```powershell
pytest ./my_codebase/tests/test_calculator.py
```

---

### Recipe 3: Refactor legacy code & modernize architecture

Ask the agent to refactor synchronous or blocking Python code into `asyncio`.

> Heads-up: editing an existing file is the weakest spot of `qwen2.5:14b`. In our tests it emptied or rewrote the file wrongly, or did nothing. Commit first and check `git diff`. `gpt-oss:20b` did better in our 2026-12-26 run (12 of 21 on existing files, against 7 of 21), and still missed plenty.

```powershell
python code_agent.py --workspace "./my_codebase" --task "Refactor fetcher.py to use httpx and asyncio instead of the blocking requests library. Ensure proper exception handling and timeout configurations."
```

---

## 7. The developer SDK handbook (writing your own agents in Python)

You aren't stuck with the pre-made scripts. The Google Antigravity SDK lets you build your own agents in about 30 lines of Python.

### Minimal custom agent script (`my_custom_agent.py`):

```python
import asyncio
import os
from google.antigravity import Agent, LocalOpenAIAgentConfig
from google.antigravity.hooks import policy

async def build_software():
    # 1. Define your project workspace
    workspace = os.path.abspath("./my_new_app")
    os.makedirs(workspace, exist_ok=True)

    # 2. Configure the local agent
    config = LocalOpenAIAgentConfig(
        model="qwen2.5:14b",                          # Your local model
        base_url="http://127.0.0.1:11434/v1",         # Local Ollama endpoint
        workspaces=[workspace],                       # Allowed disk access
        policies=[policy.allow_all()],                # No questions: fine for a throwaway sample
    )

    # 3. Launch the agent lifecycle
    async with Agent(config) as agent:
        prompt = (
            f"Create a file named server.py in workspace '{workspace}' "
            "that sets up a basic HTTP server listening on port 8080."
        )
        print(f"Instructing agent on workspace: {workspace}...\n")
        
        # 4. Stream response tokens in real-time
        response = await agent.chat(prompt)
        async for token in response:
            print(token, end="", flush=True)

    print("\n\n✅ Done! File created on disk.")

if __name__ == "__main__":
    asyncio.run(build_software())
```

### Safety policies: ask first, or autonomous
- Ask first (Homeport's default): the agent reads and writes files in the workspace freely, but every shell command shows the exact command and waits for `Run it? [y/N]`. Homeport's scripts build this with `policy.confirm_run_command` (`agl/app/agent_policy.py`).
- Autonomous (`policy.allow_all()`): the agent runs every tool without asking. The sample above uses it to stay short. In Homeport you turn it on with `AGL_AUTONOMOUS=1`, and it prints a warning.

---

## 8. Advanced backend integration (LM Studio, vLLM & Google Research Harness)

### Option 1: LM Studio
1. Open LM Studio, load your model (e.g., `Qwen2.5-14B-Instruct-GGUF`).
2. Start the Local Server (port `1234`).
3. Update `.env`:
   ```bash
   LOCAL_LLM_BASE_URL=http://localhost:1234/v1
   LOCAL_LLM_MODEL=qwen2.5-14b-instruct
   ```

### Option 2: vLLM (high-performance Linux server)
```bash
python -m vllm.entrypoints.openai.api_server \
  --model Qwen/Qwen2.5-14B-Instruct \
  --port 8000
```
Then set in `.env`:
```bash
LOCAL_LLM_BASE_URL=http://localhost:8000/v1
LOCAL_LLM_MODEL=Qwen/Qwen2.5-14B-Instruct
```

**What `python run.py` does with these servers:** it asks Ollama first, then asks your server for `/v1/models`. If your server answers, you see "Found an OpenAI-compatible server", the list of models it has loaded, and a pick (the menu on a normal terminal, the best-ranked one with `--yes`). It never downloads anything there, because the server owns its models. Nothing loaded? Load a model in LM Studio (or start vLLM or `llama-server` with one), then run it again. Wrong URL in `.env`? You get one line naming it. `--agent claude` wants an Anthropic-compatible endpoint, which a plain OpenAI-compatible server may not give you, and `--agent codex` stays Ollama-only.

### Option 3: Models from Hugging Face (with Ollama)
Ollama can pull any public GGUF from the Hugging Face Hub. The tag is `hf.co/{username}/{repository}:{quantization}`:
```bash
ollama pull hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m
```
Leave the quantization off and Ollama takes Q4_K_M if the repo has it (otherwise one sensible quant). `huggingface.co/` works as a prefix too, and a private repo needs your Ollama SSH key added to your Hugging Face account. In the model menu, pick the "Hugging Face model" row and type the tag: the launcher checks the repo on Hugging Face first, so a typo does not start a download (a quant the repo does not have gets a warning that lists the ones it does). This is Ollama-only; the row is hidden when your server is not Ollama.

### Option 4: Google Research AI Harness binary
If you build Google's research agent harness from source, point Antigravity at your custom binary:
```powershell
$env:ANTIGRAVITY_HARNESS_PATH="C:\path\to\custom\localharness.exe"
```

---

## 9. Troubleshooting & pro-tips

### 1. Model tool calling compatibility
- ✅ **Qwen 2.5 (`qwen2.5:14b` or `qwen2.5:7b`)**: Strong agent performance. Native support for OpenAI tool schemas.
- ✅ **Llama 3.1 (`llama3.1:8b`)**: Lightweight, fast, supports function calling.
- ⚠️ **Gemma 2 (`gemma2:27b`)**: Good for streaming text and reasoning, but Ollama does not currently enable tool schemas on Gemma 2. Use it for text generation via `test_local.py`.

### 2. File path formatting
Use absolute paths, or relative paths inside the configured `workspaces` array. The agent writes files only inside the declared workspaces.

### 3. Windows Terminal character encoding
If you see `'charmap' codec can't encode character`, make sure your Python scripts reconfigure stdout to UTF-8. `code_agent.py`, `run.py`, and `test_local.py` already do this:
```python
import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
```

---

## 10. Docker clean-room test drive

To run the whole Homeport stack in a disposable container without touching your host's Python environments, use the 1-command Docker test drive.

The exact command differs by shell (CMD, PowerShell, Git Bash, macOS, Linux), so it lives in one place. See the [README Docker section](README.md#1-command-docker-clean-room-test-drive). The one-liner that works everywhere: `python tests/e2e.py docker`.

The test drive checks:
1. Pure pip dependency installation in an unpolluted Linux environment.
2. SQLite FTS5 database initialization and BM25 index generation.
3. Hybrid semantic vector search and Reciprocal Rank Fusion retrieval.
4. Canonical topic loading from `.wiki/` with zero token waste.
5. Container-to-host bridge connection (`host.docker.internal:11434`) to your local Ollama instance.

The script prints what it sees but does not assert, and CI does not run it. CI runs `python tests/e2e.py docker`.

---

## 11. Product specification & consensus governance

The architecture specs and governance records live in these docs:
- [Refined Product Specification](docs/PRODUCT_SPEC.md): Covers the runtime engine, zero-download model scheduler, 3-tier zero-token memory fabric, and security policies.
- [Council Consensus Manifest](docs/CONSENSUS_MANIFEST.md): Voting and deliberation record signed by the Council of Experts (Architect, QA Lead, Systems Engineer, UX Designer, Security Officer) and approved by the Advisor.
- [3-Tier Memory Fabric Specification](docs/MEMORY_SPEC.md): Compares RAG, OKF, and vector DBs, and gives the math for Reciprocal Rank Fusion.

---

## 12. Web check (optional)

The shell can look a fact up before it repeats it. It tries a local SearXNG at `AGL_SEARXNG_URL` first. Tavily is used only when `TAVILY_API_KEY` is set and SearXNG is unset or unreachable. Otherwise every claim is "Data not available." No model is pulled. The setup note is [docs/mockups/verifier.md](docs/mockups/verifier.md).

---

Run `python code_agent.py` to start your first session. The loop is simple: you ask, the agent reads and writes files in your workspace, and your code stays right there with you. Happy coding.
