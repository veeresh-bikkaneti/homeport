# Homeport (open-source edition)

Previously named `antigravity-local`.

Read this guide on the website: https://veeresh-bikkaneti.github.io/homeport/docs/

> **From zero to coding with one bootstrapped command and a setup wizard.**
>
> - **Goal:** one command takes you from nothing to a local coding agent you chose, on your own model, with your project context, so work keeps going when a cloud limit hits.
> - **Vision:** local AI coding as easy as starting a game, and never stuck on an old model.
> - **Mission:** bootstrap, pick, pull only with your yes, serve, wire any agent, keep shared memory current, and recommend upgrades, all in a guided wizard with plain, readable logs and an arcade feel.

**A coding agent that runs on your PC. No cloud, no API key.**

It helps with small coding tasks, changes that touch a few files, and everyday chat. Long builds with many steps are not reliable yet, so keep an eye on those.

> Run private AI agents on your local machine using the official Google Antigravity SDK (`google-antigravity`) connected to local models (Ollama, LM Studio, vLLM) or Google's open-source Research AI Harness. No cloud lock-in, no API fees. Shell commands ask before they run; autonomous mode is opt-in.
>
> Prefer a guided tour? The [project site](https://veeresh-bikkaneti.github.io/homeport/) walks through each step beside a drawing of your machine, with the architecture diagrams.
>
> Prefer to play it? [Play the zero-to-coding game](https://veeresh-bikkaneti.github.io/homeport/game/) - a side-scroller that walks the same ten stops, from `run.bat` to Hello World in the editor. It is a walkthrough, not a substitute for running the setup yourself.
>
> Prefer to watch? [Watch the live first run](https://veeresh-bikkaneti.github.io/homeport/#watch) on the site, or [open the MP4](site/public/media/brag.mp4): two live films. The first is the setup, about seventy-five seconds with long waits cut, from the clone through .\run.bat and one real file at the You > prompt to the Homeport page. It has captions and no sound. The second, site/public/media/walk.mp4, walks the Homeport page once the server is up.
>
> For an end-to-end developer guide with real-world project recipes and the Python SDK handbook, read [ZERO_TO_CODING.md](ZERO_TO_CODING.md).

---

## Run it with one command

No manual environment creation or dependency hunting. Clone the repo and run one command. The bootstrap script sets up your environment, starts Ollama, offers the best model for your hardware if you have none (it downloads only after you type y), and, in a real terminal, runs a demo and opens an interactive agent chat. Without a terminal it stops after setup:

**New to Windows terminals? Start with [your first run on Windows, step by step](docs/FIRST_RUN_WINDOWS.md).** It shows what you should see after each step, how to chat, how to stop, and the fixes for the usual snags.

### Which terminal am I in? (Windows)

Windows has two text windows that look alike. Check the start of the line before you type anything:

| The line starts with | You are in | Launch with | Activate the environment with |
|---|---|---|---|
| `PS C:\Users\you>` | PowerShell | `.\run.bat` | `.\venv\Scripts\Activate.ps1` |
| `C:\Users\you>` (no `PS`) | Command Prompt | `run.bat` | `venv\Scripts\activate.bat` |

PowerShell needs the `.\` to run a program from the current folder; Command Prompt does not. A `.ps1` file only works in PowerShell. You only need to activate the environment when you run Python files by hand, because the launcher does it for you.

### Windows, Command Prompt:
```cmd
cd /d %USERPROFILE%
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
run.bat
```

### Windows, PowerShell:
```powershell
cd $HOME
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
.\run.bat
```

One friendly heads-up: use a normal terminal for this, not an Admin one, and clone into your own folder (your home folder is perfect). Cloning into a Windows system folder like System32 or Program Files cannot work, so Homeport now spots that early and points you here instead of failing halfway.

**Updating, and uninstalling.** To update, run `git pull` in the homeport folder, then start as usual. If `git pull` gets tangled because the folder was moved or renamed, a fresh clone into a new folder works just as well; your models and your `workspace/` projects are yours to copy across. To uninstall, run `python run.py --uninstall`. It shows you the full list first and asks before it touches anything (add `--yes` to skip the question). Here is the plain version:

- **The setup record:** `run.bat` (and `run.ps1`, `run.sh`) has setup write one line to `setup-record.jsonl` in the data folder for each thing it adds outside the repo: a model it pulled or a `-ctx` copy it made, an npm package, Ollama or Python when it installed them, a settings file it created or changed, and `~/.claude-local`. Uninstall reads that list, so it takes away exactly what setup added and nothing that was there before.
- **Goes:** the venv, `.env`, logs, the caches, the `__pycache__` folders in the repo, and Homeport's own files in its data folder, including `agent-state/`, where the coding agent keeps its session files. In the default `~/.homeport` (or `~/.antigravity-local`) folder, the `personas/` and `cache/` folders go too, and the folder itself goes once it is empty. From the setup record: those models (`ollama rm`), npm packages (`npm uninstall -g`), Ollama itself (`winget uninstall`), the settings files (put back from their backups, or removed when Homeport created them) and `~/.claude-local`. It also stops a running Homeport and takes out the Windows Startup entry.
- **The repo folder goes too** when `git status` shows nothing uncommitted or unpushed. With such work, the folder stays and you get the line to remove it. A folder that is not a git clone (a zip download) stays too: Homeport can't tell whether it holds your files, so copy what you need and delete it yourself. `workspace/` stays whenever it holds your files.
- **The models folder:** uninstall also removes the models folder setup made (or found empty), if no other model is left in it; Python and Ollama's `.ollama` folder stay.
- **Stays:** your `workspace/` projects (the setup demo's `index.html` goes if you never changed it), any file or model Homeport did not add, and a custom `HOMEPORT_HOME` folder's `personas/` and `cache/` folders when you created that folder yourself (if Homeport created it during setup, they go with the rest). Python is printed with its `winget uninstall` line, because the uninstall runs on it.
- **On Windows:** the venv, the `__pycache__` folders and the repo folder wait until the uninstall finishes. A background cleaner with no window removes them after this window closes, retrying for up to 60 seconds. Links and junctions are unlinked, never followed. If you ran it from a terminal inside the folder, an empty folder may stay: `cd ..` and remove it.
- **Older installs** (set up before the record) get the old behavior plus one safe extra: a `~/.claude-local` that Homeport marked as its copy goes. No model is removed, because nothing shows which ones Homeport made: `-ctx` copies are listed with their `ollama rm` line, and other models and npm packages are printed as hand-removals. A new install starts an empty record on its first run, so it is never treated as an older one. Two clones on one account share the data folder and its record, so uninstalling one clone removes what setup added for both; the second clone's uninstall then finds no record and says so.

**Two handy settings.** On Windows, the first setup run asks once where to keep Homeport's data and Ollama's models (default: `<clone drive>:\homeport-data`) and sets `HOMEPORT_HOME` for your user with no admin rights. It moves `OLLAMA_MODELS` there too only when that can't hide models you already have: when Ollama isn't installed yet, or is running with no models. Otherwise it says so and leaves your models where they are. Uninstall puts the old values back, and removes that models folder if setup created it (or found it empty) and no other model is left in it. Python and Ollama's own `.ollama` folder stay. You can also set them yourself: `OLLAMA_MODELS` tells Ollama where to keep its models (read only when Ollama starts, so restart Ollama after changing it), and `HOMEPORT_HOME` moves Homeport's own data folder (ledger, settings).
*(Or in PowerShell: `.\run.ps1` or `python run.py`)*

### macOS / Linux:
```bash
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
chmod +x run.sh && ./run.sh
```
*(Or: `python3 run.py`)*

**What to expect:** setup takes a few minutes plus the model download, which is roughly 14 GB for `gpt-oss:20b` (15.5 GB of VRAM or more), or 9 GB or less for the smaller picks, if you have no model yet. The run goes quiet in the middle while packages install. That is normal, so grab a coffee. Setup ends at a `You >` chat prompt. Type `exit` to leave, or carry on with [the guide](ZERO_TO_CODING.md#4-start-coding-interactive-pair-programmer-shell).

**Pick your model (takes one keypress):**

- models move fast, so on a normal terminal the bootstrap shows a short menu before it settles. You see what is already installed (no download), plus a few newer candidates with their download size and whether they fit your GPU.
- In a real terminal you can also move with ↑↓ or j/k and press Enter, or click a row twice.
- Press Enter to keep the current pick, type a number to switch, or type any Ollama tag you like. On a machine with no models at all, Enter offers the pick for your hardware, shown at the top as "recommended for this PC" with its size marked unknown, because we only list sizes we checked. A typed tag is checked against the public Ollama registry first, so a typo cannot start a 20 GB download of nothing.
- The candidate list in `model_wizard.py` carries its check date and says plainly that nobody has run those models through this project's agent loop yet. Treat it as a menu, not a leaderboard.
- Want the hands-off behavior (CI, scripts, piped input)? Add `--yes`. Piped runs skip the menu on their own, and neither ever downloads. Ctrl+C at the menu cancels and downloads nothing, and a model you download becomes the saved pick for the next run.
- Not an Ollama person? The launcher also works with LM Studio, llama.cpp and vLLM, see [Use another server](#use-another-server-lm-studio-llamacpp-vllm). Want a model that is not in Ollama's library? See [Models from Hugging Face](#models-from-hugging-face). You can also name the model up front, as `python run.py <tag>` or `python run.py --model <tag>`: same tag, same thing.

**Nothing downloads without your yes.**

- Before any pull, big or small, you see the tag, the quant, the size, the license and how much disk you will have left, then a `Download? [y/N]` prompt. Only `y` or `yes` downloads; Enter means no.
- `--yes`, piped input and CI never download: they use your best installed model, or exit 1 and print the exact `ollama pull ...` line for you to run yourself. The menu fits models to what is free right now (VRAM and RAM), not what the box has in total, and a pull that would leave less than 10% of your disk free is refused.
- Type `hf.co/user/repo` with no quant and we pick the biggest quant that fits.
- Everything the run prints also lands in `logs/run-<date>.log`, and the Ollama server we start listens on `127.0.0.1` only.

**Badges, ranking and the probe.**

- Every model row on the main menu shows one capability word: `edits files`, `chat only`, or `unknown` (never blank). Internal metadata and Hugging Face search results also carry `tools`, `thinking`, `vision`, `embedding`, and `coding` badges.
- For models you already have, Ollama tells us for sure. For Hugging Face models we can only guess from the chat template, so those badges end in a `?` (`tools?`) until a live check passes on your PC.
- Embedding models and picture, video or sound models are listed but never picked for a coding agent, even by `--yes`.
- When more than one installed model can do the job, the pick goes in this order: it fits your PC, it has not failed a probe, it has tools (a confirmed `tools` beats a guessed `tools?`), it is a big model (a known size under 4 GB ranks below any bigger or unknown one), it is installed, it passed a probe, it is newer, and only then does the old name score break a tie.
- A model with no capabilities data (an old Ollama) is treated like a guess, never like "no tools".

**See for yourself with `python run.py --probe [model]`.** It hands the model a throw-away folder with a random marker in `seed.md`, two tools (`read_file`, `write_file`), and asks it to copy the marker into `output.md`. A plain-text imitation of a tool call counts as a fail. The result goes into `~/.homeport/ledger.jsonl`, one line per run, newest wins. A model that failed ranks below models you have not tried yet, and it is only a warning: you can still pick it. It also prints how fast the model ran, and says "slow on this PC" under 5 tokens a second. Set `HOMEPORT_HOME` (the older `ANTIGRAVITY_LOCAL_HOME` still works) to keep the ledger and the Hugging Face cache somewhere else.

**You don't have to remember to run it.** Pick an Ollama model this PC has never tried and Homeport runs that same check first. It can take up to 2 minutes (usually well under one), and only happens once per model. It's a heads-up, not a bouncer: fail or pass, your pick stands. Set `AGL_CHECK_ON_PICK=0` to skip it. Two honest limits. It's a quick smoke test, so a pass means "it can call tools", not "it's good at editing" (`qwen2.5:14b-ctx16k` passes it and still managed only 8 of 30 in the longer eval). And if Ollama can't describe the model at that moment, nothing is checked or recorded, so a hiccup never brands a model as broken.

**Searching Hugging Face.** Pick the Hugging Face row and type words instead of a tag (for example `fast coder`) to see the most downloaded GGUF models with their badges. Pick one and it goes through the same quant picker and `Download? [y/N]` gate as a typed tag. Answers are cached for 24 hours, a busy Hub (HTTP 429) is waited out politely, and offline you get one warning line and your installed and curated models. `HF_TOKEN` is used only if it is already in your environment, and is never written anywhere. Picture, video and sound models get their own menu section: on a Mac, Ollama can run `x/z-image-turbo` and `x/flux2-klein` (the 9B Klein is non-commercial); elsewhere we list Hugging Face repos and tell you they need a separate runtime. `--scan-library` also lists models read off ollama.com/library. That page is HTML with no stable markup, so treat it as fragile.

#### What the 1-command bootstrap does automatically:
1. Virtual Environment Setup: Creates isolated `venv`, installs `requirements.txt`, and generates `.env` if missing.
2. Ollama auto-start: Pings `http://127.0.0.1:11434`. If down, launches `ollama serve` in the background. Then Homeport starts, the live page about your model (not with `--monitor`, `--no-monitor` or an OpenAI-compatible server).
3. Model: Hardware & Inventory Inspection: Probes dedicated GPU VRAM (via `nvidia-smi` / Apple Silicon) and System RAM. Checks local Ollama inventory first to reuse existing weights with **zero downloads**. It then shows a short menu of installed and newer candidate models (see "Pick your model" above), or with `--yes` (which never downloads) ranks your installed models (Qwen3, Devstral, gpt-oss, Nanbeige, DeepSeek, Qwen 2.5 Coder, Command-R, Codestral, GLM-4 and friends) and picks the most capable one your hardware can run.
4. Context Window: Reads the window your model really runs with and, on a real terminal, may offer a copy with a larger one. The copy reuses your weights.
5. Autonomous Verification (real terminal only): Asks the local agent to create `workspace/index.html` with its built-in tool calling, then opens the page in your browser (needs about a 16K context window; at 4K or 8K with no larger copy, it replies in text and prints one warning instead).
6. Interactive Shell (real terminal only): Drops you into a `You >` chat where you can ask your local agent to write code or inspect files.

With `--yes`, piped input or CI, setup stops after the five stages and prints a `Ready:` line inside the LEVEL CLEAR box. It never runs the demo or the chat.

The demo in step 5 checks whether the file was actually written. If the agent answers without writing anything, it prints a warning instead of claiming success. The same check runs for one-shot tasks in `code_agent.py`.

If a better model fits your PC, that row says **best fit**. Your current model has an arrow on its row, and Enter keeps it. Keep your current model while an upgrade is on the list, and that upgrade stays hidden for 7 days. `python run.py --check-upgrades` only reports. It lists the better models that fit, with real sizes, and it never pulls anything.

**Reading the model menu.** This sample is what the picker prints for a 16 GB graphics card, 128 GB of memory, and `qwen2.5:14b` as the current model. Your list will differ. Sections are ON THIS PC, WORTH DOWNLOADING, NEWER THAN YOURS (only when the live lookup finds something), and MORE. m, i, and h are extras, not numbers, and so is r (remove old models) when the lookup ran. The current row uses an arrow. There is no legend line and no star. The hardware line names the graphics card and the memory when both were read. If only one was read, only that half is printed.

```
  Your graphics card: 16 GB  ·  memory: 128 GB

  ON THIS PC
  ▸ 1  qwen2.5:14b          9.0 GB   fits GPU     edits files   current
    2  qwen2.5-coder:7b     4.7 GB   fits GPU     chat only

  WORTH DOWNLOADING
    3  gpt-oss:20b         14.0 GB   fits GPU     edits files   best fit
    4  qwen3-coder-next    52.0 GB   mostly CPU   edits files   slow here

  MORE
    m  More downloads (2)    i  Image and video    h  Search Hugging Face

  Sizes and fit are estimates. List checked 2026-11-15; run --probe to test.
  ↑↓ or j/k and Enter, click or tap a row twice, or type 1-4, m, i, h, or any Ollama tag
```

`fits GPU`, `part on CPU`, and `mostly CPU` use Ollama's live `/api/ps` placement when the model is already loaded, and otherwise estimate from the model's size, KV cache for its context window, and your free memory. `edits files` means the model can change files. `chat only` means it can talk, but it cannot touch your files. `unknown` means Homeport has not confirmed whether it can edit files. A row can end with `current`, `best fit`, or `slow here`. If we can't read a model's size, the row skips the fit word instead of guessing. Same model under two names, including a Hugging Face one? One row when Ollama says it is the same file. Two rows, with a note, when it does not.

When setup runs online and you are at the keyboard, it also asks ollama.com and Hugging Face for newer models that fit your PC and lists them under NEWER THAN YOURS. A model you already have counts as older only when a newer one from the same family is installed. Press r to see those, then remove one or all of them; nothing is removed unless you type yes. With `--offline`, or if neither site answers, you get the built-in list and setup carries on. There is no lookup either when you name a model with `--model`, or when you have no models installed yet. The date under the list belongs to the built-in list.

---

### What you see while it sets up

Setup runs five steps: Environment, Server, Model, Context, and Launch. Homeport, a live page about your model, starts right after Server and before Model. Each step is its own frame. The title is 72 columns, `Homeport setup`, with `step N of 5` on the right. LEVEL CLEAR puts `all done` there instead. Under the title is a 75-column rule, then the five names. A check is a finished step. A filled dot is the step you are on. An empty dot is still ahead. The line under the strip says what this step is doing.

```
 ◆ Homeport setup                                            step 2 of 5
 ──────────────────────────────────────────────────────────────────────────
  ✓ Environment   ● Server   ○ Model   ○ Context   ○ Launch
  make sure Ollama is answering
  ✓ Ollama is answering on this PC
```

Step 1 ends with a check and `Python {major}.{minor} venv ready` (the interpreter's major and minor). Step 2 ends with a check and `Ollama is answering on this PC`.

Once Ollama answers, `run.py` also starts [Homeport](docs/HOMEPORT.md), a live page about your local model, and prints one line:

```
Homeport is running at http://127.0.0.1:11436. Type stop there, or run python homeport.py stop, to end it.
```

The page includes **Home Chat**, a family chat with personas, on by default (`AGL_HOME_CHAT=0` in `.env` turns it off after `python homeport.py stop`). It looks back through a long chat for what you ask about, and offers to save lasting facts as notes, only when you say yes ([how that works](docs/HOMEPORT.md#remember-this-notes-homeport-offers-to-save)). The browser opens once per Homeport start, and a second run reuses the same Homeport. `--no-monitor` skips it for one run, and a server that is not Ollama (an OpenAI-compatible one) skips it too. `--monitor` draws the terminal deck in this window until Ctrl+C instead, and skips the model picker. The port is whichever was free, so trust the line over the example.

The model step opens with `Pick the model your coding agent will use`, then the list above. Pick a download and you get the size, how much disk is free, a quant line, and a license line. Then it asks. The question ends in `[y/N]`.

```
  gpt-oss:20b is a 14.0 GB (from Ollama registry) download. You have 212 GB free.
  quant: Q4_K_M
  license: Apache-2.0
  Download it now? [y/N]
```

A non-commercial license still adds `(NON-COMMERCIAL, check before business use)` on that license line.

The context step says the window this model really runs with. It checks the loaded model first, then the model's own `num_ctx`, then `OLLAMA_CONTEXT_LENGTH`, then Ollama's default for your graphics memory. It works out the largest window (8K, 16K, 32K, or 64K) this GPU can hold on top of the weights. It says whether you already have it, whether the model can go no higher, or whether there is no room for 8K. In that last case no larger copy can be made: short chats work, but long tasks will run out of room, and your options are a smaller model at the model step or `/steps <task>` in the chat to split a long task into small steps. When the window is under that target, it asks once. The copy question ends in `[y/N]`.

```
  qwen2.5:14b runs with Ollama's default 4,096 tokens.
  Coding agents want about 16,384 on this GPU.
  Make a 16K copy now? It reuses your weights. No download. [y/N]
```

Say yes and the run makes a copy such as `qwen2.5:14b-ctx16k`. The copy reuses the weights you have, so nothing downloads. The run switches to the copy and saves it in `.env`. It prints no restart command. Say no, or close the input, and nothing changes. It will ask again next start. After the context lines it can ask once, still `[y/N]`, to give VS Code Chat the real window: `Make VS Code Chat plan for the real window? Adds one model entry to your VS Code chat models file. [y/N]`. It asks only when the window was read from the loaded model. Nothing is written without a yes. It never changes your Ollama settings.

When setup finishes, LEVEL CLEAR lists Model, Agent, Context, Log, and Next. Context is there only when a window was read. Next is there only on a run with no terminal. The box does not print `unknown` or `catalog`. It does not print the coding-apps block. `python run.py --coding-apps` still prints that block on its own.

```
 ◆ Homeport setup                                               all done
 ──────────────────────────────────────────────────────────────────────────
  ✓ Environment   ✓ Server   ✓ Model   ✓ Context   ✓ Launch

  LEVEL CLEAR

  Model     qwen2.5:14b  ·  9.0 GB, on this PC
  Agent     built-in shell
  Context   16,384 tokens
  Log       logs/run-2026-11-28.log

  Next      Ready: qwen2.5:14b at http://127.0.0.1:11434. Run python run.py in a terminal to chat.
```

- `--plain`, or `NO_COLOR=1`, makes those screens ASCII. The title mark is `*`. The strip uses `[x]`, `[>]`, and `[ ]`. The current model row uses `>`. The rule and the mid-dot become hyphens.

```
 * Homeport setup                                            step 2 of 5
 --------------------------------------------------------------------------
  [x] Environment   [>] Server   [ ] Model   [ ] Context   [ ] Launch
  make sure Ollama is answering
  [x] Ollama is answering on this PC
```

- A run with no terminal (`--yes`, piped input, or CI) stops after setup. The Next row is the `Ready:` line. The chat and the demo do not start.

## Play the setup as a game

[Play the zero-to-coding game](https://veeresh-bikkaneti.github.io/homeport/game/) on the project site. It is a side-scrolling walkthrough of the same setup, in ten stops in order:

1. **Install Python, Git and Ollama**: install Python, Git and Ollama → check the version → the engine is in
2. **Clone and run the bootstrap**: clone the repo → run.bat spins the wheel → it runs stops 3 to 9, you answer the model menu
3. **Environment**: a private Python folder → .env, if it is missing → the packages
4. **Server**: check :11434 → start Ollama if it is down → the signal is up
5. **Homeport**: a free port → a live page → the terminal prints its address
6. **Model**: a short menu → Enter keeps the pick → it downloads only after y
7. **Context**: read the real window → maybe offer a larger copy → same weights
8. **Launch**: start the built-in shell → or add --agent for another one
9. **One job**: the agent writes workspace/index.html → the file is checked → You > chat
10. **Coding apps**: list the apps → point yours at the same model → Editor chat >

The game ends with the local model saying Hello World.

Each station is guarded by the system it sets up, and clearing it drops that system's tool into a pocket that fills up to POCKET FULL. The game is a documentation walkthrough: it shows the real commands and the real flow, but it does not run Ollama, pull a model, or write a file for you. To actually set up, run the one command above.

The game page lives in the repo at `site/public/game/index.html`. The site build (Vite) copies everything in `site/public/` into the published site, so the game is served at `/game/`. A plain `site/game/` file would not be published, and that is how the page 404'd when it was first added.

---

## Serve it: search UI + API on a free port (local or Docker)

Prefer a browser to a terminal? Both paths below start the same small web app: a memory search page, a JSON API, and your interactive diagrams. The page is called **Memory search** and it is **not chat**: it looks up project notes and never talks to your model. To chat, use the `You >` prompt in your terminal, or the Home Chat panel in Homeport. There is no fixed port. The OS hands out a free one, so it never fights with whatever else is running on your machine.

**Path A: run it locally (bootstrapped, no Docker):**
```bash
python run.py --serve          # prints: Serving on http://127.0.0.1:<free-port>
python run.py --serve --port 9000   # or pick one yourself
```
First run builds its own virtualenv and installs dependencies, so grab a coffee. After that it starts in seconds. It needs no Ollama. Memory search uses the built-in fallback vectors. The web app has no login. It binds to `127.0.0.1` locally, and the Docker image binds to `0.0.0.0` inside the container, so publish the port to `127.0.0.1` only. It indexes memory on startup. One friendly bouncer to know about: the server only answers when you reach it by a loopback name (`127.0.0.1` or `localhost`). Opening it from another machine by its LAN address gets a `403`, on purpose.

**Path B: run the Docker image (nothing installed on your machine):**
```bash
docker build -t homeport .      # works today
docker run -d --rm -p 127.0.0.1::8000 --name ag homeport
docker port ag 8000            # shows the random host port, e.g. 127.0.0.1:54921
```
`127.0.0.1::8000` means "any free host port, reachable only from this machine". Open the printed address in your browser. Locked-down setups work too: a forced user id (`--user 12345:12345`) and a read-only filesystem (`--read-only --tmpfs /app/.memory`, which keeps the search index in memory). `python tests/e2e.py docker` tests both. Want to skip the build? The image is public on GitHub's container registry. Run `docker pull ghcr.io/veeresh-bikkaneti/homeport:latest`, then use `ghcr.io/veeresh-bikkaneti/homeport:latest` in place of `homeport` in the `docker run` command above. (Before the repo rename this published as `ghcr.io/veeresh-bikkaneti/antigravity-local`; if you pulled that, pull again under the new name.)

| URL | What you get |
| :--- | :--- |
| `/` | Search page + diagram links |
| `/api/search?q=hardware+offloading&limit=5` | JSON results (limit 1-20, query up to 500 chars) |
| `/healthz` | `{"status":"ok", ...}` (Docker uses this for its HEALTHCHECK) |
| `/diagrams/system-topology.html` | Interactive architecture diagrams |

**Prove it works (real end-to-end, both paths):**
```bash
python tests/e2e.py local    # fresh copy, own venv, two servers on two free ports
python tests/e2e.py docker   # builds the image, runs two containers on two random host ports
```

### Stop & clean up (teardown)

Everything you start has an off switch, and everything it leaves behind is safe to delete. Nothing here touches your Ollama models.

| What you started | How to stop it | What it leaves behind | Remove that with |
| :--- | :--- | :--- | :--- |
| Local server (`run.py --serve`) | `Ctrl+C` in its terminal | `venv/` and `.memory/` (search index, about 1 MB). Both rebuild themselves next run. | PowerShell: `Remove-Item -Recurse -Force venv, .memory`. macOS/Linux/Git Bash: `rm -rf venv .memory` |
| Docker container | `docker stop ag` (it was started with `--rm`, so it deletes itself) | The image | `docker rmi homeport` |
| `tests/e2e.py local` / `docker` | Nothing, they clean up after themselves | Nothing. Their servers, containers, images and temp folders are removed | n/a |
| Archify global install | n/a | A global `archify` command | `npm uninstall -g archify` |

Forgot the container name? `docker ps` lists running ones, then `docker stop <id>`. Want your disk back from Ollama too? That is up to you, and this repo never does it for you. Run `ollama list`, then `ollama rm <model>`.

## Use your local model from Antigravity or VS Code

Short on time? [docs/coding-apps.md](docs/coding-apps.md) has one section per app, and `python run.py --coding-apps` prints a summary.

Ollama holds the model. Every tool below just knocks on its door at `http://127.0.0.1:11434` (the OpenAI-style address is `http://127.0.0.1:11434/v1`). So the order is always the same: start Ollama, run `ollama list`, and copy the model name exactly as it prints, for example `qwen2.5:14b`. Then pick your editor.

*Agent facts checked on Nov. 14, 2026, editor extension routes on Nov. 4, 2026. These tools rename their settings often. If a label differs from what you see, follow the linked guide.*

### Pick a coding agent

Want something sturdier than the built-in shell? One command sets up a terminal coding agent that already knows about your local model. It installs the agent only if you say yes, adds an Ollama entry to the agent's own config without touching anything else in it, and starts it in your project. Run it from inside your project and the agent works in that folder. Run it from inside homeport, or through `run.sh` or `run.bat` (they always start there), and it works in this repo's `workspace/` folder instead, so a new agent never starts out editing our own files. Aim it anywhere with `--workspace`. `--workspace`, `--agent-config-only` and `--continue-local` also work when you leave out `--agent` and the app is saved as `HOMEPORT_CODING_APP` in `.env`. They are refused only for the shell. Every run prints one line that names the folder the agent will use.

```bash
python run.py --agent pi          # or opencode, or codex (Claude Code has its own section below)
python run.py --agent pi --agent-config-only   # write the config, print the start command, stop
python run.py --agent pi --workspace ~/code/my-project   # work in your project, wherever you ran it from
```

| Agent | What it is | Install (we offer to run it) | One command | License | Best for |
|-------|-----------|------------------------------|-------------|---------|----------|
| `shell` (Enter at the setup question) | This repo's Antigravity SDK shell | Nothing | `python run.py --agent shell` | MIT | Creating new files, zero extra installs |
| `pi` | A minimal agent with four tools (read, write, edit, bash) and a short system prompt | `npm install -g @earendil-works/pi-coding-agent` (needs Node 22.19+) | `python run.py --agent pi` | MIT | Small local models: less prompt to get lost in |
| `opencode` | A fuller agent with MCP, LSP and sub-agents | `npm install -g opencode-ai` | `python run.py --agent opencode` | MIT | More features, and bigger models |
| `codex` | OpenAI's terminal agent, pointed at Ollama with `--oss` | `npm install -g @openai/codex` | `python run.py --agent codex` | Apache-2.0 | Zero config files to manage |

Three things worth knowing before you press Enter:

- **Give it room to think.** All three agents do best with a context window of 64k tokens, and Ollama's default is smaller on most PCs (4k below 24 GB of VRAM, per [Ollama's context-length page](https://docs.ollama.com/context-length)). Setup's CONTEXT stage says the window your model really runs with and the largest one this GPU can hold ([details above](#what-you-see-while-it-sets-up)). To raise it yourself, use the Ollama app's settings or start the server with `OLLAMA_CONTEXT_LENGTH` set to a size that stage says fits ([Ollama's FAQ](https://docs.ollama.com/faq)). We never change your Ollama settings.
- **Your config is safe.** We merge into `~/.pi/agent/` or `~/.config/opencode/opencode.json`, keep every other provider and setting, and save a one-time backup next to a changed file (ending `.bak-antigravity-local`). If a config file is not valid JSON, we stop and tell you which file, rather than guess. Run it twice and the second run changes nothing. `codex` needs no file at all, and it only talks to Ollama on its default port. pi gets its provider and model as launch flags, so we never rewrite your own pi default. If an earlier version of this setup changed your pi default, the `.bak-antigravity-local` file next to `~/.pi/agent/settings.json` holds your old one.
- **We tested the setup, not the magic.** The config writing, the install prompt and the hand-off are covered by offline tests. We have not yet measured how well each agent edits an existing file with your model, which is the weak spot noted below. If you try one, tell us how it went.

Ollama has its own helper too: `ollama launch pi` or `ollama launch opencode` installs and configures them for you ([Ollama's pi guide](https://docs.ollama.com/integrations/pi), [OpenCode guide](https://docs.ollama.com/integrations/opencode)). Our command does the same job but keeps the model you picked in the menu and writes only what it needs to.

### Claude Code with your local model

Ollama speaks a subset of the Anthropic Messages API, so Claude Code can talk to your local model ([Ollama's Claude Code guide](https://docs.ollama.com/integrations/claude-code), [Anthropic compatibility](https://docs.ollama.com/api/anthropic-compatibility)). If you also pay for a Claude subscription, the scary part is not getting it to work. It is getting it to work *everywhere*, so that your normal sessions quietly start talking to a 14B model. Our command is built so that cannot happen.

```bash
python run.py --agent claude                      # start Claude Code on your local model
python run.py --agent claude --copy-user-settings # first run only: copy (never link) your CLAUDE.md, skills, agents, commands
python run.py --agent claude --doctor             # read-only: find anything that reroutes your normal sessions
```

What it does, and just as important what it refuses to do:

- **Everything lives in one child process.** The endpoint, the placeholder token and the model names go into a copy of the environment that only that one `claude` process sees. We never write `~/.claude/`, `~/.claude.json`, VS Code settings, Claude Desktop's config, a shell profile or a Windows user variable, and we never run `setx`.
- **It gets its own config folder.** `CLAUDE_CONFIG_DIR` points at `~/.claude-local`, so `/login`, `/model` and `/config` inside the local session cannot touch your subscription setup. To remove everything this feature ever made, delete `~/.claude-local`.
- **Settings files cannot override it.** We set `CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST=1`, so an `env` block in some settings file cannot swap the endpoint or the login underneath us ([Ollama issue 17990](https://github.com/ollama/ollama/issues/17990) is what that looks like). We also blank `ANTHROPIC_API_KEY` and the Bedrock, Vertex and Foundry switches for that session.
- **It warns before it launches.** If `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_API_KEY` is already set in your terminal or in the `env` block of `~/.claude/settings.json`, we say where (never the value) and that it reroutes or bills every normal Claude Code session, VS Code extension included. We do not edit anything.
- **It plans for the context Ollama really has.** Claude Code assumes 200k tokens for a model it does not know, and would compact far too late. We pass `CLAUDE_CODE_MAX_CONTEXT_TOKENS` from the window the model really runs with when the context step has read one, else from your `OLLAMA_CONTEXT_LENGTH` (65536 if unset) and warn when that variable is unset or smaller, because Ollama's own default is 4096 and the server has to be started with the same number. We tried this live and it matters a lot: on a server left at 4096, Claude Code's prompt and tools got cut off and `qwen2.5:14b` rambled instead of using its tools. Started with `OLLAMA_CONTEXT_LENGTH=65536`, the same model created a file correctly. Two more things to know: `ollama ps` shows the context a model really loaded with (that model's own limit capped our 65536 request at 32768), and the context step reads the same number from the loaded model for you, so `ollama ps` is just a way to double-check it.
- **No bare `claude` command is ever printed.** `--agent-config-only` has nothing to write for Claude Code, so it tells you so instead of printing a command that would use your subscription.

In the banner you will see the one-line promise: this session uses your local model; plain `claude`, VS Code and Claude Desktop still use your subscription.

**Check it yourself.** Inside the session, run `/status`. It should name your local endpoint and model. Open a normal terminal, run plain `claude`, and `/status` should show your subscription. Seeing both is the proof that nothing leaked.

**Prefer not to run `run.py`?** These wrappers set exactly the same variables for one `claude` call and put your old values back afterwards. Replace `YOUR_MODEL_TAG` with your model's name (`ollama list` shows it), or pass it as the first argument, for example `claude-local qwen2.5:14b`. Paste into your profile if you like: the function holds no secret and changes nothing until you call it.

```powershell
# PowerShell
function claude-local {
  param([string]$Model = "YOUR_MODEL_TAG")
  $names = "CLAUDE_CONFIG_DIR","CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST","ANTHROPIC_BASE_URL","ANTHROPIC_AUTH_TOKEN","ANTHROPIC_API_KEY",
           "CLAUDE_CODE_USE_BEDROCK","CLAUDE_CODE_USE_VERTEX","CLAUDE_CODE_USE_FOUNDRY","ANTHROPIC_DEFAULT_OPUS_MODEL",
           "ANTHROPIC_DEFAULT_SONNET_MODEL","ANTHROPIC_DEFAULT_HAIKU_MODEL","CLAUDE_CODE_SUBAGENT_MODEL",
           "CLAUDE_CODE_MAX_CONTEXT_TOKENS","CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"
  $old = @{}; foreach ($n in $names) { $old[$n] = [Environment]::GetEnvironmentVariable($n, "Process") }
  $ctx = if ($env:OLLAMA_CONTEXT_LENGTH) { $env:OLLAMA_CONTEXT_LENGTH } else { "65536" }
  try {
    $dir = Join-Path $HOME ".claude-local"; New-Item -ItemType Directory -Force $dir | Out-Null
    $env:CLAUDE_CONFIG_DIR = $dir
    $env:CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST = "1"
    $env:ANTHROPIC_BASE_URL = "http://127.0.0.1:11434"
    $env:ANTHROPIC_AUTH_TOKEN = "ollama"
    $env:ANTHROPIC_API_KEY = ""; $env:CLAUDE_CODE_USE_BEDROCK = ""; $env:CLAUDE_CODE_USE_VERTEX = ""; $env:CLAUDE_CODE_USE_FOUNDRY = ""
    $env:ANTHROPIC_DEFAULT_OPUS_MODEL = $Model; $env:ANTHROPIC_DEFAULT_SONNET_MODEL = $Model
    $env:ANTHROPIC_DEFAULT_HAIKU_MODEL = $Model; $env:CLAUDE_CODE_SUBAGENT_MODEL = $Model
    $env:CLAUDE_CODE_MAX_CONTEXT_TOKENS = $ctx
    $env:CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC = "1"
    claude --model $Model @args
  } finally {
    foreach ($n in $names) { [Environment]::SetEnvironmentVariable($n, $old[$n], "Process") }
  }
}
```

```bash
# bash / zsh
claude-local() {
  local model="${1:-YOUR_MODEL_TAG}"; [ $# -gt 0 ] && shift
  ( # a subshell: every export below dies with it, so nothing needs restoring
    export CLAUDE_CONFIG_DIR="$HOME/.claude-local"; mkdir -p "$CLAUDE_CONFIG_DIR"
    export CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST=1
    export ANTHROPIC_BASE_URL="http://127.0.0.1:11434" ANTHROPIC_AUTH_TOKEN=ollama
    export ANTHROPIC_API_KEY="" CLAUDE_CODE_USE_BEDROCK="" CLAUDE_CODE_USE_VERTEX="" CLAUDE_CODE_USE_FOUNDRY=""
    export ANTHROPIC_DEFAULT_OPUS_MODEL="$model" ANTHROPIC_DEFAULT_SONNET_MODEL="$model"
    export ANTHROPIC_DEFAULT_HAIKU_MODEL="$model" CLAUDE_CODE_SUBAGENT_MODEL="$model"
    export CLAUDE_CODE_MAX_CONTEXT_TOKENS="${OLLAMA_CONTEXT_LENGTH:-65536}"
    export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
    claude --model "$model" "$@"
  )
}
```

**Known gaps, so nobody is surprised.** Ollama does not support `tool_choice`, prompt caching, token counting or Anthropic's hosted web search, and token counts are approximate. Small local models also fail Claude Code's tool use more often than you would like: it sends a big system prompt and many tool definitions, and our own tests found existing-file edits unreliable with `qwen2.5:14b`. So think of this route as a good fit for private, offline or cheap work, and keep the subscription for the hard jobs. We tested the environment building, the warnings and `--doctor` offline. We have not yet had a long live session with it, so tell us how yours goes.

**Ollama's own helper** is `ollama launch claude`. It also sets variables for the child only, but it does not move the config folder, and it remembers your last model in `~/.ollama/config.json`. `ollama launch claude-desktop` flips the whole Claude Desktop app into third-party mode until you run it again with `--restore`, and in Ollama's current code that launch works only on macOS. We never touch Desktop or VS Code. Run our launcher in VS Code's built-in terminal instead.

**If it already broke.** Your normal Claude Code is talking to a local model, or complaining about a login? No reinstall needed. Almost always some setting from an earlier experiment is still hanging around. Do this on Windows, in order:

1. Run `python run.py --agent claude --doctor`. It lists every spot below that is affected, with the exact line to remove, and changes nothing.
2. User and machine environment variables: remove any `ANTHROPIC_*`, `CLAUDE_CODE_USE_*`, `CLAUDE_CODE_OAUTH_TOKEN` or `CLAUDE_CONFIG_DIR` you did not mean to keep. PowerShell: `[Environment]::SetEnvironmentVariable('ANTHROPIC_BASE_URL', $null, 'User')`. Machine scope needs an admin window.
3. `~/.claude/settings.json`, plus `.claude/settings.json` and `.claude/settings.local.json` in your project: delete those keys from the `env` block, and any `apiKeyHelper` or odd `model` line.
4. VS Code user settings: delete `claudeCode.environmentVariables` and `claudeCode.disableLoginPrompt`.
5. `C:\Program Files\ClaudeCode\managed-settings.json`: if the doctor flags it, that is a machine-wide policy file, so ask whoever manages the PC.
6. Claude Desktop stuck in third-party mode? Run `ollama launch claude-desktop --restore`.
7. Open a **new** terminal (old ones keep old variables), run plain `claude`, then `/status`. If it shows your subscription, you are done.

**Hit your limit mid-task.** When the subscription runs out halfway through a job, you do not have to start over. Claude Code keeps a transcript of the session. This writes the useful parts into a `HANDOFF.md` (your first ask, the last few messages, the last to-do list, files touched, the last 10 shell commands, the last assistant message, `git status` and `git diff --stat`) without calling any model:

```bash
python run.py handoff                    # newest transcript for this project
python run.py handoff --session <id>     # or a specific session (or --transcript <file.jsonl>)
python run.py handoff --from-checkpoint  # any coding app: build it from .agl/checkpoint.md instead
python run.py handoff --from-checkpoint --workspace <project>  # or name the project folder that holds it
python run.py handoff --install-hook     # opt in: write it automatically when a rate limit hits or before a compaction
python run.py --agent pi --continue-local   # start a local agent on the task (pi, opencode, codex or claude, or the app saved in .env)
```

`--from-checkpoint` reads the checkpoint from the folder your coding app worked in: `workspace/` when you run it inside homeport, otherwise the nearest folder from where you are up to the git root that has `.agl/checkpoint.md`, and it writes `HANDOFF.md` next to that `.agl` folder. `--install-hook` shows you the exact change, asks `[y/N]`, and edits only this project's `.claude/settings.local.json` (with a one-time backup). It never touches your user settings. `--continue-local` starts the agent with a prompt that says "Read <path> and AGENTS.md, then continue the task. Check git state before editing. Update <path> before you stop." The path is the full path of the `HANDOFF.md` it found, looking in your project folder and then each folder above it up to the git root. If there is no `HANDOFF.md` there, it prints one line saying so and starts the agent without the prompt. `HANDOFF.md` can contain command output and secrets from the transcript, so after writing it we check that git ignores it in your project and, if not, add it to `.git/info/exclude` (a local file that is never committed) and tell you. We also never overwrite a `HANDOFF.md` we did not write: the old one is saved next to it first. And if your project already *tracks* a `HANDOFF.md` in git, we stop with exit 1 and write nothing, because the notes would be committed. The transcript format is not a public contract, so the reader skips anything it does not recognise. One more thing, flagged experimental: `python run.py --agent claude --resume-from latest` forks an old session into the local model. Whether that works across config folders, and how Ollama treats the old thinking blocks, is unverified, and [Claude Code issue 109452](https://github.com/anthropics/claude-code/issues/109452) reports the model changing after a resume, so check `/status`. Going back to the subscription goes through `HANDOFF.md`, not through that fork.

### Antigravity
- **The Antigravity SDK works with your local model.** Google added local-model support on Sept. 23, 2026. `LocalOpenAIAgentConfig` connects to any OpenAI-compatible server, including Ollama ([Google's announcement](https://developers.googleblog.com/introducing-support-for-local-ai-models-in-the-antigravity-sdk/)). This repo already uses it. `python run.py` and `python code_agent.py` talk to `LOCAL_LLM_BASE_URL` (default `http://127.0.0.1:11434/v1`) and `LOCAL_LLM_MODEL` (default `qwen2.5:14b`). To change the model, set `LOCAL_LLM_MODEL` in `.env` or pass `--model <tag>`; `run.py` takes the same tag as a positional (`python run.py <tag>`), and `--base-url` exists only on `code_agent.py` (run.py reads the server from `.env`).
- **The Antigravity app and its IDE agent panel have no local-model setting.** Google's [plans page](https://antigravity.google/docs/plans) says bring-your-own-key and bring-your-own-endpoint are not supported. If Google changes that, this page is the place to update.
- **The Antigravity CLI (`agy`) and Gemini CLI can reach a local model only through a translator, and that route is experimental.** Both read `GOOGLE_GEMINI_BASE_URL`, but it must point at a Gemini-format endpoint, and Ollama does not speak Gemini. A proxy such as LiteLLM can translate, as long as it has an alias for every Gemini model name the CLI sends (Gemini CLI also needs `--sandbox=false`). Small local models often fail tool calls this way. It is documented for Gemini CLI ([LiteLLM's tutorial](https://docs.litellm.ai/docs/tutorials/litellm_gemini_cli), [one walkthrough](https://dev.to/polar3130/using-gemini-cli-with-a-local-llm-5f5l)). We found nothing that confirms it for `agy`. Here is a sketch, which we have not run:
  ```yaml
  # litellm config.yaml: one entry per Gemini model name your CLI asks for
  model_list:
    - model_name: gemini-2.5-pro
      litellm_params:
        model: ollama_chat/qwen2.5:14b
        api_base: http://127.0.0.1:11434
  ```
  Then `litellm --config config.yaml --port 4000` and `export GOOGLE_GEMINI_BASE_URL=http://localhost:4000`. Treat it as a science project, not a setup.
- **Skip the patches that inject other models into the desktop app.** They edit the app's own files, they break on every update, and we have seen reports of Google cutting off accounts that connected third-party agents to its backend. We do not ship or recommend them.
- **What works today inside Antigravity (or any VS Code-style editor):** open your project, open the built-in terminal, and run `python <path-to>/homeport/run.py --agent pi` (or `opencode`), using the full path to wherever you cloned this repo. `run.py` lives in homeport, not in your project, so a bare `python run.py` would not be found there. The launcher route works too: `./run.sh --agent pi --workspace <your project>` on macOS and Linux, or `run.bat --agent pi --workspace C:\path\to\project` on Windows. No venv activation is needed, because `run.py` sets itself up. The agent edits the files in the folder the terminal is in, so new files show up in the editor as they appear. Prefer the SDK shell? `python code_agent.py --workspace .` still works.

### VS Code
Four ways, easiest first. All of them use the same Ollama on `http://127.0.0.1:11434`.

1. **Our shell in the built-in terminal.** Open Terminal, then New Terminal. Activate the venv and run `python code_agent.py --workspace .`. No extension needed.
2. **The Ollama extension** ([Ollama's guide](https://docs.ollama.com/integrations/vscode)). VS Code's built-in Ollama provider is deprecated, so use this extension instead. Install the extension with the ID `Ollama.ollama`, open Chat, open the model picker at the bottom of the chat box, and choose your model from the **Ollama** section. It needs VS Code 1.127 or newer. For local models, set the context length to at least 64k in Ollama's Settings, then reload the VS Code window. If your model is missing, run **Ollama: Refresh Models** or **Ollama: Diagnose Models** from the Command Palette.
3. **Continue** ([Continue's guide](https://docs.continue.dev/guides/ollama-guide)). Add this model to Continue's `config.yaml`:
   ```yaml
   models:
     - name: Qwen 2.5 14B
       provider: ollama
       model: qwen2.5:14b   # must match `ollama list` exactly
       apiBase: http://127.0.0.1:11434
       roles:
         - chat
         - edit
       capabilities:
         - tool_use
   ```
4. **Cline** ([Cline's guide](https://docs.cline.bot/running-models-locally/ollama)). Open Cline's settings, choose **Ollama** as the provider, set the Base URL to `http://127.0.0.1:11434`, and pick your model from the dropdown. Cline's guide says to turn on **Use Compact Prompt**.
5. **Relay trial for small windows (C2, experimental).** The relay accepts requests up to 32 MB and trims them to fit. If your app sends more than the window Ollama loaded, run `python relay.py --window 8192` (use your real window) and point the app's Ollama address at `http://127.0.0.1:11435`. The relay never refuses a big request; it squeezes it until it fits. Chat requests that are too big keep the instructions, tools, the goal and the latest messages; the oldest middle turns go first, with a note that points to `.agl/checkpoint.md`. If that is still too big (one huge paste, one giant tool result), the middle of the longest texts and tool-call arguments is cut out (start and end stay), with a marker that says how much. Images in older messages are swapped for a short marker first; tool results are cut first and your latest message last, and its images go only if nothing else is left to cut. A tool call keeps its name and id. The relay's log line says what it dropped and what it shortened. It also reports that window in `/api/show`. It listens on 127.0.0.1 only, refuses requests addressed to any other host name, refuses web pages from other sites, forwards only chat, generate, embedding and read requests (pull and delete models on Ollama's own port), wants JSON bodies sent as `application/json` (so give `curl -d` a `-H "Content-Type: application/json"`), changes nothing on your machine, and Ctrl+C stops it. If Ollama stops mid-answer, the app sees the reply end early with no error line.

Good to know:
- Agent modes need a model that supports tools. `qwen2.5:14b` does. `gemma2` does not; other Gemma models keep their tools unless Ollama says they have none (see [troubleshooting](#common-gotchas--troubleshooting)).
- **Know the limits of a small local model.** Measured 2026-12-26 and 27 on a 16 GB card, one try per task: `qwen2.5:14b-ctx16k` passed 8 of 30 trials (5 of 21 on existing files) and `gpt-oss:20b-ctx16k` passed 20 of 30 (12 of 21). On multi-file tasks `gpt-oss:20b-ctx16k` passed only 3 of 12, or 4 of 12 with `/steps`, still under half. Many of the failed `/steps` runs in later tries died on an Ollama error: it could not read the model's tool call. `qwen2.5-coder:14b` made no tool call in 30 of 30. So `git diff` before you trust it. With 15.5 GB of VRAM or more, Homeport now suggests `gpt-oss:20b`. Details: [docs/EVALS.md](docs/EVALS.md).

   When the model sends a tool call that Ollama can't read, or that can't be run (a missing argument, a tool that doesn't exist), normal chat starts a fresh agent and tries again, showing "The model sent a tool call Ollama couldn't read. Trying again (1 of 4)." The fresh agent doesn't remember the earlier turns of your chat, but it is told which files the task has changed so far. Four retries in a row that change no file are the limit. A try that changed a file doesn't count, up to five retries in all. After that you get one line saying the model kept sending tool calls Ollama couldn't read, which files were kept, and how to continue. `AGL_TOOLCALL_RECOVER=0` turns retrying off. `/steps` doesn't retry unless you set `AGL_TOOLCALL_RECOVER=1`.

   A message that names no file or code name, such as "make it faster", changes no files in that turn: the agent reads, then says what it assumes or asks. Your next message is checked the same way, so name the file or function you want changed.
- When you run `code_agent.py --workspace .`, the agent can change any file in that folder. Commit first. Then `git status` and `git diff` show what it did, and `git restore .` reverts its edits to existing files. New files stay until you delete them. Check `git diff` before you trust a "Task completed" line, because that line only means a file changed.
- We tested the terminal route and the endpoints above on Windows. The extension routes come from their official guides, and we have not run them in VS Code ourselves.

---

## Use your model in a coding app

Step-by-step for VS Code, Continue, terminal agents, Antigravity and Gemini CLI: [docs/coding-apps.md](docs/coding-apps.md).

Your pick is saved as `LOCAL_LLM_MODEL` in `.env`, so every coding app below uses the same model. Change the pick there, and the next launch follows.

Apps forget things when the window fills up or when you switch models. So stage 4 can also offer one shared file, `.agl/checkpoint.md`, in your project. It holds the plan, what is done, what is next, and the files you touched. Your coding app reads it first and updates it before it stops. Say y and we add a short pointer to your instruction files too (AGENTS.md, and CLAUDE.md or Copilot's file when they exist). We back up each file first, and we add `.agl/` to your `.gitignore` in the same step. Say n, or just press Enter, and nothing is written. `HANDOFF.md` stays as it is. Details: [docs/coding-apps.md](docs/coding-apps.md#shared-checkpoint-file).

The first `run.bat` (or `run.ps1`, `run.sh`) run asks which coding app to set up: Homeport's own shell, pi, opencode, codex or Claude Code. Your answer is saved as `HOMEPORT_CODING_APP` in `.env`, and later runs go straight to that app. Delete the line to be asked again. An app installed this way goes into the setup record, so `run.bat --uninstall` removes it and puts its config file back.

There are two ways in. Pick the one that feels friendlier.

**Option 1: our launcher.** Run one of these, and it writes that app's config for your model and starts the app in your project:

```bash
python run.py --agent pi
python run.py --agent opencode
python run.py --agent codex
python run.py --agent claude
```

It asks before it installs anything. The details for each route are in [Pick a coding agent](#pick-a-coding-agent) and [Claude Code with your local model](#claude-code-with-your-local-model), so we are not repeating them here.

**Option 2: Ollama's launcher.** Ollama can set up coding apps too. This time the model comes from `--model`, not from `.env`:

```bash
ollama launch claude --model gpt-oss:20b
```

Add `--config` to set an app up without starting it, for example `ollama launch opencode --config`. Ollama's docs list OpenCode, Claude Code, Codex and Droid as apps it can launch, and they ask for Ollama 0.15 or newer. Run `ollama launch` with no app name to see the full picker.

**The context window rule.** Coding apps do best with a 64k window, but Homeport does not ask for 64k on a card that cannot hold it. Step 4 of 5 of the run says the window your model runs with and the largest one (8K, 16K, 32K or 64K) this GPU can hold on top of the weights. Under about 20 GB of VRAM that is often 16K, and `/steps <task>` splits a long task to fit. With 20 GB or more, 32K or 64K is often in reach. With no GPU there is nothing to measure, so it says the window and makes no offer. It never changes your Ollama settings for you.

## Step mode: `/steps <task>` in the shell

Big task, small model? Type `/steps <task>` and the shell splits it into 2 to 8 steps. You type `y` to accept the plan. If the task itself does not fit the model's window, the full text is saved to `.agl/task.md` in the workspace and planned from chunks that each fit, so nothing is cut silently or refused. Each step runs in a fresh chat, so the model sees only the checkpoint and that one step. Quit any time: the next start offers to resume at the first open step. Optional: type a test command after the plan, and a step passes only when the model says yes and the test exits 0. The test command is kept for that run only and is asked again on resume. A prompt is never cut, even when it is too big. When it is bigger than the window once you add the instructions, the tools, the chat so far and room for the reply, the shell (and `code_agent.py`) says so and asks `Send anyway? [Y/n]`: Enter sends it unchanged, `n` or end of input holds it, and `/steps` turns it into a step-mode task.

## How the tool loop runs (reason, act, observe)

Homeport does not add a custom ReAct or chain-of-thought prompt template. Instead, the `google-antigravity` SDK drives the reason → act → observe loop around each `agent.chat(...)` call:

- **Reason:** The model reads the prompt, tool instructions (`agl/core/tool_prompts.py`), and workspace context. When a thinking model returns a `thinking`, `reasoning`, or `reasoning_content` field (or `<think>` block), the shell shows a short dim `Thinking:` block (hide with `AGL_SHOW_THINKING=0`) and Home Chat folds it under the answer. Thinking is never saved to history or sent back to the model.
- **Act:** The SDK executes file and shell tool calls allowed by `agl/app/agent_policy.py` (which asks `[y/N]` before shell commands unless `AGL_AUTONOMOUS=1`).
- **Observe:** Tool results return to the model inside the same turn until it replies. In the built-in shell this runs through `agl/app/agent.py` (`_run_shell`, `_send_turn`, `_stream_reply`); in `code_agent.py` through `agl/app/agent_code.py` (`chat_loop`, `execute_task`); and in step mode through `agl/app/step_runner.py` (`_plan`, `_attempt`, `_check`).

## Run without a terminal

Picture the release QA: you want the same setup and the same chat questions every time, and nobody at the keyboard. Four flags let a plain text file do the typing. We'll go one at a time.

**The rules every file follows.** One line is one thing typed. The file must be plain UTF-8 text, at most 1 MB and 2,000 lines. A missing, binary or oversize file is refused before anything runs: one plain message on stderr, exit code 2. Nothing is typed from a file that was never checked. The path comes only from the command line, never from anywhere else.

**`--answers FILE`: answer the setup questions.** Each question setup would ask you takes the next line of the file, in order.

```
python run.py --answers docs/examples/qa-answers.txt
```

The file has no comments, because every line is an answer. A file for a card that needs no download looks like this (the real one is [docs/examples/qa-answers.txt](docs/examples/qa-answers.txt)):

```
1
shell
n
n
n
```

That is the model (row 1), the coding app (`shell`), then `n` for any `Download it now? [y/N]`, context-window, or VS Code Chat question. Row 1 should be a model that shows `edits files`, because `/steps` needs one that can edit files. Two things to know:

- **A `y` downloads, same as typing it.** `Download it now? [y/N]` with a `y` pulls the model, however big it is. In an unattended file, say `n`.
- **Running out stops the run.** When the file has no line left for a question, the run prints `answers file ran out at: <the question>` and exits with code 3. A missing answer never means yes.

**`--script FILE`: type the chat for you.** Each line is what you would type at the `You >` prompt (and at the questions that `/steps` asks). The end of the file is the end of the chat. Pair it with `--answers`, or run it from a terminal so setup can still ask.

```
python run.py --answers docs/examples/qa-answers.txt --script docs/examples/qa-chat.txt
```

The sample chat ends with `/steps <task>`, `y` to accept the plan, an empty line to skip the test command, then `exit`. Exit codes: 0 when every line ran or an `exit` line ended it. Non-zero when a turn failed (the backend was down, say) or lines were left unread.

Tool-command approvals come from the same file: when the agent asks `Run it? [y/N]`, the next line of the `--script` file is the answer. `y` runs the command, `n` declines it, and a file that has run out declines it, so a script never approves anything it did not spell out.

**`--transcript FILE`: keep a record.** Needs `--script`. Every line the run prints is also written to FILE with a timestamp. Anything that looks like an `HF_TOKEN=` or a `Bearer` token is hidden. Only the path you give is written.

```
python run.py --answers docs/examples/qa-answers.txt --script docs/examples/qa-chat.txt --transcript qa-run.log
```

**`--commands FILE`: drive the deck.** For `python homeport.py --deck` only (without `--deck` it is refused, exit 2). Each line is a deck command, run in order, once. The sample [docs/examples/qa-deck.txt](docs/examples/qa-deck.txt) runs `help`, then `stop` so the deck closes by itself.

```
python homeport.py --deck --plain --commands docs/examples/qa-deck.txt
```

**Two hang traps.** `--yes` cannot be combined with `--answers` or `--script`: `--yes` skips the questions and these flags answer them, so the run is refused with exit 2. And a deck keeps refreshing until a `stop` line or Ctrl+C, so end a `--commands` file with `stop`. When a script runs in CI or from a scheduler, put a timeout around the whole command so a stuck model cannot hold the job forever.

## Web check (optional)

Want a fact checked before you quote it? The shell asks a local SearXNG at `AGL_SEARXNG_URL` first. If that address is unset or SearXNG does not answer, Tavily is used only when `TAVILY_API_KEY` is set. If neither is available, every claim comes back as "Data not available." No model is pulled. Setup notes: [docs/mockups/verifier.md](docs/mockups/verifier.md).

## Table of contents
0. [Serve it: search UI + API on a free port](#serve-it-search-ui--api-on-a-free-port-local-or-docker)
0. [Play the setup as a game](#play-the-setup-as-a-game)
1. [Use your local model from Antigravity or VS Code](#use-your-local-model-from-antigravity-or-vs-code)
2. [Use your model in a coding app](#use-your-model-in-a-coding-app)
2a. [Run without a terminal](#run-without-a-terminal)
2b. [Web check (optional)](#web-check-optional)
3. [Run it with one command](#run-it-with-one-command)
4. [What is Homeport?](#what-is-this)
5. [Prerequisites & model selection](#prerequisites-checklist)
6. [Developer coding agent (`code_agent.py`)](#mode-3-developer-pair-programming-shell-code_agentpy)
7. [3-tier zero-token memory fabric](#3-tier-zero-token-memory-fabric-graphify--llmwiki--sqlite-hybrid)
8. [Architecture & interactive diagrams](#system-architecture--design-diagrams)
9. [1-command Docker clean-room test drive](#1-command-docker-clean-room-test-drive)
10. [Project structure](#project-structure)
11. [Common gotchas & troubleshooting](#common-gotchas--troubleshooting)
12. [Advanced: custom harnesses & backends](#advanced-using-custom-research-harnesses--servers)
13. [Credits, toolchain heritage & specifications](#credits-toolchain-heritage--specifications)
14. [License & contributing](#license--contributing)

---

## What is this?

Google Antigravity is the SDK this repo builds on. It runs an agent loop that reads and writes files in a workspace and calls tools, and it can talk to any OpenAI-compatible server. 

Normally, developer tools configure Antigravity to call cloud Gemini APIs. This repository shows you how to point Antigravity at local models running on your own PC.

- Private by default: Your chats, code and files stay on this PC. The model menu looks up model sizes, upgrades and search results online unless you use `--offline` (or `HOMEPORT_OFFLINE=1`), and a model downloads only when you say yes. If you set up the optional fact check, it sends the claim it checks, unless offline is on. Ollama is a separate program and may contact its own servers; Homeport does not make or control those connections. Setup still downloads Python packages, Ollama, and the model.
- Security lists: Home Chat is checked against the OWASP Top 10:2025 and the OWASP Top 10 for LLM Applications 2025, and the agent against part of the OWASP Top 10 for Agentic Applications 2026. OWASP ASVS is not assessed. The full list, and what each check covers, is in [docs/HOMEPORT.md](docs/HOMEPORT.md#which-security-lists-homeport-is-checked-against).
- Zero Cost: No OpenAI or Google Cloud API subscriptions required.
- Autonomous Tool Calling: The agent can inspect folders, read code, write files, and execute commands locally, under the safety policy you set. The agent asks `[y/N]` before each shell command; Set `AGL_AUTONOMOUS=1` (or pass `--autonomous` to `agent_with_workspace.py`) to run them without asking.

---

## Prerequisites checklist

Before you start, make sure you have:

| Requirement | Minimum | Recommended | Notes |
| :--- | :--- | :--- | :--- |
| **Operating System** | Windows 10/11, macOS, Linux | Any modern 64-bit OS | Native setup tested on Windows 11 only. The Docker image runs on Linux in CI. |
| **Python** | 3.11, 3.12 or 3.13 | 3.12 or 3.13 | Check with `python --version`. |
| **System RAM** | 8 GB (setup runs; small models may give poor chat answers and fail coding tasks) | 16 GB - 32 GB | More RAM allows running larger models. |
| **GPU (Optional)** | None (runs on CPU) | NVIDIA RTX (8GB+) or Apple Silicon | GPU speeds up token generation. |
| **Ollama** | Installed & running | [ollama.com](https://ollama.com/download) | Local LLM inference server. Free disk: about 10 GB for the 14B model. |

Below 8 GB of RAM isn't supported: setup may stop, or the first request may crash (seen once in 7 runs at 4 GB, Dec 2026).

---

## Step-by-step manual setup (optional alternative)

If you prefer to configure each component step-by-step rather than using the 1-command bootstrap (`run.bat` / `run.sh` / `run.py`):

### Step 1: install & verify Ollama
1. Download and install Ollama from [ollama.com/download](https://ollama.com/download).
2. Open a terminal and check that Ollama is responding:
   ```bash
   ollama --version
   ```

### Step 2: check local models & select best for your PC build

> Check what is already installed before downloading anything. If you have a capable agent model, the bootstrap reuses it with no download.

1. Check what models are already on your machine:
   ```bash
   ollama list
   ```
2. **If you already have a capable model installed, skip the download. You are ready to code.**  
   The bootstrap script scans your local inventory and picks the highest-scoring model:
   - **`nanbeige`** (e.g., `hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m`, a small GGUF that Ollama pulls from Hugging Face; the Nanbeige tags are not on Ollama's own library): Multi-step agentic search and sequential tool calling.
   - **`deepseek-coder-v2` / `deepseek-r1`** (e.g., `deepseek-coder-v2:16b`, `deepseek-r1:14b`): Code generation, fill-in-the-middle, and algorithmic problem solving.
   - **`qwen2.5-coder` / `qwen2.5`** (e.g., `qwen2.5-coder:14b`, `qwen2.5:14b`, `qwen2.5-coder:32b`): Open-weights coding model with native OpenAI function calling.
   - **`command-r`** (e.g., `command-r:35b`): Cohere's model built for multi-step tool execution and structured outputs.
   - **`codestral`** (e.g., `codestral:22b`): Mistral's coding model with a 32k context window.
   - **`glm4`** (e.g., `glm4:9b`): Good tool use, function calling, and multilingual reasoning.
   - **`llama3.3` / `llama3.1`** (e.g., `llama3.3:70b`, `llama3.1:8b`): General-purpose models.
   - **`gemma2`** (e.g., `gemma2:27b`, `gemma2:9b`): Dense reasoning and fast streaming (tools disabled).

3. Only if you have no models installed, pick the model that matches your PC build:

| PC Build Tier | Hardware Specs | Recommended models | Pull Command |
| :--- | :--- | :--- | :--- |
| **16 GB card or bigger** | 15.5 GB or more VRAM | **`gpt-oss:20b`** *(about 14 GB; measured, see [docs/EVALS.md](docs/EVALS.md))* | `ollama pull gpt-oss:20b` |
| **High-End Workstation** | 15 GB VRAM (under 15.5), or 8 GB VRAM with 32 GB RAM | **`qwen2.5-coder:14b`** *(about 9 GB; no tool call in 30 of 30 trials here)*<br/>**`deepseek-coder-v2:16b`** *(Deep code synthesis)*<br/>**`command-r:35b`** *(Layer offload to RAM)* | `ollama pull qwen2.5-coder:14b` |
| **Mid-Tier PC** | 8 GB or more VRAM, or 16 GB or more RAM | **`qwen2.5-coder:7b`** *(not measured here; `qwen2.5-coder:14b` made no tool calls)*<br/>**`hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m`** *(2.4 GB, from Hugging Face)*<br/>**`deepseek-coder:6.7b`**<br/>**`glm4:9b`** | `ollama pull qwen2.5-coder:7b` |
| **Entry / CPU Only** | Anything smaller | **`llama3.2:3b`**<br/>**`qwen2.5:3b`** | `ollama pull llama3.2:3b` |

> **Honest note on the Entry tier.** With no graphics card and 8 GB of RAM, setup runs, but the small model may give poor chat answers and fail coding tasks. Tested in a Hyper-V VM, Dec 2026 (4 cores, 8 GB, `llama3.2:3b`): `--probe` failed at 6.4 tok/s. Details: [Low-spec PCs: what to expect](docs/FIRST_RUN_WINDOWS.md#low-spec-pcs-what-to-expect).

### Step 3: clone the repository & 1-command setup

```bash
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
```

#### Option A: 1-click automated setup (recommended)
- Windows:
  ```cmd
  setup.bat
  ```
- macOS / Linux:
  ```bash
  chmod +x setup.sh && ./setup.sh
  ```
*(This automatically creates a virtual environment, installs dependencies from `requirements.txt`, and generates your `.env` file.)*

#### Option B: manual setup
```bash
# 1. Create a virtual environment
#    Windows:
python -m venv venv
#    macOS / Linux (many have no plain 'python'), use this line instead:
# python3 -m venv venv
```

**Activate your virtual environment:**
- Windows PowerShell:
  ```powershell
  # If PowerShell blocks scripts, run this first:
  Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
  .\venv\Scripts\Activate.ps1
  ```
- Windows Command Prompt: `venv\Scripts\activate.bat`
- Git Bash on Windows: `source venv/Scripts/activate`
- macOS / Linux:
  ```bash
  source venv/bin/activate
  ```

### Step 4: install dependencies
```bash
pip install -r requirements.txt
```

### Step 5: configure your environment (optional)
Copy the example environment configuration:
- Windows PowerShell:
  ```powershell
  Copy-Item .env.example .env
  ```
- macOS / Linux:
  ```bash
  cp .env.example .env
  ```
*The `.env` points to `http://127.0.0.1:11434/v1`. `python run.py` writes the model you chose into that file, and the scripts read it from the `.env` next to them. If no model is set and you pass none, a script prints `No model chosen yet. Run python run.py first, or pass --model.` and exits with code 2.*

### Step 6: test your agent!

#### Test 1: live token streaming (`test_local.py`)
Verify your local connection to Ollama and watch tokens stream live to your console:
```bash
python test_local.py
```

#### Test 2: autonomous workspace agent (`agent_with_workspace.py`)
Watch the Homeport agent inspect its workspace, invoke its built-in `write_to_file` tool, and write a dark-mode `index.html` to disk:
```bash
python agent_with_workspace.py
```
When it finishes, open the generated file at `workspace/index.html`. If you see a warning that the agent did not create it, run the command again. Small local models sometimes answer without writing anything.

#### Mode 3: developer pair-programming shell (`code_agent.py`)
Pair program with your local agent, or hand it a one-shot task:
```bash
# 1. Interactive pair-programming shell in ./workspace:
python code_agent.py --workspace ./workspace

# 2. One-shot autonomous coding task:
python code_agent.py --workspace ./workspace --task "Create a Python CLI calculator with unit tests"

# 3. Use a specific model (e.g., Nanbeige or Qwen):
python code_agent.py --model qwen2.5-coder:7b
```

---

## Project structure

```
homeport/
├── run.py                    # ⚡ 1-Command Plug & Play auto-bootstrap orchestrator
├── run.bat                   # 1-Click launcher for Windows
├── run.sh                    # 1-Command launcher for macOS & Linux
├── run.ps1                   # 1-Command launcher for PowerShell
├── setup.bat                 # Standalone venv setup for Windows
├── setup.sh                  # Standalone venv setup for macOS & Linux
├── .env.example              # Template environment variables (server URL, model, paths)
├── requirements.txt          # Minimal Python dependencies (google-antigravity, python-dotenv)
├── LICENSE                   # Open-source MIT License
├── README.md                 # Complete beginner & developer documentation
├── ZERO_TO_CODING.md         # 📖 E2E Master Guide: From Zero to Coding Real Apps
├── test_local.py             # Script 1: Tests local connection & real-time token streaming
├── agent_with_workspace.py   # Script 2: Autonomous agent with file creation tools
├── code_agent.py             # Script 3: Interactive developer coding shell & pair-programmer
├── memory.py                 # Tier 3 memory engine: SQLite FTS5 + vector search
├── model_wizard.py           # The pick-your-model menu used by run.py (installed + newer candidates)
├── agent_setup.py            # One-step setup for pi / OpenCode / Codex (python run.py --agent pi)
├── serve.py                  # Web UI + JSON API on a free port (python run.py --serve)
├── Dockerfile                # Image for the Docker path (non-root, HEALTHCHECK)
├── tests/                    # Regression tests (stdlib unittest) + tests/e2e.py (local & docker); no test reaches the internet or your data folder (tests/no_internet.py, tests/data_home.py)
├── site/                     # GitHub Pages front page (Vite, Three.js). Dev: cd site && npm install && npm run dev
│   ├── public/game/index.html # Zero-to-coding side-scroller game, served at /game/
│   └── src/                   # Front-page drawing (scene.js) and styles
└── workspace/                # Sandboxed folder where the agent creates/edits files
    ├── .gitkeep              # Keeps directory tracked in git
    └── index.html            # Artifact generated automatically by the agent
```

---

## System architecture & design diagrams

Homeport runs the Google Antigravity SDK's agent loop on your machine and sends model calls to a local inference server, so nothing goes to the cloud.

### 1. System topology architecture

The diagram below shows how the launcher scripts, the Google Antigravity SDK, Ollama, and GPU/RAM offloading connect:

```mermaid
graph TB
    subgraph Host["Local host machine (inference stays local)"]
        subgraph ClientLayer["Client & Orchestration Layer"]
            CLI["CLI Launchers<br/>(run.bat / run.sh / run.ps1)"]
            Bootstrap["Bootstrap Engine<br/>(run.py)"]
            CodeAgent["Developer Agent Shell<br/>(code_agent.py)"]
        end

        subgraph SDKLayer["Google Antigravity SDK Runtime Core"]
            Agent["Agent Runtime Loop<br/>(google.antigravity.Agent)"]
            Router["LocalOpenAI Router<br/>(LocalOpenAIConnectionStrategy)"]
            Policy["Safety Policy<br/>(asks before shell commands)"]
            Harness["Workspace Harness<br/>(write_to_file, edit_file, read_file)"]
        end

        subgraph LocalInference["Local Inference & Hardware Offload Layer"]
            Ollama["Ollama REST Daemon<br/>(http://127.0.0.1:11434/v1)"]
            ModelWeights["Local Model Weights<br/>(Nanbeige / DeepSeek / Qwen / Codestral)"]
            GPU["GPU VRAM<br/>(example: 16 GB card)"]
            RAM["Host system RAM<br/>(layer offload)"]
        end

        subgraph Sandbox["Workspace Storage Boundary"]
            Workspace["./workspace/*<br/>(Isolated Code & Artifacts)"]
            Memory["CONTEXT_MEMORY.md<br/>(local agent notes, not in git)"]
        end
    end

    CLI -->|1-click launch| Bootstrap
    CLI -.->|interactive REPL| CodeAgent
    Bootstrap -->|provisions & starts| Agent
    CodeAgent -->|dispatches tasks| Agent

    Agent -->|routes LLM queries| Router
    Router -->|HTTP SSE :11434| Ollama
    Ollama -->|loads active weights| ModelWeights

    ModelWeights -->|"weights fit in VRAM"| GPU
    ModelWeights -.->|"layers spill to RAM"| RAM

    Agent -->|permission check| Policy
    Policy -->|authorizes file I/O| Harness
    Harness -->|reads & writes| Workspace

    classDef host fill:#0f172a,stroke:#334155,stroke-width:2px,color:#f8fafc;
    classDef client fill:#1e293b,stroke:#38bdf8,stroke-width:1px,color:#e0f2fe;
    classDef sdk fill:#1e1b4b,stroke:#818cf8,stroke-width:1px,color:#e0e7ff;
    classDef inf fill:#064e3b,stroke:#34d399,stroke-width:1px,color:#d1fae5;
    classDef store fill:#312e81,stroke:#a78bfa,stroke-width:1px,color:#ede9fe;

    class Host host;
    class CLI,Bootstrap,CodeAgent client;
    class Agent,Router,Policy,Harness sdk;
    class Ollama,ModelWeights,GPU,RAM inf;
    class Workspace,Memory store;
```

---

### 2. Autonomous tool calling execution sequence

This sequence diagram shows the loop the agent runs when a task needs workspace changes:

```mermaid
sequenceDiagram
    autonumber
    actor Developer as Developer / CLI
    participant Agent as Antigravity Agent Runtime
    participant Strategy as LocalOpenAI Router
    participant Ollama as Ollama Daemon (:11434)
    participant Policy as Security Policy
    participant Harness as Workspace Harness
    participant Disk as Workspace Filesystem

    Developer->>Agent: task: "Generate landing page in index.html"
    Note over Agent: Compiles prompt, system instruction,<br/>and available tool schemas
    Agent->>Strategy: stream_chat(messages, tools=[write_to_file, edit_file])
    Strategy->>Ollama: POST /v1/chat/completions (OpenAI compatible SSE)
    
    activate Ollama
    Note over Ollama: Model infers task requirements<br/>and triggers tool call
    Ollama-->>Strategy: Yield tool_call: write_to_file(TargetFile="index.html", CodeContent="...")
    deactivate Ollama

    Strategy-->>Agent: Dispatched tool invocation
    
    activate Agent
    Agent->>Policy: Intercept tool call: check write_to_file
    activate Policy
    Policy-->>Agent: file write allowed in the workspace (shell commands ask you first)
    deactivate Policy

    Agent->>Harness: invoke write_to_file("index.html", content, Overwrite=True)
    activate Harness
    Harness->>Disk: Write ./workspace/index.html
    Disk-->>Harness: file written
    Harness-->>Agent: Observation: "File index.html created successfully"
    deactivate Harness

    Note over Agent: Evaluates result; determines task is complete
    Agent-->>Developer: "Task complete. Generated modern landing page at workspace/index.html"
    deactivate Agent
```

---

### 3. Hardware-aware model selection & zero-download pipeline

```mermaid
flowchart LR
    Start["Launch run.bat / run.sh"] --> DetectHW["Detect PC Build<br/>(GPU, VRAM, System RAM)"]
    DetectHW --> ScanInventory["Scan Local Inventory<br/>(/api/tags & 'ollama list')"]
    
    ScanInventory --> AnyInstalled{"Models exist on machine?"}
    
    AnyInstalled -- Yes --> ScoreInstalled["Score local models:<br/>family base (Nanbeige 92 ... LLaMA 3.x 74)<br/>+ 0.3 per billion parameters<br/>+ coder and tool keywords<br/>ranked uncapped<br/>(VRAM 15.5 GB+: an installed gpt-oss:20b goes first)"]
    
    ScoreInstalled --> ZeroDownload["🏆 Zero-Download Fast Path<br/>Adopt highest-capability local model<br/>(0s delay, 0 GB downloaded)"]
    
    AnyInstalled -- No --> CheckTier{"Evaluate PC Build"}
    CheckTier -- VRAM 15.5 GB+ --> PullLarge["Pull gpt-oss:20b"]
    CheckTier -- Workstation (VRAM 15 GB+ or 8 GB+ with 32 GB RAM) --> PullWorkstation["Pull qwen2.5-coder:14b<br/>(no tool call in 30 of 30 trials here)"]
    CheckTier -- Mid-tier (VRAM 8 GB+ or RAM 16 GB+) --> PullMid["Pull qwen2.5-coder:7b<br/>(not measured here)"]
    CheckTier -- Otherwise --> PullEntry["Pull llama3.2:3b (may not manage coding tasks)"]
    
    PullLarge --> Bind["Bind to LocalOpenAIConnectionStrategy"]
    PullWorkstation --> Bind["Bind to LocalOpenAIConnectionStrategy"]
    PullMid --> Bind
    PullEntry --> Bind
    ZeroDownload --> Bind
    Bind --> Ready(["Launch Interactive Agent"])

    classDef proc fill:#1e293b,stroke:#38bdf8,stroke-width:1px,color:#e0f2fe;
    classDef branch fill:#312e81,stroke:#818cf8,stroke-width:1px,color:#e0e7ff;
    classDef fast fill:#064e3b,stroke:#34d399,stroke-width:1px,color:#d1fae5;
    classDef start fill:#111827,stroke:#9ca3af,stroke-width:1px,color:#f3f4f6;

    class Start,Ready start;
    class DetectHW,ScanInventory,ScoreInstalled,PullWorkstation,PullMid,PullEntry,Bind proc;
    class AnyInstalled,CheckTier branch;
    class ZeroDownload fast;
```

---

### 4. Interactive visualizations & Archify integration

This repository uses [**Archify** (`tt-a1i/archify`)](https://github.com/tt-a1i/archify). Archify compiles structured JSON intermediate representations (IR) into standalone, interactive HTML files with dark/light themes, pan/zoom, and live trace motion:

| Diagram | Type | Scope | Standalone Interactive Link |
|---|---|---|---|
| **System Topology & Architecture** | `architecture` | Host boundary, Antigravity SDK decoupling, GPU VRAM vs. RAM offload | [**system-topology.html**](docs/diagrams/system-topology.html) |
| **1-Command Bootstrap Lifecycle** | `workflow` | Automated hardware audit, venv provisioning, Ollama auto-spawn, REPL | [**bootstrap-workflow.html**](docs/diagrams/bootstrap-workflow.html) |
| **Autonomous Tool Calling Sequence** | `sequence` | Multi-turn loop: Developer $\to$ Agent $\to$ Router $\to$ Ollama $\to$ Policy $\to$ Workspace Disk | [**agent-tool-execution.html**](docs/diagrams/agent-tool-execution.html) |
| **Model Pre-Check & Capability Pipeline** | `workflow` | Zero-download inventory pre-flight (`/api/tags`) and scoring hierarchy | [**model-pipeline-workflow.html**](docs/diagrams/model-pipeline-workflow.html) |

---

### How to view & serve interactive Archify diagrams

There are three ways to preview the diagrams:

#### Option 1: live interactive preview via Archify CLI (recommended)
Archify is installed globally as a CLI. Running `archify preview` starts a local live-reload server and opens your browser:

```bash
# 1. Preview System Topology & Component Architecture:
archify preview architecture docs/diagrams/system-topology.architecture.json

# 2. Preview 1-Command Plug & Play Bootstrap Lifecycle:
archify preview workflow docs/diagrams/bootstrap-workflow.workflow.json

# 3. Preview Autonomous Tool-Calling Execution Loop:
archify preview sequence docs/diagrams/agent-tool-execution.sequence.json

# 4. Preview Model Inventory & Capability Selection Pipeline:
archify preview workflow docs/diagrams/model-pipeline-workflow.workflow.json
```

#### Option 2: instant browser open (zero server / zero dependencies)
Archify compiles each diagram into a self-contained HTML file (the CSS, SVG, themes, and motion engine are all inside it), so you can open any diagram in your browser with no server running:

* **Windows PowerShell**:
  ```powershell
  Start-Process "docs\diagrams\system-topology.html"
  ```
* **Windows CMD**:
  ```cmd
  start docs\diagrams\system-topology.html
  ```
* **macOS**:
  ```bash
  open docs/diagrams/system-topology.html
  ```
* **Linux**:
  ```bash
  xdg-open docs/diagrams/system-topology.html
  ```
*(Or double-click any `.html` file inside [`docs/diagrams/`](docs/diagrams/) in File Explorer / Finder).*

#### Option 3: local Python HTTP web server
To serve all diagrams on a local port:
```bash
python -m http.server 8080 --directory docs/diagrams
```
Navigate to: [http://localhost:8080/system-topology.html](http://localhost:8080/system-topology.html)

#### Archify CLI quick reference
```bash
# Verify Archify installation & system health:
archify doctor

# Validate diagram JSON syntax and layout clearance:
archify validate architecture docs/diagrams/system-topology.architecture.json

# Compile/render JSON into standalone HTML:
archify render architecture docs/diagrams/system-topology.architecture.json docs/diagrams/system-topology.html
```

---

## 3-tier zero-token memory fabric: Graphify + LLMWiki + SQLite hybrid

Local coding agents (such as Qwen 2.5 14B) paired with cloud IDE sessions (Antigravity Gemini/Claude) need to keep context across sessions without filling the prompt context window.

### Why not a standalone vector DB (Milvus, Qdrant, Chroma)?
- 1-Command Plug-and-Play: Standalone vector DBs need Docker daemons, listening ports (6333, 8000, 19530), and C++ dependencies. That breaks our zero-dependency promise.
- Exact Code Matching: Vector embeddings often miss exact identifiers (e.g. `get_hardware_profile` or CLI flags).
- Token Inefficiency: Traditional RAG injects large text chunks into prompts, burning 20,000+ tokens per query.

### The solution: 3-tier memory architecture

```mermaid
flowchart LR
    subgraph T1["Tier 1: Graphify (AST OKF)"]
        G["graphify-out/graph.json<br/>AST Code Hierarchy & Calls"]
    end
    subgraph T2["Tier 2: LLMWiki (.wiki/)"]
        W[".wiki/*.md<br/>Karpathy Topic Knowledge"]
    end
    subgraph T3["Tier 3: Embedded SQLite Hybrid"]
        M[".memory/index.sqlite<br/>FTS5 BM25 + Vector RRF"]
    end

    Q["Agent Query"] -->|Structural code questions| G
    Q -->|Canonical system design| W
    Q -->|Fuzzy concept & history search| M
```

| Tier | Engine & Location | Purpose | Token Cost |
| :--- | :--- | :--- | :--- |
| **Tier 1: Deterministic Code Graph** | [`graphify`](.agents/rules/graphify.md) in `graphify-out/` | Deterministic AST code relationships, call hierarchies, and community clusters. | **0 tokens to build**; about 800 tokens to query (Graphify's own report cites a 31x to 128x reduction; we did not re-measure it). |
| **Tier 2: High-Density LLMWiki** | `.wiki/*.md` (Karpathy-style) | Atomic, curated Markdown concept pages (`architecture.md`, `hardware-matrix.md`, `model-hierarchy.md`). | **About 230 to 700 tokens** per topic page (characters ÷ 4, see `.wiki/index.md`). |
| **Tier 3: Embedded Hybrid Store** | [`memory.py`](memory.py) (`.memory/index.sqlite`) | SQLite FTS5 BM25 exact match + cosine semantic vector fusion with Reciprocal Rank Fusion (RRF). | **~1,200 tokens** per hybrid search (one manual benchmark on one laptop: median 8.10 ms against 1,877.4 ms for reading the whole repo, 5 alternating runs). |

### Memory engine CLI commands

```bash
# 1. Index all repository memory (wiki, docs, context memory, and core code):
python memory.py index

# 2. Hybrid search across indexed memory with BM25 + Vector Fusion:
python memory.py search "how does hardware offloading work with 16GB VRAM"

# 3. View memory database status and chunk breakdown:
python memory.py status

# 4. Read canonical LLMWiki topic pages directly:
python memory.py wiki architecture
python memory.py wiki hardware-matrix

# 5. Dual-Sync: Update Graphify AST graph + SQLite memory store in one shot:
python memory.py sync
```

### Interactive shell memory integration (`code_agent.py`)

In the developer pair-programming shell, use memory commands directly:

```bash
# Launch interactive coding shell:
python code_agent.py

# Or launch with automatic memory context injection enabled:
python code_agent.py --with-memory
```

Graphify is optional and external: you install it yourself, and it is not part of the runtime agent path. `python memory.py sync` runs `graphify update .` only when the `graphify` command is on your PATH, and skips that step otherwise. The committed graph has 8,547 nodes and 13,383 edges.

Inside the interactive shell:
- `/memory <query>` : Searches project memory with BM25 + Vector fusion and displays matching lines.
- `/wiki [topic]`   : Shows the canonical topic pages from `.wiki/`.
- `/files`          : Lists all files currently in the workspace.
- `/clear`          : Resets the conversation with a fresh agent session.

`--with-memory` prepends the top 2 memory excerpts (1,200 characters each) to every prompt.

---

## 1-command Docker clean-room test drive

> Looking to *run* the app in Docker? That is [Serve It](#serve-it-search-ui--api-on-a-free-port-local-or-docker) above. This section covers the older contributor test script (`scripts/docker-test-drive.sh`). CI now uses `python tests/e2e.py docker`.

Want to try everything in a clean, disposable Linux container without touching your host Python? [`scripts/docker-test-drive.sh`](scripts/docker-test-drive.sh) does that in standard Docker Desktop. The script prints what it sees but does not assert, and CI does not run it. CI runs `python tests/e2e.py docker` instead.

```bash
docker run --rm --add-host=host.docker.internal:host-gateway \
  -v "$(pwd):/app" -w /app python:3.11-slim bash scripts/docker-test-drive.sh
```

*(CMD: use `%cd%` instead of `$(pwd)`. PowerShell: use `${PWD}`. Git Bash on Windows: put `MSYS_NO_PATHCONV=1` in front of `docker run`, or Git Bash rewrites `/app` into a Windows path. macOS and Linux: as written. Easiest of all, run `python tests/e2e.py docker`.)*

### What the Docker test drive verifies automatically:
1. Clean-Room Dependency Isolation: Installs `google-antigravity` and `python-dotenv` from scratch in `python:3.11-slim`.
2. Memory Engine Initialization: Checks the SQLite FTS5 database and indexes repository knowledge.
3. Hybrid Retrieval: Runs BM25 + dense semantic vector fusion queries with Reciprocal Rank Fusion (RRF).
4. Canonical LLMWiki Loading: Checks that topic pages load from `.wiki/`.
5. CLI Parsing & Safety Flags: Checks `code_agent.py` CLI arguments and `--with-memory` context clamp.
6. Host Inference Bridge: Tests the container-to-host network bridge (`host.docker.internal:11434`), auto-detecting host Ollama models (`qwen2.5:14b`, `gemma2:27b`).

---

## Common gotchas & troubleshooting

**Saw `[!] Something went wrong`?** The full error is in `logs/errors.log`, inside the Homeport folder. Attach that file and the output of `python run.py --setup-doctor` to your bug report.

Short on VRAM? The LiteRT route (`litert-lm`) needs 24 GB or more of VRAM for models over 16 GB and fails on 16 GB laptop cards. See [.wiki/hardware-matrix.md](.wiki/hardware-matrix.md). The Ollama route in this project is built for 8 to 16 GB machines.

### 1. PowerShell: "Running scripts is disabled on this system"
**Cause**: Windows restricts PowerShell script execution by default.  
**Fix**: In your PowerShell window, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

### 2. "Connection Refused" or cannot connect to localhost:11434
**Cause**: Ollama is not running in the background.  
**Fix**: Open a terminal and run `ollama serve` (or start the Ollama desktop app from your Start Menu/Applications).

### 3. Model error: "model does not support tools"
**Cause**: Some models (such as `gemma2:27b` in Ollama) do not support function calling / tools in their Ollama templates.  
**Fix**: Use a tool-capable model for `agent_with_workspace.py`:
- `qwen2.5:14b` (Recommended)
- `llama3.1:8b` (Fast / Lightweight)  
*Note: You can still use `gemma2:27b` for text generation and reasoning with `test_local.py`.*

### 4. Windows UnicodeEncodeError ('charmap' codec can't encode character)
**Cause**: The Windows terminal defaults to legacy `cp1252` encoding instead of `UTF-8`.  
**Fix**: Our scripts handle this with:
```python
import sys
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
```

---

## Advanced: using custom research harnesses & servers

### Use another server (LM Studio, llama.cpp, vLLM)
You do not need Ollama at all. Anything that speaks the OpenAI API and answers `GET /v1/models` works. Point `LOCAL_LLM_BASE_URL` at it in `.env`:
```bash
# LM Studio local server:
LOCAL_LLM_BASE_URL=http://localhost:1234/v1

# llama.cpp (llama-server):
LOCAL_LLM_BASE_URL=http://localhost:8080/v1

# vLLM or text-generation-webui:
LOCAL_LLM_BASE_URL=http://localhost:8000/v1
```
When `python run.py` runs, it asks Ollama first (`/api/tags`), then tries `/v1/models`. If the second one answers, it says "Found an OpenAI-compatible server", lists what the server has loaded, and uses one (the menu on a normal terminal, the best-ranked model with `--yes`). The server owns its models, so we never download anything for you there. No model loaded? Load one in your server and re-run. Nothing answers at a non-default URL? You get one line naming the URL, so a typo is easy to spot.

Good to know on this path: the model menu shows only what the server lists (no download candidates, no Hugging Face row), the memory index quietly uses its built-in vectors, and `--agent pi` and `--agent opencode` use your `LOCAL_LLM_BASE_URL` as is. `--agent claude` needs an Anthropic-compatible endpoint, which a plain OpenAI-compatible server may not give you, and `--agent codex` (`--oss`) stays Ollama-only.

### Models from Hugging Face
Ollama can pull any public GGUF straight from the Hugging Face Hub, so you are not limited to Ollama's own library. The tag has this shape:
```bash
ollama pull hf.co/{username}/{repository}:{quantization}
# example (2.4 GB, a small agentic model that is not on Ollama's library):
ollama pull hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m
```
No quantization given? Ollama uses Q4_K_M when the repo has it, and otherwise picks one reasonable quant. `huggingface.co/` works as a prefix too. Private repos need your Ollama SSH key added to your Hugging Face account first.

In the model menu there is a row called "Hugging Face model": pick it, then type the tag. Before anything downloads, the launcher asks the Hugging Face API whether the repo exists. A 404 is refused with a clear message. If the quant you typed has no matching `.gguf` file, you get a warning that lists the quants the repo does have (Ollama still gets the final say). Offline? The check is skipped and Ollama decides, same as the Ollama registry check. This works on the Ollama backend only: an OpenAI-compatible server cannot pull models, so the row is hidden there.

### Pointing to Google's open-source research AI harness
If you clone and build Google's open-source research agent harness from GitHub, you can override Antigravity's default bundled binary by setting the `ANTIGRAVITY_HARNESS_PATH` environment variable:

```bash
# Linux / macOS:
export ANTIGRAVITY_HARNESS_PATH="/path/to/custom/localharness"

# Windows PowerShell:
$env:ANTIGRAVITY_HARNESS_PATH="C:\path\to\custom\localharness.exe"
```
The SDK detects your custom binary on startup and routes all agent operations through it.

---

## Credits, toolchain heritage & specifications

These projects and workflows shaped this one:

- [GStack by Garry Tan](https://github.com/garrytan/gstack): Inspired the multi-perspective review habit (`/plan-eng-review`, `plan-design-review`, `design-consultation`) we use to pressure-test blast radius, reduce developer cognitive load, and keep terminal and visual hierarchy strict.
- P-Stack: Provided the methods we used for architecture (`/architect`), 5-run benchmarking (`/benchmark-checklist`), and adversarial stress-testing (`/interrogate`).
- [Google Antigravity SDK](https://antigravity.google/docs/sdk/overview): The SDK this repo builds on. It provides the agent loop, the local harness connection over WebSockets, and the safety policies.
- [Ollama](https://ollama.com): Runs the local open-weights models and offloads layers between GPU VRAM and host RAM.
- Graphify: Builds the AST code knowledge graph and call graph deterministically, without spending tokens.
- [Archify](https://github.com/tt-a1i/archify): Generates the standalone HTML architecture and lifecycle diagrams with live signal tracing.

### Technical deep-dives & formal specifications
For contributors who want the engineering records behind the project:
- [Product Specification](docs/PRODUCT_SPEC.md): Covers the runtime engine, hardware scheduler, and security model.
- [3-Tier Memory Fabric Specification](docs/MEMORY_SPEC.md): Compares RAG, OKF, and vector DBs, and gives the math for Reciprocal Rank Fusion.
- [Consensus Governance Record](docs/CONSENSUS_MANIFEST.md): Record of the deliberation and verification audit.

---

## License & contributing

This project is licensed under the [MIT License](LICENSE) - free to use, modify, and distribute for personal and commercial projects.

Contributions are welcome. Open an issue or pull request with suggestions, optimizations, or new tool integrations.

One small house rule: commits must not carry AI co-author lines (a `Co-Authored-By` naming an AI tool, or a "Generated with" line). `setup.sh` and `setup.bat` switch on the guard for you (`git config core.hooksPath .githooks`), and CI checks every PR's commits too, so skipping the hook only delays the bad news.
