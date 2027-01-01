# Your first run on Windows, step by step

You can do this. It takes about 15 minutes plus a model download if you have no model yet. Every command below says which window to type it in, so nothing is a guess.

## Before you start: which terminal am I in?

Windows has two text windows that look alike. The commands differ by one small thing, so check which one you have.

| Look at the start of the line | You are in | Run the launcher with |
|---|---|---|
| `PS C:\Users\you>` (it starts with `PS`) | PowerShell | `.\run.bat` |
| `C:\Users\you>` (no `PS`) | Command Prompt | `run.bat` |

Why the difference: PowerShell does not run a program from the current folder unless you say so, and the `.\` says "this folder". Command Prompt does not need it.

The same goes for activating the Python environment. You only need that if you run Python files by hand; the launcher does it for you.

| Terminal | Activate line |
|---|---|
| PowerShell | `.\venv\Scripts\Activate.ps1` |
| Command Prompt | `venv\Scripts\activate.bat` |

A `.ps1` file is a PowerShell file. Typing it in Command Prompt does nothing useful, which is the most common mix-up. After a good activation, your line starts with `(venv)`.

To open one: press the Windows key, type `PowerShell` (or `Command Prompt`), press Enter.

## Step 1: install Git

Git is the only thing you install yourself. Get it from [git-scm.com/downloads](https://git-scm.com/downloads).

Python and Ollama: `run.bat` checks for them in Step 3. If one is missing, it offers to install it with winget (Python 3.12 for your user, and Ollama), and you type `y`. Already have them? It uses yours. Prefer to install them yourself first? Python 3.11, 3.12 or 3.13 from [python.org/downloads](https://www.python.org/downloads/) (tick **Add python.exe to PATH**) and Ollama from [ollama.com/download](https://ollama.com/download).

Now close your terminal and open a new one, so it notices Git. This line is the same in PowerShell and Command Prompt:

```cmd
git --version
```

You should see a version number. If it says "not recognized", close the window, open a fresh one and try again. If it still fails, run the Git installer again.

## Step 2: get the code

Start in your own folder, in a normal (non-Admin) terminal. Windows system folders like System32 or Program Files cannot hold the setup, so please do not clone there.

PowerShell:

```powershell
cd $HOME
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
```

Command Prompt:

```cmd
cd /d %USERPROFILE%
git clone https://github.com/veeresh-bikkaneti/homeport.git
cd homeport
```

On your first setup run, Homeport asks once where to keep its data and Ollama models (default: the drive you cloned it onto, e.g. `D:\homeport-data`). It sets `HOMEPORT_HOME` for your user with no admin rights. It sets `OLLAMA_MODELS` too only when Ollama has no models yet, so models you already downloaded never seem to vanish; otherwise it says so and leaves them where they are. Uninstall puts the old values back, and removes that `models` folder if setup found it new or empty and no other model is left in it. Python and Ollama's own `.ollama` folder stay. Ollama reads `OLLAMA_MODELS` only when it starts. You can also set either variable yourself before you start.

Updating later is easy: `git pull` in this folder, then run it again. If the folder was moved or renamed and `git pull` complains, a fresh clone into a new folder is a fine fix too. And when you ever want it gone, `.\run.bat --uninstall` shows you the list, then removes what setup added: Homeport's files, the models it downloaded, the apps it installed (Ollama, npm packages), the settings it changed (put back as they were) and the repo folder. Your `workspace/` projects stay, and so does anything that was on your PC before. If git shows work that is not committed or not pushed, the repo folder stays too. So does a folder that is not a git clone (a zip download): Homeport can't tell what in it is yours, so copy what you need, then delete the folder. Python stays (the uninstall runs on it); it prints the `winget uninstall` line for it.

You should see `Cloning into 'homeport'...` and end up in the new folder. Stay in it for everything below.

## Step 3: run it

Command Prompt:

```cmd
run.bat
```

PowerShell:

```powershell
.\run.bat
```

**What you should see.** Five frames, each titled `Homeport setup`, counting `step 1 of 5` up to `step 5 of 5`. The first time, it goes quiet while packages install. That is normal, so give it a few minutes.

1. Step 1, Environment: makes a private Python folder called `venv` and installs the packages.
2. Step 2, Server: `Ollama is answering on this PC`. Homeport also starts in the background. It may print an address like `http://127.0.0.1:11436`, or it may still be waking up (see below).
3. Step 3, Model: a numbered list. Press Enter to keep the current one. In a real terminal you can also move with ↑↓ or j/k and press Enter, or click a row twice. The next line says it is keeping that pick. Nothing downloads unless you type `y` when asked.
4. Step 4, Context: it tells you how big a window your model runs with. If the window is small, it says so in plain words.
5. Step 5, Launch: a `LEVEL CLEAR` box, then `System Online`.

