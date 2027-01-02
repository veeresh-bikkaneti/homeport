# Changelog

All the notable changes to Homeport live here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

- Hardening: the coding agent stops after 200 tool calls in a session, and refuses a blank write over a file that has text.
- Hardening: a new or renamed persona can't be called "Homeport" or "System".
- Hardening: the page server gives a whole request 30 seconds to arrive, the Host header is checked in full, and the pass-through answers 400 to absurdly nested JSON.
- The autonomous-mode warning now says its commands aren't held to the project folder.
- The coding agent can no longer empty a file by naming the text argument wrong. The write is refused, and the model is told which argument to use.
- An edit whose target text still carries the viewer's line numbers is refused with the reason.
- A new install no longer starts on `qwen2.5:14b` because the `.env` template named it. Setup now ranks the installed models. A `.env` you already have is left as it is.
- The built-in shell is told to ask, or to say what it assumes, before changing files when a request names no file or result.
- Home Chat looks back: when you ask about something said earlier than the newest 40 messages, matching lines from that persona's older chat go along with your question. It keeps 600 messages per persona, up from 200.
- Home Chat offers to remember: tell a persona a lasting fact and a "Remember this?" box shows the exact note. Nothing is saved unless you press Yes.
- Home Chat takes long messages, up to what the loaded model's window holds. One that is too long is refused with the numbers.
- In a long chat, Home Chat leaves out the oldest messages when the loaded model's window is full, so the reply keeps its room. Asking about something in a left-out message still finds it; before, it was lost without a word.
- A fridge note that gives the model orders ("end every reply with...") is refused when you save it, and such sentences in already saved notes are not sent. It is a list of English word patterns, so a cleverly reworded order can still get through.
- On a PC with 8 GB of memory and no graphics card, the model menu says plainly that the model that fits can chat but can't do coding work (#337).
- An empty model reply now says so, instead of showing a blank answer.
- Setup says what pip will download before it runs.
- Security: requests to this PC (Ollama, the relay, health checks) no longer go through `HTTP_PROXY` or the system proxy, and coding apps we start are told the same.
- Security: the coding agent's file tools stay inside the workspace folder, in autonomous mode too.
- Security: a folder anywhere inside Homeport's own code now sends the agent to `workspace/`, and a model name with a trailing newline is refused.
- Home Chat replies appear as they are written, with a small speed line under each one, and Stop now stops the model (#338).
- Home Chat and the built-in shell now show on the dashboard Timeline (#329).
- The model menu looks up newer models, and offers to remove the ones they replace. Nothing is removed unless you type yes (#331).
- The terminal deck shows the running pass-through and the loaded model, and setup tells you how to open it (#332).
- Home Chat now says when a chat is long enough that the model may forget its oldest messages, and points you to the fridge notes (#330).
- The Windows guide explains the "Actual environment location" note you can see on a `subst` drive.
- The model menu no longer says "mostly CPU" for a model that fits your graphics card just because another model is loaded (#313).
- In a classic console window, setup now keeps your font. Symbols that window cannot draw show as plain text such as [ok] and [x] (#312).
- The 8 GB figures in the Windows guide now say what failed: the demo did not write its web page, and `--probe` failed because its test file did not hold the expected text.
- The setup film on the site is new. It shows today's menu and setup, ends on the Homeport page, and has captions and no sound.
- The Board page wears the same dark look, menu and footer as the rest of the site. It opens with what is in progress, what is next and what just finished, and adds a Backlog tab and filters.
- Fixed bugs stay on the Board under Closed, and an open issue the Board cannot place is named at the top.
- The guide pages share the site menu and use the site's heading font.
- A pull request now has to name the issue it closes, or say why it closes none.

## [1.4.1] - 2026-12-23

Fixes and live checks after 1.4.0 (PRs 301 to 305). Still open: a screen-recorded setup film (#287) and a timed run from a clean Windows PC (#293). Test VMs ran setup at 8 GB and 4 GB, but Python and Ollama were installed before the clock started, so those runs are not a beginner's first run. opencode now starts on Windows (#191) and created a file in a live run; editing an existing file with it is still unmeasured.

### Security
- Web requests made without their own opener refuse a redirect to another host or from https down to http, like the same-host opener already did.
- `serve.py` (Memory search) drops a client that sits silent for 30 seconds, and a route that crashes answers a short 500 with no traceback, the same as the Homeport page.

### Fixed
- Setup checks that the agent library loads after `pip install`. If it does not, setup prints the real error with a next step and stops, instead of reporting success.
- A missing agent library gives one plain message, not a Python traceback, in both the shell and `code_agent.py`.
- A second start checks the agent library before any model step.
- `--probe` no longer cuts a single model call off at 60 seconds; a slow CPU model gets the whole 120 seconds.
- A malformed local address such as `http://[::1]x:1` is refused on every supported Python version.
- Uninstalling a zip download says the folder is not a git clone, instead of claiming git shows changes.
- On Windows, a first run with `--script` exits with the real result.
- On npm 12 or newer, which blocks install scripts by default, setting up opencode passes `--allow-scripts=opencode-ai` (that package only), so its install script puts the real `opencode.exe` in place. Before, npm left a 479-byte stub and Windows refused to start it.
- A model already running with 8,192 tokens or more no longer says the GPU "cannot fit an 8,192 window"; it says there is no free room for a bigger window.
- After Ollama restarts, the deck tries a failed read of a model's shape again after 30 seconds instead of keeping it until Homeport restarts.
- `homeport.py --deck --commands FILE` ends the deck once the file's lines have run, even without a closing `stop`.

### Changed
- The 8K `/steps` test uses real model replies and counts the real system prompt and tools, at 3 characters per token.
- `docs/FIRST_RUN_WINDOWS.md` and the README say the setup demo writes `workspace/index.html` only with about a 16K window, and add a Windows Sandbox checklist for a clean-PC run.
- The README, the Windows guide and the site say what a PC without a graphics card can do, and that below 8 GB of RAM is not supported.
- Site version labels say 1.4.1.

## [1.4.0] - 2026-12-20

Release QA round 7 passed on main 3b86574 (Dec 20): the README sample three times, the fit words, the injection canary, the declined download, a clean uninstall, and a network log that saw no outside connection with offline on. A full audit of 63 product claims ran on the same code the same day; PRs 294 and 296 to 300 fixed 14 of its 16 gaps, each with its own tests and live check. Still open for 1.4.1: a re-shot setup film with captions (#287) and a timed run from a clean Windows PC (#293).

### Security
- The Homeport page refuses cross-site `GET` and `HEAD` calls to its API (a foreign `Origin` or `Sec-Fetch-Site: cross-site`), not only `POST`.

### Added
- `--offline` (or `HOMEPORT_OFFLINE=1`) keeps Homeport on this PC: no request to another host, no model download (the `ollama pull` command is printed instead), and one line saying what was skipped. With it off, the model menu still looks up sizes and upgrades online.
- Run setup, chat and the deck from files, with no one typing: `--answers FILE` answers setup and the model menu, `--script FILE` types lines at `You >`, `--transcript FILE` records the chat (tokens masked), and `homeport.py --deck --commands FILE` runs deck commands. A file that runs out stops the run; it never answers yes for you.
- The first setup run asks which coding app to set up (Homeport's shell, pi, opencode, codex or Claude Code) and saves the answer. The install is recorded, so uninstall removes it and puts the app's config back.
- The model menu moves with the arrow keys or j/k, the mouse wheel and clicks. Typed answers, pipes and CI work as before.
- `board.html` is a live scrum board read from GitHub Issues: stories, their tasks and a Done rule, laid out like Azure Boards with lanes, state columns and soft WIP limits.
- `--cpu` (or `HOMEPORT_CPU_ONLY=1`) runs a model on the CPU: the menu fits models to RAM, relay calls send `num_gpu: 0`, and the coding shell (from `run.bat --cpu` or `code_agent.py --cpu`) offers a `-cpu` copy of the model with `num_gpu 0`. The copy reuses your weights, downloads nothing, and uninstall removes it.
- On the first Windows setup, Homeport asks once where to keep its data and Ollama's models (default `<clone drive>:\homeport-data`) and sets `HOMEPORT_HOME`, plus `OLLAMA_MODELS` when Ollama has no models yet, for your user only. Uninstall puts both back.
- Thinking models show their reasoning: folded under the answer in Home Chat, and as a short dim `Thinking:` block in the shell (`AGL_SHOW_THINKING=0` hides it). It is never saved or sent back to the model.
- `/wiki <topic>` adds that wiki page as reference for your next request, not only to the screen.
- README explains how the tool loop really runs (reason, act, observe) and says plainly that there is no custom ReAct or chain-of-thought template.

### Changed
- Uninstall follows a setup record: setup writes one line for each thing it adds outside the repo (models it pulled, packages, Ollama, settings files, the agent's state folder), and `--uninstall` takes exactly those away.
- The fit words in the model menu and the deck count the KV cache of the window the model runs with, and a loaded model's real placement from Ollama wins over the estimate. Every page gives one answer on the window: 64k is best, Homeport runs the largest window your GPU holds (often 16K under about 20 GB), and `/steps <task>` splits a long task.
- The big-prompt warning counts the instructions, the tools and the chat so far, not only what you typed. It still never cuts and never refuses.
- The model menu labels each model `edits files`, `chat only` or `unknown`.
- `docs/HOMEPORT.md` names the OWASP lists and editions Homeport is checked against.
- `/steps` with a task too big for the window saves the whole task to `.agl/task.md`, plans from a summary of its parts, and counts 3 characters per token like the relay. The coding shell (`code_agent.py`) asks before sending a prompt over the window, with the same words as `run.py`.
- The model menu hides installed models that can't chat on one `Can't chat (hidden)` line.
- Offline mode also skips coding-app installs and prints the command instead.
- Uninstall removes a data folder Homeport created itself once its own files are gone, and keeps anything else in it.
- The live scrum board (`board.html`) uses the approved board look, still read from GitHub Issues.
- The LLM wiki in `.wiki/` matches the code: the real `write_to_file` arguments, ask-first shell commands, measured page sizes, and no numbers without a source.

### Fixed
- `/steps` names the workspace folder in each step, sends the checker the files' contents (capped, read only from inside the workspace), fails a step whose file is missing or empty before asking the model, and reads the checker's yes or no reliably.
- The file-tool instructions match the arguments the Antigravity SDK 0.1.23 harness requires, so a model is no longer told to send an incomplete `write_to_file` call. `--probe` names the missing tool support when a model can't call tools.
- `run.bat` takes the same model-picking path as the rest of Homeport, so its menu shows the same fit words.
- Saying no to a download goes back to the model menu instead of ending setup. A model with no license listed says `license: not listed, check the model page`.
- The coding app you saved can use `--workspace` and `--continue-local`, and the hand-off reads the checkpoint from the folder the coding app worked in.
- The relay never sends a chat request too big for the window and never refuses one for size.
- Homeport and the relay skip a busy port and print the one they really use. `/files` lists the workspace.
- Stop ends the Homeport process when its steps finish, with a time limit, and logs each step's time.
- winget installs of Python and Ollama use winget's own source, and a failed install shows the manual line.
- `run.bat` fixes a project folder labelled Low integrity when you say yes, and the demo opens the page it built.
- Home Chat is on by default, and `.env` is read when Homeport starts directly.
- Site fixes: guide links that were 404s, header links on phones, the game's arrow keys, and the home page's model advice for 8 GB cards.
- The relay no longer sends a chat request that is still too big for the window after it dropped the middle turns. It keeps shrinking: older tail turns, then the middle of the longest texts (tool results first, your latest message last). A request with no middle turns is shortened instead of passed through. Long tool-call arguments (a 50 KB `write_file`, string or Ollama object) are cut the same way, keeping the call's name and id; images in messages older than your latest one become `[image removed to fit the window]`; and if your latest message alone is too big it is cut as the very last step and the relay log says so. Its token count also assumes 3 characters per token, not 4, so code and JSON no longer slip over the window.
- A read-only or locked `homeport-state.json` no longer crashes setup or stop.
- When Homeport can't write its data folder, setup now says so, prints the PowerShell fix, and starts no hidden copy. A background start that dies leaves its reason in `logs/homeport-start.log`.
- `Memory index skipped` now names the index file and what to check.
- The ready banner says the agent asks before running commands (unless you turned that off) and shows `127.0.0.1`.
- The shell's start banner says shell commands ask first, not `policy.allow_all()`.
- With no checkpoint, `--from-checkpoint` and `--continue-local` explain how to make one.
- `run.bat --uninstall` in the same terminal right after setup finds the data folder setup chose.

## [1.3.1] - 2026-12-12

### Security
- The coding agent asks before it runs a shell command. It shows the exact command (control codes removed, every line quoted, so the command cannot dress itself up as the question) and waits for `y`; no answer, Enter or a closed terminal means no. Reading and writing files and fetching web pages are still allowed without a question; only shell commands are gated. To skip the question, set `AGL_AUTONOMOUS=1` (or pass `--autonomous` to `agent_with_workspace.py`); it prints one warning line. Before, every demo script approved every tool call without asking.
- Uninstall deletes only what Homeport made. A data folder outside the project, or one inside it that holds other files, is kept: only Homeport's own files inside it go, and the folder is listed as a manual step. A home folder, a drive or filesystem root, or a folder that contains your home is refused outright, even with `--yes`. The output says what was kept and why.
- Text the model streams is cleaned before it reaches the terminal, in the shell, the coding agent and the workspace demo, so it can no longer clear the screen or set the clipboard with escape codes.
- The Homeport page server drops a client that sits silent for 30 seconds, and a route that crashes answers a short 500 instead of a stack trace.
- Starting a program through Homeport's process helper refuses `shell=`, so the no-shell rule is enforced and not only written down.
- GitHub Actions run with read-only tokens. Publishing the image and deploying the site each hold their own write permission, every action is pinned to a full commit, and Dependabot keeps the pins fresh. The site build installs with `--ignore-scripts`.
- The Docker image is pinned by digest (read on 2026-12-12) and its code is owned by root. `/app/.memory` stays world-writable for now, so a platform that forces a user id still works.
- New `SECURITY.md`: how to report a problem privately and what Homeport does and does not protect against.

### Fixed
- `setup.bat` and `setup.sh` end by pointing at `.\run.bat` and `./run.sh`.
- Tests no longer call huggingface.co or registry.ollama.ai. A shared guard fails any test that opens a connection to a non-loopback address.
- Personal Windows paths are out of `CONTEXT_MEMORY.md` and the archive, and the generated `graphify-out/` folder is no longer tracked.

### Earlier changes now filed under 1.3.1
Everything below was written under an unreleased 1.3.0 heading. The `v1.3.0` tag points at an older commit, so these changes ship with this release.

### Fixed
- Pressing Enter on the model menu says it is keeping your pick. A run with no menu (piped input, CI, or `--yes`) still names the most capable installed model.
- The home page has two live films, both recorded from a clean clone of the main branch, so the only name on screen is the repository owner. The first is the setup, about seventy-six seconds: the clone, `.\run.bat`, the model menu, the context step, and one file at the `You >` prompt. The second walks the Homeport page once the server is up, including the Blender island and a Home Chat persona. The on-page film credits moved to `site/public/media/NOTICE.md`.
- A pre-push hook (`.githooks/pre-push`) now runs the four repo gates before a push, and `ruff.toml` skips untracked scratch folders so `python scripts/check_arch.py` stays green on a messy local checkout.
- The demo and the chat shell no longer crash at start with `Failed to parse the parameter claims`. The fact-check tool now has type hints, and a test runs every tool through the real SDK converter. If a tool ever fails to load, the session retries once without it and says so in one line. Errors name a cause and a next step, and the full trace goes to `logs/`, not the screen. "Ready" prints only after the session opens, and a small context window gets a plain warning.
- The Windows docs, the site guide and the game now say which terminal each command is for: `.\run.bat` in PowerShell, `run.bat` in Command Prompt. New: [First run on Windows](docs/FIRST_RUN_WINDOWS.md).
- The `--serve` page is now called Memory search and says it is not chat.

### Added
- **Homeport**, a small live page about the model on your PC. It shows what is loaded, what is on the graphics card, how full the window is, and whether a request is still running. It starts after the Server step and has its own guide, [docs/HOMEPORT.md](docs/HOMEPORT.md) (#108, #109, #110, #111).
- The setup guide now walks ten stops, from Install to Coding apps, on the home page and in the game (#112, #115).

### Changed
- The game and the home guide say what the setup really does. The Game links open the game page, and PCs without 3D see a still of the same ten-stop pyramid (this PR).
- The README and the guide now match the setup: Homeport sits between Server and Model, the five stage names are the same, and Ollama links point at ollama.com (this PR).
- Our own Ollama address is `127.0.0.1:11434` in the docs, to match the code's default (this PR).
- The layer seams are closed and the Ollama helper is tidied up, with no change to what you run (#118).

### Fixed
- The home video and the game match the setup on main (#116).
- The guide's navigation stays put when you move between pages (#117).
- The game and the guide match the setup: the Python range is `3.11, 3.12 or 3.13`, and the stop texts say what you actually answer (this PR: fix: game and guide match the setup, docs sweep, release prep).

### Also since 1.2.4
Everything from #60 to #107 that landed after v1.2.4. Most of it is refactoring and docs, so it is grouped by area.

- **Setup, model and context:** `--model` works as an alias (#66), the model menu and the pick-and-pull steps moved into their own modules (#76, #82, #96, #98), the menu honours `--plain` and says how it ended (#106), coding apps get the real context window (#90), the model's own window is read (#100), a copy of the model sized to your GPU can be offered (#101), and a prompt bigger than the window asks first (#102).
- **Memory and relay:** the memory search and index paths moved into `agl/`, with the five memory CLI commands rendered from `agl/ui/memory_cli.py` (#79, #80, #85), the root memory and handoff live in your project (#104), and the relay trims chat requests to the real window in the C2 trial (#103).
- **Homeport groundwork:** read-only backend readers, usage math and settings (#86), and the setup wizard plus a Windows memory index fix (#107).
- **Site:** version label, the 3D stage stays visible, hero text wraps around the drawing, and the guide steps have one source of truth (#60, #63, #64, #73).
- **Refactors, no behavior change:** the `agl` package and its layers (#68, #70, #71, #72, #74, #75, #77, #83), `run.py` cut down to a thin shell under 200 lines (#88), the two biggest functions split up (#84), and the old shims removed (#87).
- **Docs, audits and mockups:** the v1.2.4 memory entry and Windows install notes (#61, #62), the v1.2.4 audit and its doc fixes (#65, #67), the roadmap and handover notes (#89), the debt ledger (#91, #99), and the mockups for the claim verifier, checkpoint, real window, step runner and model menu (#92, #93, #94, #95, #97).
- **Tests:** the Hugging Face offline flag is isolated, so one gate passes in any order (#105).
