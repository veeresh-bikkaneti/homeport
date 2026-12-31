# Homeport redesign: the frozen contract

Three lanes, one page, zero stepping on toes. This is the handshake: build against it, and wave 2 should click
together like LEGO instead of like two left shoes. Need a change? Ask the architect seat. Don't improvise.

Base: `2e68d04`. Spec: `homeport-redesign-prompt.md` (D1 to D10).

## 1. Spec section 4, checked against the code

| # | Claim (short) | Verdict | Where |
|---|---|---|---|
| 1 | Home Chat uses the persona model, else `LOCAL_LLM_MODEL` | CONFIRMED | `agl/platform/home_chat_model.py:45-47` |
| 2 | "New chat" only clears the screen | CONFIRMED | `agl/ui/homeport_web/components/home-chat.js:454-455` |
| 3 | One chat per persona, no list or archive | CONFIRMED | `agl/platform/chat_db.py:26-27`, `agl/platform/home_chat_store.py:123-131` |
| 4 | Hard reset deletes history and facts | CONFIRMED | `agl/platform/home_chat_store.py:250` |
| 5 | switch, unload, keep, rewire exist, guarded | CONFIRMED | `agl/core/homeport_commands.py:89-130`, `agl/app/homeport_actions.py:23-30` |
| 6 | Recall by meaning and words; offer to remember | CONFIRMED | `agl/platform/home_chat_store.py:139`, `agl/app/home_chat.py:79` |
| 7 | Request rows never hold prompt text | CONFIRMED | `agl/core/requests.py:108-116`, `agl/core/requests.py:156-168` |
| 8 | Only Done, Cut, Error; no edit result | CONFIRMED | `agl/core/requests.py:149-153` |
| 9 | One `nvidia-smi` call; CPU, RAM in use, disk, card link not read | WRONG in part | `agl/platform/gpu.py:12` is right. Free RAM is already read (`agl/platform/hardware.py:81`, via PowerShell on Windows) and free disk too (`agl/platform/hardware.py:140`). CPU load and card link are not. |
| 10 | Page gets pushes on `/api/events` | CONFIRMED | `agl/platform/homeport_server.py:166-182` |
| 11 | CSP `default-src 'self'`; html, js, css, svg, glb | CONFIRMED | `agl/platform/homeport_server.py:23`, `:28-30` |
| 12 | Page tests: imports, styles, URLs, dashes, sentences, island | CONFIRMED | `tests/test_homeport_web.py:78-125`, `tests/test_homeport_web_box3.py:47` |

Worth knowing: `/api/view`, `/api/snapshot` and `/api/telemetry` need no token, only the page's own origin
(`agl/platform/homeport_server.py:110-114`). So prompt text can never go in any of them.

## 2. Statechart

The server knows STOPPED, UNLOADED, LOADING, IDLE and GEN (`agl/core/usage.py:25`). The page adds three of
its own: `connecting`, `switching` and `stale`.

| State | Who decides | Meaning |
|---|---|---|
| `connecting` | page | no view received yet |
| `stopped` | server STOPPED | the model service does not answer |
| `unloaded` | server UNLOADED | no model in memory |
| `loading` | server LOADING | weights are moving in |
| `ready` | server IDLE | loaded and waiting |
| `writing` | server GEN | a request is in flight |
| `switching` | page | this page's `switch` call to `/api/run` has not returned |
| `stale` | page | no push for `max(5, 3 * refresh_s)` seconds |

| From | Event | To |
|---|---|---|
| connecting | first view | the server's state |
| any server state | a push with another state | that state |
| stopped | Start succeeds | unloaded |
| unloaded | a request or a switch starts a load | loading (or switching) |
| loading | weights are in | ready |
| ready | request starts | writing |
| writing | request ends | ready |
| ready, unloaded, writing | switch confirmed on this page | switching |
| switching | `/api/run` returns or fails | the latest server state |
| ready, writing | Unload, or keep-alive runs out | unloaded |
| any but stopped | Stop, or the service dies | stopped |
| any but connecting | no push in time | stale |
| stale | a push arrives | the server's state |

