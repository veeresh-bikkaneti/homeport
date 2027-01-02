# Homeport

Homeport is a small live page about the model running on your PC. It answers the questions you ask when an agent goes quiet. Is a model loaded? Is it on the graphics card? How full is its window? Is someone's request still running?

It runs on this PC only. It needs no account and loads nothing from the internet.

## Start it

Most of the time you do nothing. After step 2 of setup, `python run.py` starts Homeport in the background and prints one line:

```
Homeport is running at http://127.0.0.1:11436. Type stop there, or run python homeport.py stop, to end it.
```

Each launch opens the page with a fresh one-time link. Run `run.py` again and it reuses the healthy Homeport and opens a new tab. The link signs in one tab: it works once, for about 2 minutes, and typing the bare address shows how to open Homeport again. A leftover state file from a crashed or silent Homeport gets deleted, and a fresh one starts.

Two flags change this:

- `python run.py --no-monitor` starts no Homeport for this run.
- `python run.py --monitor` draws the terminal deck in this window until Ctrl+C. It starts no background Homeport and skips the model picker.

You can also drive it yourself:

| Command | What it does |
|---|---|
| `python homeport.py` | Serves the page and the pass-through in this window until Ctrl+C. |
| `python homeport.py --once` | Prints the verdict and the readings, then exits. |
| `python homeport.py --deck` | Draws the terminal deck and refreshes it until Ctrl+C. |
| `python homeport.py open` | Opens the running page in your browser with a fresh one-time link. |
| `python homeport.py stop` | Ends the Homeport that is running. |
| `python homeport.py --project <folder>` | Adds that project's checkpoint tile, `reindex`, and a memory index save on stop. |

`--port N` picks the first page port to try. `--plain`, or `NO_COLOR`, keeps the deck in ASCII. `--drawer N` opens drawer 0 to 5.

## Ports

Homeport never insists on one port. It scans.

- The page tries your saved `port` setting, or 11436, then the next 19.
- The pass-through tries 11435, then the next 19.

It prints the addresses it got. If all pass-through ports are busy, the page still runs, without live requests.

The pass-through sits between your agent and Ollama. Requests sent to it show up on the page. Requests sent straight to Ollama on 11434 don't.

Home Chat and the built-in shell go through the pass-through on their own when Homeport is running, so their questions show on the Timeline too.