Then a short demo runs: the agent writes `workspace/index.html` when the model has about a 16K context window (at Ollama's default 4K or 8K, if you decline the 16K copy offer, the agent replies in text and prints one short warning instead). When it works you see `Demonstration complete`, and the page opens in your browser. If you already have your own `workspace/index.html`, it stays as it is and the demo writes `workspace/index.demo.html` instead.

If the extra fact-check tool cannot load, you will see one line saying the session runs without it. Chat and file edits still work.

**If you see `Homeport didn't come up in time`.** Nothing is broken, and chat still works: keep going, and the `You >` prompt arrives as usual. The line only means the Homeport page was slow to start and the setup stopped waiting for it. Want the page now? Run `python homeport.py` in a second window and open the address it prints, usually `http://127.0.0.1:11436`. The same line ends with the path of a start log; its last line says what went wrong.

**If you see `This project folder is labelled Low integrity` (or `Homeport can't write ... Low integrity`).** Windows has tagged your project folder as low trust (some code sandboxes do this), so Homeport can't save its files. Good news: `.\run.bat` spots it and asks `Fix it now? [y/N]`. Type `y` and it relabels the folder and carries on. Press Enter or type `n` and it stops, then prints the `icacls` line so you can run it by hand. Know the trade first: whatever is already in there, sandbox edits included, then runs with your normal rights. Rather not relabel at all? The cleanest option is still a fresh clone in your home folder, made from a normal PowerShell and not inside another project folder. If the terminal itself is low trust, `run.bat` tells you to open a normal PowerShell and run `.\run.bat` again. And if you got the `Homeport can't write` message, your venv is likely outside the project folder: paste the `icacls` line from that message into PowerShell, then run `.\run.bat` again.

**If you see `Dependencies could not be loaded` or `Missing dependency: 'google-antigravity' is not installed or could not load`.** Check the `Cause:` lines printed right above it. If your network dropped during `pip install`, run `.\run.bat` again. Seeing `An Application Control policy has blocked this file`? That one isn't you, it's Windows being a very strict bouncer (we've met it in Windows Sandbox). There's [no way to let one app past Smart App Control](https://support.microsoft.com/en-us/windows/smart-app-control-frequently-asked-questions-285ea03d-fa88-4d56-882e-6698afdb7003). You can turn it off under **Windows Security > App & browser control > Smart App Control settings**, but that lowers protection for *every* app, and only recent Windows updates let you flip it back on without resetting the PC. Think before you click. On a work PC, App Control for Business is run by your administrator, so ask them. Or run Homeport on a PC or account where the block doesn't apply.

## Step 4: chat

When you see `You >`, you are in the chat. Type a message and press Enter:

```text
You > Create about.html, a small page with a heading and one paragraph.
```

The agent answers and can write files into the `workspace` folder. Try `What files are in this repository?` too.

Two pages you might meet, so they don't surprise you:

- The Homeport address printed in step 2 is a live page about your model. It opens on Home Chat, which is its own chat, separate from this one in the terminal.
- `python run.py --serve` opens a Memory search page. It looks things up in the project notes and does not talk to your model.

## Step 5: stop

- Leave the chat: type `exit` and press Enter (or press Ctrl+C).
- Home Chat is on the Homeport page. To turn it off, add `AGL_HOME_CHAT=0` to `.env`, then stop Homeport and run `.\run.bat` again.
- Stop Homeport: type `python homeport.py stop` in a PowerShell or Command Prompt window opened in the `homeport` folder. The command is the same in both.

Next time, `run.bat` (Command Prompt) or `.\run.bat` (PowerShell) is quicker. It skips what is already set up.

## Low-spec PCs: what to expect

No graphics card and 8 GB of RAM? Homeport still installs, opens the chat, and can test your model. Just don't expect much from the little model yet: its chat answers may not make sense, and it may not write your code. Better you hear that from us now than after an evening of staring at an empty folder.

Below 8 GB of RAM isn't supported: setup may stop, or the first request may crash (seen once in 7 runs at 4 GB, Dec 2026).

Here's what we saw, tested in a Hyper-V VM, Dec 2026 (Windows 11, no GPU, virtual cores of an Intel i9-13950HX chip, so your PC may well be slower). The 8 GB, 4-core row puts together three separate runs: a first run, a second start and a `--probe` run. The tok/s figures come from `--probe`.

| Setup | What happened |
|---|---|
| 8 GB, 4 cores, `llama3.2:3b` | The demo did not write the web page it was asked for. From the server check to leaving the chat, model download included, took under 2.5 minutes; on a second start the demo alone took about 7. `--probe` failed because its test file did not hold the expected text; it ran at 6.4 tok/s. A chat "hi" got back internal tags instead of an answer. |
| 4 GB, 4 cores, `llama3.2:1b` (not supported) | The demo wrote no file in 6 of 7 runs. In the other one it crashed. |

When that happens, Homeport says so: `The agent finished, but it did not write a dark-mode page to workspace/index.html.` That message means the model didn't do the job. To check any model, run `python run.py --probe <model>`; a fail there means don't hand it coding work.

For coding-agent tasks, plan on a graphics card, or more RAM and a bigger model. We haven't measured exactly where it starts working, so let `--probe` be the judge.

**One thing we could not prove:** that VM had Smart App Control in evaluation mode only. A PC that enforces Smart App Control may block the agent library, as Windows Sandbox did. If you see `Dependencies could not be loaded`, step 3 above explains it.

## If something goes wrong

| What you see | What it means | What to do |
|---|---|---|
| `'run.bat' is not recognized` | You are in PowerShell | Type `.\run.bat` |
| `running scripts is disabled on this system` | PowerShell blocks `.ps1` files | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then try again. It only lasts for this window. |
| Nothing happens when you type `.\venv\Scripts\Activate.ps1` | You are in Command Prompt | Use `venv\Scripts\activate.bat` instead |
| `python` is not recognized, or the Microsoft Store opens | Python is not on your PATH | Run the Python installer again and tick **Add python.exe to PATH**, then open a new terminal |
| `Failed to parse the parameter claims` | An older copy of this project | Run `git pull`, then start again. Newer versions load the tool correctly and, if it ever fails, carry on without it. |
| `Connection refused` on port 11434 | Ollama is not running | Open the Ollama app from the Start menu, or run `ollama serve` in a second terminal |
| A warning about a small token window | The model's window is tight for this agent | Use `/steps` for long tasks, or pick a model with a bigger window at step 4 |
| You typed hello and got search results | You are on the Memory search page | Chat in the terminal at `You >` |
| Garbled characters or a `UnicodeEncodeError` | Windows console encoding | See [the fix in the full guide](../README.md#4-windows-unicodeencodeerror-charmap-codec-cant-encode-character) |

Still stuck? Every run is saved in the `logs` folder, named `run-<date>.log`. Send that file when you ask for help.

**"Actual environment location may have moved due to redirects, links or junctions"** can show while setup makes its virtual environment on a `subst` drive (a folder dressed up as a drive letter). It is Python's own note and it is harmless there. A plain `C:\Users\...` folder did not print it.

## Questions setup can ask

Read from the code, not yet timed on a clean PC (issue #293). `.\run.bat` can ask these, roughly in this order:

1. **Low-integrity folder fix (only if Windows tagged the folder):** `Fix it now? [y/N]`.
2. **Missing Python (only if not installed):** offers to install Python 3.12 with `winget` (`[y/N]`).
3. **Data folder location (first run only):** where to keep Homeport's data (`HOMEPORT_HOME`), and Ollama's models (`OLLAMA_MODELS`) only if Ollama has no models yet. Default is a folder on the drive you cloned onto.
4. **Missing Ollama (only if not installed):** offers to install it with `winget` (`[y/N]`). A second `run.bat` in the same window finds it, so no new terminal is needed.
5. **Model menu:** a numbered list of models (with `--cpu`, shown as `CPU only`). Press Enter to keep the default, or pick a number or tag. The download question shows the same size as the menu. The built-in list's date appears only when that list is the fallback (offline, or the lookup failed).
6. **Download confirmation (only if the picked model isn't installed):** shows the size and free disk, and asks `[y/N]` before `ollama pull`.
7. **Context window copy (if the model defaults to 4K):** `Make a 16K copy now? It reuses your weights. No download. [y/N]`.
8. **Coding app choice (first run only):** `shell`, `pi`, `opencode`, `codex` or `claude`, saved as `HOMEPORT_CODING_APP` in `.env`.
9. **CPU copy for the coding shell (only with `--cpu`):** `Make a CPU-only copy (<tag>-cpu) now? It reuses your weights. No download. [y/N]`.
10. **Quick demo and chat:** writes `workspace/index.html`, then hands you the `You >` prompt.

## Clean-PC Windows Sandbox checklist (#293)

To time a clean Windows run without changing your host PC, double-click the prepared `.wsb` config (kept outside the repo) with `<VGpu>Disable</VGpu>`, a read-only clone of `main`, and a writable results folder. Note that `--answers` and `--script` feed responses from files, not a person typing.

- [ ] Sandbox boots cleanly and copies the read-only clone to `C:\Users\WDAGUtilityAccount\homeport`.
- [ ] `.\run.bat` prompts to install Python 3.12 via `winget` (`y`) and creates `venv`.
- [ ] Data folder prompt accepted (Enter or default inside sandbox).
- [ ] `.\run.bat` prompts to install Ollama via `winget` (`y`) and checks Ollama responds.
- [ ] Model menu picks one small local model and confirms download (`y`).
- [ ] Context step either accepts or declines the copy offer without failing.
- [ ] Coding-app question selects `1` (Homeport's own shell).
- [ ] Quick demo runs and `You >` receives `beginner-script.txt` (creates `todo.txt` and exits).
- [ ] Check `C:\results\summary.txt` (`RC=0` and `ELAPSED_SEC`) and `C:\results\homeport-transcript.txt`.
- [ ] For a low-spec check, set `<MemoryInMB>8192</MemoryInMB>` in the `.wsb` (no GPU, 8 GB of RAM) and note which model setup picks.
- [ ] Run `.\run.bat --uninstall --yes`, then check that nothing Homeport added is left: user environment variables, the data folder, pulled models, packages, `.env` and the agent's state folder.