`switching` beats the server state while it lasts. `stale` beats everything: keep the last view on screen, say
how old it is, and draw no new wave points. Timeouts happen; showing old numbers as fresh is the real oops.

## 3. View JSON

`/api/view` and `/api/events` keep every key `homeport_view.build()` returns today and ADD three: `header`,
`live`, `screens`. The new page reads only those three (plus `commands`, `choices`, `login`, `refresh_s`).
Lane A may drop old keys only in wave 2, after the old page is gone.

**A reading** is always one of these. Never `null`, never a made-up zero:

- `{"value": 61, "unit": "C"}`; an estimate adds `"about": true`
- `{"not_reported": "No graphics card tool answered."}`

`unit` is optional. Sentences and reasons come from Python, not from JS. Shapes are in
`tests/fixtures/redesign/state_*.json`, one per state, each as `{page_state, stale_s?, view}`
(`view` is `null` while connecting).

- `header`: `state` (server word), `status_line`, `model` (reading), `can_switch`, `can_unload`.
- `live`: `at` plus readings `speed`, `context_used`, `context_total`, `gpu_load`, `gpu_mem_used`,
  `gpu_mem_total`, `gpu_temp`, `gpu_power`, `cpu_load`, `ram_used`, `ram_total`, `unload_in`.
  One push is one wave sample; the page keeps the history. `speed` and `context_used` describe the last
  finished request.
- `screens.chat`: `switched_model`, `loaded_model` (readings). The rest comes from the chat routes.
- `screens.monitor`: `requests` (newest first, at most 20), `spill` (`gpu_pct`, `cpu_pct`, `size`),
  `health` (`id`, `level` of ok, warn, bad or unknown, `text`).
  Each request: `id`, `at`, `from`, `status` (Done, Cut, Error), `has_exact`, and readings `model`, `error`,
  `edit_result` (D4), `has_error_text` (bool), `prompt_tokens`, `answer_tokens`, `reused_tokens`, `speed`, `first_word`, `read`,
  `write`, `total`, `settings.{temperature,top_p,max_tokens,num_ctx}` (D6: unset reads
  `{"value": "model default"}`), `split.{notes,chat,answer}` (D5: Home Chat only, `about`).
  Picking a request is all client-side.
- `screens.agents`: `list` of `{name, through_homeport, last_request}` (two readings), `record_text` (bool).
- `screens.models`: `list` of `{name, fit, loaded, cmd}`.
- `screens.log`: `events` of `{at, level, text}`, newest first.

New row facts lane A must keep (numbers and ids only, so add them to `homeport_log.KEYS`): `id`, `first_word_s`,
`temperature`, `top_p`, `max_tokens`, `num_ctx`, and Home Chat's `notes_tokens`, `chat_tokens`.

**Errors (D4).** Upstream error text can quote the prompt. It never goes into `homeport_log`, `/api/view`,
`/api/events` or `/api/snapshot`. There, `error` is one of two fixed sentences from `homeport_view.py`:
"The request failed." (Error) or "The app cut the request off." (Cut); Done reads `not_reported`.
The real message is held in memory (`SESSION.record_error`, last 20) and served by section 6.

## 4. Who answers (D2)

Order: switched on this page, then persona model, then loaded model, then `LOCAL_LLM_MODEL`, then none.
`answering` is `{"model": "x:7b", "source": "switched|persona|loaded|env|none"}` (`model` is `""` for none).

- `homeport_actions._switch` calls `switched_model.note(arg)` after a successful preload. That is the one record: Home Chat and the page's view both read it.
- Picking the model that is already loaded returns early (`agl/core/homeport_commands.py:110-111`). That case
  records the switch too. Lane B owns that file and makes it so.
- It lasts until the next switch or until Homeport stops. A switch never rewrites the persona.
- Lane B adds a pure resolver in `agl/core/home_chat.py`. The window (`agl/app/home_chat.py:17-18`) must be
  sized from the resolved model, not from `persona["model"]`.