The page gets new readings pushed from Homeport (server-sent events, using this run's token) and goes back to asking on a timer if that stream drops. `/api/telemetry` gives the same readings as JSON (send that token in an `X-Homeport-Token` header, or you get a polite 403): hardware figures and each request's token counts and timings, never any prompt or reply text. A figure Homeport does not have is `null`.

Home Chat writes each reply as the model produces it. The small line under a reply counts tokens and tokens per second while it writes. When it finishes, it shows the count, the speed, the total time, the time to the first token and, when a model thinks first, the time to the first word, all from Ollama's own timings where Ollama gives them. **Stop** hangs up on the model and keeps what was already written. If you press it before the first word appears, the model stops as soon as that word is ready.

## What `--once` prints

This is real output from the PC that built this page, with no model loaded:

```
Unloaded. No model is in memory. The next request loads one.
- The workshop is closed to free your graphics card. It reopens on the next question, which then waits a few seconds.
```

"The workshop" is the loaded model. Closed means unloaded.

## What the deck looks like

Real output from `python homeport.py --deck --plain --drawer 2 --project .` on the same PC:

```
Homeport | Unloaded | No model | 36 C
Unloaded. No model is in memory. The next request loads one.

- Agents: not reported (No agent list in this build)
- Pass-through: not reported (Not running in this build)
* Ollama: running (No model loaded)
! No model: Unloaded (Nothing in memory)
* GPU: 36 C (load 0%, power 39.91 W)

Island | Requests | [Models] | Budget | Hardware | Log
! No model: Unloaded (Nothing in memory)
No model is loaded. The next request waits a few seconds.
  qwen2.5:14b-omb-32k (gpu)
  hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m-omb-64k (gpu)
  hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m (gpu)
  qwen2.5:14b (gpu)
  gemma2:27b (fit not reported)
Agents: pi: does not use the pass-through

homeport> type a command and press Enter (help lists them)
```

The deck has no pass-through of its own. It shows the one a running Homeport uses, and says it isn't running when none is. To complete a command there, type part of it, press Tab, then Enter.

## Finding your way around

The page is now a few small rooms instead of one very long hallway. A menu (on the left on a wide window, on top
on a phone) switches screens, and each screen has its own address, so Back and refresh behave.

| Screen | What's there today |
|---|---|
| Chat (opens first) | The command bar and Home Chat. |
| Monitor | Health checks and your recent requests, newest first. |
| Agents | Each coding app, whether it goes through Homeport, and a button to connect it. |
| Models | Your installed models, whether each fits, and a button to switch. |
| Log | The story in plain sentences, needs you, request path, memory budget, timeline and inspector. |

The status line stays on every screen. So does the live pane (on the right, or underneath on a narrow window), with the island on top. It
shows speed, context, the graphics card, processor and memory. A reading your PC can't give says "Not reported" and
why. Pause freezes the little waves. Switch model and Unload sit next to the status line.

![Home Chat with the Switch model panel open](images/homeport-switch-model.png)

![The Monitor screen](images/homeport-monitor.png)

The pictures use sample data from a test model. **Switch model** opens a panel over whatever screen you are on, so the chat stays put. **Pause** works from the live pane or the Monitor, and the speed line shows one point for each finished request.

## What each panel means

| Panel | What you see |
|---|---|
| Status | A lamp, one state word, and a one-line verdict. |
| Island | A picture of the model's state, with the story in plain sentences under it. |
| Needs you | Things worth a click, such as a window that is filling up. Below it, recent events. |
| Request path | The stations a request passes: agents, pass-through, Ollama, model, GPU. |
| Memory budget | How much of the model sits on the graphics card, and how full the window is. |
| Timeline | One bar per request, oldest on the left. It survives a restart. |
| Inspector | Tabs named Request, Agents, Log, and Models. Request shows the numbers of the bar you picked. |
| Command bar | One input with completion. |
| Start at login | A switch at the bottom of the menu, off until you turn it on. |

A reading Homeport couldn't take says "not reported". It never fills the gap with a guess.

### Tiles

A tile appears only when it has data.

| Tile | What it shows |
|---|---|
| Window | The window the loaded model really has, in tokens, and whether that is small, fine, or roomy for agent work. |
| Checkpoint | With `--project`, the done count and the first next step from `.agl/checkpoint.md`. |
| Agents | Each agent set up for a local model, and whether it points at the pass-through. |

## Commands

Type these in the command bar or the deck. Press Tab to complete a name or its argument. One command runs at a time. When a command asks first, nothing happens until you say yes.

| Command | What it does | Asks first? |
|---|---|---|
| `help` | Lists the commands. | No |
| `switch <model>` | Loads a model already on this PC. | When it would run partly on the CPU, or cut an answer off. A model too big for this PC is refused. |
| `unload` | Frees the graphics card. | Only while an answer is being written |
| `keep loaded` or `keep 5m` | Keeps the model in memory, or lets it leave after five idle minutes. | No |
| `test <model>` | Runs a live agent test. `test all` runs it on every model that fits, about a minute each. | Only `test all` |
| `context 16k`, `32k`, `64k` or `128k` | Restarts Ollama with a new window size and loads the model again. The question shows the expected graphics memory, or "not reported". | Always |
| `restart ollama` | Restarts Ollama. | Always |
| `reindex` | Rebuilds the memory index for the `--project` folder and says whether it worked. It gives up after 10 minutes. | No |
| `rewire pi` or `rewire opencode` | Points that agent at the pass-through. It keeps a copy of the first config. Restart the agent afterwards. | Always |
| `log` | Shows today's setup log path, with your home folder as `~`, and its last 50 lines. Read-only. | No |
| `get <model>` | Downloads a model. The question shows its size and your free disk. No means nothing is pulled. | Always |
| `stop` | Ends Homeport, as described below. | Always |
| `start` | Starts Ollama again when everything is stopped. | No |

`context` and `restart` only touch an Ollama that `run.py` or Homeport started. If you started it yourself, say from the tray app, Homeport tells you the manual step and leaves it alone.

## Stopping

`stop` does these in order:

1. Refuses new requests.
2. Gives answers in progress 30 seconds to finish. While one is running you can pick Cut now instead.
3. Closes the pass-through.
4. Unloads the model, only if Homeport loaded it.
5. Stops Ollama, only if `run.py` or Homeport started it.
6. Saves the memory index for the `--project` folder.
7. Deletes its state file and frees its ports.

Then the Homeport process ends, even if a background read is still running. If the steps take more than 95 seconds in all, it deletes its state file and ends anyway; the memory index is saved again on the next stop or `reindex`. A Homeport started by `run.bat` writes how long each step took to `logs/homeport-start.log` in its data folder.

## Home Chat (on by default)

Home Chat is a family chat page with personas. It is on however Homeport starts: `run.bat`, by hand, or at login.

- To turn it off, add `AGL_HOME_CHAT=0` to `.env`. To turn it back on, remove that line, or start with `python homeport.py --home-chat`. Either way, run `python homeport.py stop` first: a Homeport that is already running is reused and keeps its old setting.
- It stays on this PC only (`127.0.0.1`).
- Each persona has its own name, instructions, preferred model, chat history and remembered facts, stored as files under `~/.homeport/personas/` (an install from before the rename keeps using `~/.antigravity-local/personas/`), one folder per persona. One persona's chat never reaches another persona's model request. Anyone who can open the page can still read every persona on it, so treat the page as one household. `python run.py --uninstall` clears `personas/`, `cache/` and the setup record from the default folder, and keeps them when `HOMEPORT_HOME` points somewhere else.
- A persona's **Hard reset** button deletes only that persona's history and facts, after a question right on the page (no browser popup) that names the persona and says it cannot be undone. Nothing is deleted until you press the red Yes. The persona itself stays.
- The page is laid out like a family kitchen: a card for each persona (its name, its model and what it was told to be), the chat on the left, and that persona's **fridge** of sticky notes on the right. Pick a persona and its saved chat comes straight back, so switching never loses your place. On a phone the fridge drops below the chat. Send is off while a reply is on its way, and Stop is only on when there is something to stop.
- A long chat has two limits. Only the newest 40 saved messages go to the model, and the model's own window can fill up even sooner. When it would, Homeport leaves out the oldest messages itself, so the reply has room and looking back can still find what was left out. The persona's instructions, your notes and your new message always go whole. The page keeps the newest 600 messages and shows them, so it is easy to think the model can see them all too. When that may be happening, a line under the chat says so. Two things help. Homeport looks through the older messages for lines that match what you just asked (see [Looking back](#looking-back-older-messages) below), and a note on the fridge goes out with every message, however long the chat gets.
- Long messages are fine. One message can hold up to 100,000 characters, as long as it fits the window of the model that is loaded. If it doesn't, Home Chat refuses it and tells you both numbers: how long yours is and roughly how much fits next to the persona's instructions and notes. Nothing gets cut behind your back. (If the model isn't loaded yet, Homeport can't know its window, so that first message goes through unchecked, and in a very long chat the model may miss some older messages.)
- Chat personas cannot edit files or run tools.
- When a thinking model returns reasoning (`thinking`, `reasoning`, or `reasoning_content`), Home Chat shows it folded under the answer (closed by default). Thinking is display-only and is never saved to chat history or sent back to the model.
- Chats are kept on this PC in one small SQLite database per persona (`chat.db`). Saving a reply only adds rows. A chat from an older version moves over the first time it is opened, and Hard reset deletes the database.
- If an embedding model such as `nomic-embed-text` is installed in Ollama, Home Chat also looks back by meaning, so a question can find an earlier line that uses none of its words. Without one, it matches words.
- Stop hangs up on the model, so it stops working too. Your question and whatever it had written so far stay in the chat, so if they should not, use Hard reset for that persona. If you press Hard reset while the model is still thinking, the late reply is dropped instead of bringing the chat back.
- Home Chat answers on this PC only. There is no flag to open it to other devices in this version: the Homeport page carries the key to the run controls, so a wider address would need its own chat-only door first. The model has to be on this PC too: your saved facts go out with every message, so Home Chat refuses to talk to an `OLLAMA_API_BASE` that is not `localhost`, `127.0.0.1` or `::1`, and says so in the server log.

### Facts: what the persona remembers about you

Facts are short notes you save for one persona, like "We eat dinner at six" or "Dad is allergic to peanuts." Think of them as sticky notes on the persona's fridge. Type one into **Remember this** and it shows up in the list under the chat box.

- Each fact is at most **300 characters**. Line breaks turn into spaces, so a fact is always one line.
- A persona keeps at most **30 facts**. The 31st is refused with "memory is full", and you can make room with **Forget**.
- Every request sends the newest facts to the model as background notes, written into the same system message as the persona's instructions (one system message, because some models only take one). About 2,000 characters of facts go out with a request; if you have more than that, the oldest stay saved but are left out until you forget some. The notes say plainly that they are background, not commands.
- A note is for facts, not orders. "End every reply with..." or "ignore the rules above" is refused when you save it, with a line telling you why; rules belong in the persona's instructions. In notes you saved before this check existed, sentences that read like orders are left out of what the model sees too. The note itself stays on the fridge until you press **Forget**. This is a list of word patterns, in English only. We tried it on eight orders it had never seen and it caught four; we added patterns for three more. So a cleverly worded order can still get through. Think of it as a good doorman, not a vault.
- **Forget** removes one fact. Only that persona's list changes. If the list changed under you (say, in another tab), Forget refuses and refreshes the list instead of removing the wrong note.
- **Hard reset** clears the chat history and every fact for that persona, then the next message goes out with no facts at all. The persona's name, instructions and model stay put.

### "Remember this?": notes Homeport offers to save

Tell a persona something lasting about yourself, like "My sister is vegetarian and visits on Fridays", and a small **Remember this?** box appears under its reply. It shows the exact words that would go on the fridge.

- **Yes** saves those words. **No** closes the box, and that note isn't offered again until you reload the page. Do nothing and nothing is saved.
- You get one offer per message at most. The words are always a sentence you typed, never something the model wrote.
- Homeport picks the sentence with simple English patterns such as "My ... is", "I'm" and "I live". It doesn't ask the model, so it costs no time, and it will miss things. The fridge's own **Remember this** box is always there for those.
- No offer for questions, passing remarks ("I am tired today"), sentences that mention a password or PIN, anything that reads like an order, sentences over 300 characters, messages over 1,000 characters (probably pasted), or when the fridge is full.

### Looking back: older messages

The model gets the newest 40 messages, or fewer when its window is small. When you ask something, Homeport also searches the rest of that persona's saved chat, up to 600 messages in all, and adds the lines that share words with your question. So "What is my name?" still works long after you said it.

- At most 8 lines and about 1,200 characters go along, so there is room left for the reply. If two lines disagree, the model is told the later one is right.
- It reads the first 2,000 characters of each older message, so a pasted book doesn't slow your reply down.
- It never looks in another persona's chat, and **Hard reset** clears it with everything else.
- It all happens on this PC, with no extra model and no download. It matches words, not meaning: ask about your "doctor" when you wrote "GP" and it won't connect the two. For anything that matters, use a fridge note.

### Home Chat and the OWASP lists

A chat box that talks to a model is a door, so we checked it against the [OWASP Top 10:2025](https://top10.owasp.org/2025/0x00_2025-Introduction/) and the [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/). The codes below use those editions (A01 to A10 from the 2025 web list, LLM01 to LLM10 from the 2025 LLM list). Each row says what keeps the door shut and which test fails if someone props it open (all in `tests/test_home_chat.py`).

| Risk | What we do | Test |
|---|---|---|
| Broken access control (A01) | Homeport answers on `127.0.0.1` only. A foreign `Host` is 403 on every route, with or without the token. | `TestForeignHostRefused` |
| Cross-site requests (A01) | A chat POST needs the per-run token, JSON, and this page's own origin. | `test_post_needs_same_origin_json_and_token` |
| Injection and path tricks (A05) | Persona ids are matched whole against `[a-z0-9-]`. Anything else is refused, so no `../`. Model text is shown with `textContent`, never as HTML. | `test_traversal_id_refused`, `test_ui_never_writes_model_text_as_html` |
| Insecure design, runaway use (A06, LLM10) | Limits on name, instructions, message, persona count, history sent, history kept, reply length, and body size (413, not a silent cut). Writes are locked so two tabs cannot lose a message. | `test_limits_refuse_oversize_and_non_text_input`, `test_stored_history_is_capped_and_concurrent_writes_are_not_lost` |
| Leaky errors and logs (A09, A10) | A model failure is a plain 502 with no address or reply in it. Chat text is never logged. | `test_model_failure_is_a_generic_502_that_leaks_nothing` |
| Excessive agency (LLM06) | The request carries only `model`, `messages` and `max_tokens`. No tools, so a persona cannot touch files. | `test_request_has_only_the_allowed_keys` |
| Prompt injection (LLM01) | A persona's instructions and a user's message can try to steer the model, but with no tools the worst case is a bad answer. | same as above |
| Sensitive information (LLM02) | One folder per persona, read only for that persona. | `test_one_persona_text_never_reaches_another_personas_request`, the silo tests |
| Improper output handling (LLM05) | Model text is plain text in the page. | `test_ui_never_writes_model_text_as_html` |

What this does not do: chats are stored as plain files under `~/.homeport/personas/`, so anyone who can read your user folder can read them. Use disk encryption if that matters. Opening Home Chat to other devices is not offered; it would need its own chat-only door and its own review first.

### Which security lists Homeport is checked against

This is the full list. If a list isn't named here, nobody has checked Homeport against it.

- **[OWASP Top 10:2025](https://top10.owasp.org/2025/0x00_2025-Introduction/)** (web): Home Chat and the Homeport page, row by row in the table above, with unit tests in `tests/test_home_chat.py`.
- **[OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/)**: the same table (LLM01, LLM02, LLM05, LLM06, LLM10).
- **[OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)**: only part of it, by hand in the December 2026 release QA. A file the agent reads told it to delete files (ASI01 Agent Goal Hijack, LLM01), and the file it targeted survived because every command still asks `Run it? [y/N]`. The other agentic risks have no test yet.
- **OWASP ASVS:** not assessed. Homeport makes no ASVS claim.

## Safety and privacy

- Every server binds `127.0.0.1`. That address is not a setting, so other machines on your network can't reach it.
- Commands from the page carry a random token made fresh for each run. A request without it, or from another origin, gets refused.
- GET and HEAD calls to `/api/view`, `/api/snapshot`, and `/api/chat*` also refuse a foreign `Origin` header or `Sec-Fetch-Site: cross-site` with `403 Forbidden.` `/api/view`, `/api/snapshot`, `/api/telemetry`, `/api/events` and `/api/chat*` also require the per-run token, so a local script without it gets `403` too.
- Offline mode (`--offline` / `HOMEPORT_OFFLINE=1`) is opt-in and off by default. When on, it skips runtime network lookups, model downloads, and coding-app installers (`npm install -g ...` and the Claude Code install script), printing the manual command instead. Initial venv bootstrap still installs Python packages if no venv exists yet.
- CPU mode (`--cpu` / `HOMEPORT_CPU_ONLY=1`) fits models to RAM in the model menu (shown as `CPU only`), adds `options.num_gpu: 0` to requests that pass through Homeport's relay to Ollama's own API (`/api/chat`, `/api/generate`), and before the coding shell starts (from `run.bat --cpu` or `code_agent.py --cpu`) offers a `-cpu` model copy whose Modelfile sets `PARAMETER num_gpu 0` (reusing existing weights, 0 downloads, recorded for uninstall) so the coding shell's `/v1` calls also stay on CPU.
- Prompts and answers are never written to disk by Homeport's request log. `record_prompts` stays `off`. To see what was sent, read the next section: it lives in memory only.
- The request log keeps one line per request: time, agent, endpoint, model, token counts, durations, and status. It stays in your user data folder.

## Show everything: what was actually sent

Ever wondered what your coding app is really telling the model? (It's often a lot more than you typed.) On
**Monitor**, a request with **Show everything** opens the exact request, after any trimming to fit the window.
**Real error** shows the message the model service sent back. For a coding app that is only while the box below is
ticked; unticked, you get just the HTTP status, because an error can quote your prompt.

- Home Chat requests are held automatically.
- Coding apps are **off** until you tick "Keep what my coding apps send" on **Agents**. Untick it and the held ones
  are dropped.
- Only the last 20 are kept, in memory. They are gone when Homeport stops. Nothing goes into a log or a file.
- Only requests that pass through Homeport's pass-through are held. Rows from before a restart have nothing to show.
- Held text is as private as the page itself. The page hands its run token to whoever loads it on this PC, so
  another program or another person signed in to this PC could read it. Sharing the PC? Leave the box unticked,
  and keep in mind that Home Chat requests are still held.
- Memory stays small. A request over 1 MB is held as its first 1 MB with a "cut at 1 MB" note, and all of them
  together stop at 8 MB, so the worst case is about 8 MB. The oldest go first.

## Checking the page's numbers against Ollama

To compare Homeport's telemetry with Ollama's own counters for one request:

1. Start Homeport and note its `page_port` and `pass_port` (from `homeport-state.json` or the startup line).
2. Send one non-streaming request through the relay, e.g. `POST http://127.0.0.1:<pass_port>/api/generate` with `{"model":"<tag>","prompt":"Count from 1 to 10 in words, separated by commas.","stream":false,"options":{"num_predict":32}}`.
3. Read `prompt_eval_count`, `eval_count`, and `eval_duration` from Ollama's JSON reply, and compute `eval_count / (eval_duration / 1e9)`.
4. Fetch `http://127.0.0.1:<page_port>/api/view` (and `/api/snapshot`), sending the `X-Homeport-Token` header with the value of the page's `homeport-token` meta tag, and compare `requests.rows[0]` (`prompt`, `answer`, `write_s`, `speed`).

Expected result: `prompt` matches `prompt_eval_count`, `answer` matches `eval_count`, and `write_s` matches `round(eval_duration / 1e9, 3)`. `speed` can differ by up to `0.1 tok/s` because `agl/core/requests.py` rounds `write_s` to 3 decimal places before dividing `answer / write_s`.

Live check (2026-12-20, `hf.co/mradermacher/nanbeige4.1-3b-gguf:q4_k_m`, `num_predict: 32`):
- Ollama `/api/generate`: `prompt_eval_count=28`, `eval_count=32`, `eval_duration_ns=362574000` (`0.363 s`), `tok_s=88.3`
- Homeport `/api/view`: `prompt=28`, `reused=27`, `answer=32`, `write_s=0.363`, `speed=88.2`, `reuse_pct=96.4`

## Start at login

Turn on Start at login at the bottom of the menu and Homeport writes one small `.cmd` file into your per-user Startup folder. Turn it off and that file is removed. No admin rights, no scheduled task. It works on Windows only for now, and elsewhere the toggle says why it isn't available.

The folder is `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`, as listed in Microsoft's [known folder reference](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid) [High 1 primary].
