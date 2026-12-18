# Changelog

All the notable changes to Homeport live here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Fixed

- The relay no longer sends a chat request that is still too big for the window after it dropped the middle turns. It keeps shrinking: older tail turns, then the middle of the longest texts (tool results first, your latest message last). A request with no middle turns is shortened instead of passed through. Long tool-call arguments (a 50 KB `write_file`, string or Ollama object) are cut the same way, keeping the call's name and id; images in messages older than your latest one become `[image removed to fit the window]`; and if your latest message alone is too big it is cut as the very last step and the relay log says so. Its token count also assumes 3 characters per token, not 4, so code and JSON no longer slip over the window.
- A read-only or locked `homeport-state.json` no longer crashes setup or stop.
- When Homeport can't write its data folder, setup now says so, prints the PowerShell fix, and starts no hidden copy. A background start that dies leaves its reason in `logs/homeport-start.log`.
- `Memory index skipped` now names the index file and what to check.
- The ready banner says the agent asks before running commands (unless you turned that off) and shows `127.0.0.1`.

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