## 5. Chat routes (lane B, no server edit needed)

All need the page token; a POST needs JSON and the page's origin. Ids go in the path, because the router drops
the query string.

| Route | Body | Returns |
|---|---|---|
| `GET /api/chat/personas/{pid}` | | `persona`, `facts`, `chats`, `chat_id`, `history`, `answering`, `notice?` |
| `GET /api/chat/personas/{pid}/chats/{cid}` | | `chat`, `history` |
| `POST /api/chat/personas/{pid}/chats` | `{"action":"new"}` | 201 `chat` |
| `POST /api/chat/personas/{pid}/chats/{cid}` | `{"action":"archive"}` or `"restore"` | `chat` |
| `POST /api/chat`, `/api/chat/stream` | adds `chat_id` (optional: newest open chat) | adds `answering`, `request_id`, `carried: {messages, notes}` (in the `done` frame when streaming) |

A `chat` is `{id, title, updated_at, archived}`. Unknown chat: 404. History AND recall are scoped to one chat,
or New chat leaks old messages back in. Facts stay per persona. Archive deletes nothing. Old folders migrate
into one chat, after a backup, with a test from an old-format folder.
A chat called "New chat" takes its name from its first user message: one line, at most 60 characters.

## 6. Exact requests (D3, lane A serves, both capture)

| Route | Returns |
|---|---|
| `GET /api/exact/{id}` | `{id, source: "home_chat"\|"agent", request}`; 404 `{not_reported}` when gone |
| `POST /api/exact` with `{"agents": true\|false}` | `{agents: bool}` |
| `GET /api/error/{id}` | `{id, message}`, the real error; 404 `{not_reported}` when gone |

All need `X-Homeport-Token` and the page's own origin. They are not in `API_PATHS`, never pushed, never written.
The store is `agl/core/redesign_seams.py` (last 20, memory only, agents off by default).

An agent's real error is held only while capture is on. With it off, `/api/error` gives just "The model service
answered HTTP <status>.", since an error can quote the prompt. One request is cut at 1 MB (with a marker) and all
held requests stop at 8 MB, oldest dropped first. Whoever
sees the upstream reply records it: the relay (lane A), or `home_chat_model` when direct (lane B).

"Exact" means what leaves for the model. Whoever sends last captures:

- Through the pass-through, the relay records after trimming and the CPU option. Home Chat sends
  `User-Agent: homeport-home-chat` and `X-Homeport-Request: <id>`; lane A reads both, strips the second before
  forwarding, and adds `("homeport-home-chat", "home-chat")` to `requests.AGENTS`.
- Direct (no pass-through), lane B records in `home_chat_model` under the same kind of id.

**As built:** the relay mints the id and records through its `on_sent` hook, so no `X-Homeport-Request` header is
used. Home Chat without a pass-through is not captured (it has no Monitor row to open it from).

## 7. CPU load and RAM in use (no new dependency, no extra process)

Stdlib `ctypes` or a file read, in a new `agl/platform/sysload.py`:

| OS | CPU load | RAM in use |
|---|---|---|
| Windows | `kernel32.GetSystemTimes`: `1 - d_idle / (d_kernel + d_user)` (kernel time includes idle) | `kernel32.GlobalMemoryStatusEx`: `ullTotalPhys - ullAvailPhys` |
| Linux, WSL (the VM's numbers) | `/proc/stat` first line, same delta (idle + iowait) | `/proc/meminfo`: `MemTotal - MemAvailable` |
| macOS | not reported | not reported |

CPU load needs two samples: take the delta between cached snapshots, so extra tabs don't shrink the window.
The first sample reads "not reported". Don't call `get_free_ram_gb`: on Windows it starts PowerShell.
Disk and card link stay out (D10).

## 8. File ownership

One owner per path. A trailing `/` means the folder; a `nobody` row inside it wins.

| Path | Owner |
|---|---|
| `agl/core/homeport_view.py` | A |
| `agl/core/requests.py` | A |
| `agl/core/telemetry.py` | A |
| `agl/core/usage.py` | A |
| `agl/platform/homeport_server.py` | A |
| `agl/platform/homeport_log.py` | A |
| `agl/platform/relay_server.py` | A |
| `agl/platform/gpu.py` | A |
| `agl/platform/hardware.py` | A |
| `agl/platform/sysload.py` | A |
| `agl/app/homeport_serve.py` | A |
| `agl/app/homeport_facts.py` | A |
| `agl/core/home_chat.py` | B |
| `agl/core/chat_stream.py` | B |
| `agl/core/chat_memory.py` | B |
| `agl/app/home_chat.py` | B |
| `agl/app/home_chat_http.py` | B |
| `agl/app/homeport_actions.py` | B |
| `agl/core/homeport_commands.py` | B |
| `agl/platform/home_chat_model.py` | B |
| `agl/platform/home_chat_store.py` | B |
| `agl/platform/chat_db.py` | B |
| `agl/ui/homeport_web/` | C |
| `agl/ui/homeport_web/models/island.glb` | nobody |
| `agl/ui/homeport_web/scene/island-view.js` | C |
| `assets/island/play.js` | C |
| `agl/core/relay_trim.py` | nobody |
| `tests/test_relay.py` | nobody |
| `agl/core/redesign_seams.py` | nobody |
| `tests/test_redesign_contract.py` | nobody |
| `README.md` | coordinator |
| `docs/` | coordinator |
| `docs/screenshots/` | coordinator |
| `tests/e2e_redesign.py` | coordinator |
| `site/` | coordinator |

The two island files change for one thing only: stop drawing while off screen or the tab is hidden (spec
rule 3). Edit `play.js`, then rebuild `island-view.js` from it. Pinned by `tests/test_island_script.py`,
`tests/test_build_r_lane_a.py:62-68` and `tests/test_homeport_web.py:25`.
`coordinator` rows are wave 2 work. `tests/e2e_redesign.py` is the browser test with its fake Ollama.

`nobody` = frozen for the lanes (PR 387 holds the relay trim files). A new module belongs to the lane that needs
it; tell the architect so it lands in this table. `events` payload = `homeport_view.py` + `homeport_server.py`,
both lane A.

## 9. Tests that pin today's layout or shape

| Test | Pins | Owner |
|---|---|---|
| `tests/test_homeport_web.py` | file list, index slots, island, motion | C |
| `tests/test_homeport_web_box3.py` | timeline, inspector, command bar files and styles | C |
| `tests/test_home_chat_ui.py` | `home-chat.js` and CSS internals | C |
| `tests/test_island_script.py` | `tokens.css` | C |
| `tests/test_homeport_final.py` | `shell/main.js` text | C |
| `tests/test_brand.py` | header mark in `index.html` | C |
| `tests/test_build_r_lane_a.py` | island player and `home-chat.js` text | C |
| `tests/test_thinking_display.py` | page text for thinking | C |
| `tests/test_windows_guards.py` | page JS text | C |
| `tests/test_homeport_commands.py` | switch and other command decisions | B |
| `tests/test_homeport_command_wiring.py` | command wiring | B |
| `tests/test_homeport_actions.py` | action replies | B |
| `tests/test_homeport_view.py` | view keys, `budget` (additive keeps it green) | A |
| `tests/test_homeport_snapshot.py` | snapshot key set | A |
| `tests/test_homeport_log.py` | `homeport_log.KEYS` | A |
| `tests/test_home_chat.py` | backend, plus some page asserts | B |
| `tests/test_home_chat_facts.py` | backend, plus some page asserts | B |
| `tests/test_home_chat_forget_notice.py` | notice, plus `home-chat.css` | B |

Page asserts inside lane B's three files: C leaves them alone and reports what breaks; the coordinator fixes
them at wave 2. Each owner changes a pinned assert in the same commit as the code and says why in the PR.
