# Iteration board

The cards of the first iteration (closed) and the markdown product backlog, kept as a markdown table so anyone can edit
it on GitHub. The live site renders it as the Iteration review archive page (`iteration.html`: its goal, swim lanes,
statuses and delivery phases) and uses the same cards for the backlog on the Product page. Current work is not here:
it lives on the live Board page, which reads GitHub Issues (stories labelled `story`, their sub-issues as tasks). The product level, meaning the Product Goal, the roadmap and the decisions, is in
`docs/ROADMAP.md`. GitHub Projects is not set up yet: the `gh` login works for pull requests but lacks the project
scope (`gh auth refresh -s project` adds it).
Last updated Dec 23, 2026, with the console font (#312) and model menu (#313) fixes, in review. Open work for 1.4.1 and after is on the live Board page.

How to read it: a card lives in one lane, has one status, and sits in one phase of the delivery cycle (Plan, Design,
Build, Test, Release, Operate). Iter is the iteration the card belongs to, or `-` while it is only in the product
backlog. Size is relative effort for one focused PR (S, M or L). Type is Story, Bug, Task or Spike, and Goal ties a
card to a goal in `docs/ROADMAP.md` (or `-`). Move a card by changing its Status cell.

## Iteration

- Number: 1
- Status: Closed
- Dates: Dec 9 to Dec 10, 2026
- Goal: Fix the four reported install and chat problems, and make the fixes provable on Windows CI.

## Metrics

- Unit tests: 2,000+ | asserted floor; the whole suite runs on every pull request
- Windows CI tests: ~150 | asserted; launcher and path guards run for real on a Windows runner

## Definition of done

- Tests are added or updated in the same pull request, and green on CI (ubuntu, docker and Windows).
- Features and refactors get an independent review of the diff before they are marked ready.
- The owner merges. Agents never merge.
- Docs and the tech debt ledger are updated where behavior or debt changed.

## Review

Iteration 1, reviewed Dec 10, 2026. The goal was met: all ten cards are Done.

- Went well: The Windows CI job now runs the launcher and path guards for real (D-06). Before it, four review passes each found a different Windows bug by hand.
- Went badly: Workers ran well over their token estimates. A review seat estimated at 10k tokens cost 57k, and the path-guard refactor worker cost 275k against about 80k.
- Went badly: PR 160 merged a minute before a follow-up commit reached its branch, so that commit was left behind.
- Change: Budget a review seat at about 50k tokens and split a multi-file refactor worker in two. Push a PR's last edit before calling it ready, and check the head SHA on GitHub before the merge word.

## Cards

| ID | Iter | Lane | Phase | Status | Size | Type | Goal | Card | Proof |
|---|---|---|---|---|---|---|---|---|---|
| D-01 | 1 | Platform | Build | Done | L | Bug | G1 | **Windows install guard.** System folders are refused, with clone-from-home steps, in every launcher | PR 158, 163 |
| D-02 | 1 | Product | Build | Done | M | Story | G2 | **Clean uninstall.** `python run.py --uninstall` previews, asks, and always keeps `workspace/` | PR 158 |
| D-03 | 1 | Product | Build | Done | M | Bug | G3 | **Tool calls survive the bigger-context copy.** The base chat template carries over, and raw tool text gets a hint in bare, fenced and tagged forms | PR 158, 161 |
| D-04 | 1 | Product | Build | Done | S | Bug | G4 | **Home Chat page says how to turn it on** instead of looking active | PR 158 |
| D-05 | 1 | Debt | Build | Done | M | Task | G1 | **One path-under-root check** replaces four copies, and fixed two bugs (Program Files, drive roots) | PR 163 |
| D-06 | 1 | Platform | Release | Done | M | Task | G5 | **Windows CI job.** Windows-only tests now run for real instead of being skipped | PR 159, 163 |
| D-07 | 1 | Quality | Test | Done | L | Task | G6 | **Blackbox film pass.** 17 films of every capability, two re-shot after the guard fix | local films |
| D-08 | 1 | Quality | Plan | Done | S | Task | G6 | **Tester prompts** for the blackbox run and the usefulness evaluation | PR 164 |
| D-09 | 1 | Docs | Operate | Done | S | Task | - | **Tech debt ledger and board refreshed** | PR 165 |
| R-01 | 1 | Docs | Operate | Done | M | Story | - | **This dashboard** on the live site: swim lanes, statuses and SDLC phases | PR 166, 167 |
| N-01 | - | Quality | Test | Ready | L | Task | G6 | **Run the blackbox end-to-end prompt.** About 60 cases, roughly 3 hours of agent time, never run | `tests/prompts/blackbox-e2e.md` |
| N-02 | - | Quality | Test | Ready | L | Task | G7 | **Run the usefulness evaluation.** 12 tasks, 4 traps and a chat rubric, roughly 6 hours | `tests/prompts/usefulness-eval.md` |
| N-03 | - | Quality | Test | Ready | S | Spike | G6 | **Try the model from the bug report**, `qwen2.5-coder:14b-ctx32k`. Never run | ledger |
| N-04 | - | Product | Build | Ready | S | Bug | G6 | **Startup warning on fresh Windows clones.** "Homeport didn't come up in time" prints because startup waits only 10 seconds | ledger |
| N-05 | - | Product | Build | Done | S | Bug | G6 | **Setup demo needs about a 16k window** to write `index.html`. Kept as a limit: the README and the Windows guide say so | PR 302 |
| B-01 | - | Quality | Test | Backlog | M | Task | G6 | **Smoke-test Linux and macOS.** Unit tests only today | none yet |
| B-02 | - | Quality | Test | Backlog | M | Task | G10 | **Windows CI beyond a chosen set.** About 150 of roughly 2,050 tests run there | ledger |
| B-03 | - | Product | Build | Backlog | M | Spike | G8 | **Novice-surface sweep.** Audit the remaining novice surfaces for raw tracebacks | none yet |
| B-04 | - | Product | Design | Backlog | M | Story | G8 | **General `doctor`.** Show the loaded model's live window | none yet |
| B-05 | - | Platform | Release | Done | S | Task | G10 | **Tag the next release** so fresh clones match main. v1.3.1 and v1.4.0 are tagged; 1.4.1 is issue #309 | tags v1.3.1, v1.4.0 |
| B-06 | - | Platform | Plan | Done | S | Task | G10 | **Real GitHub Projects board.** Replaced by the live Board page, which reads GitHub Issues; GitHub Projects is not used | `.github/workflows/board-rules.yml` |
| B-07 | - | Debt | Design | Backlog | M | Spike | G10 | **One containment helper?** Five other path checks answer a different question | ledger |
| B-08 | - | Debt | Build | Backlog | M | Bug | G9 | **Agent output safety.** `HANDOFF.md` contents and the demo page origin (RC-26, RC-24). Terminal escape codes (RC-25) are closed | ledger |
| B-09 | - | Debt | Build | Backlog | S | Bug | G9 | **Model fit leaves out the GPU's working reserve** before it picks a bigger window (RC-31). The KV cache part (RC-10) is closed | ledger, PR 235 |
| B-10 | - | Debt | Build | Done | S | Bug | G10 | **Site gate fails on main** for the phone guide "On this page" check. The pages build passes on main | pages run on c0f40fe |

## Testing

- The unit suite (2,000+ tests) and the docker end-to-end run on every pull request, on ubuntu.
- The Windows job runs the launcher and path-guard tests, `test_paths.py`, `test_agent_setup.py`, `test_project_memory.py` and `test_v122_shell.py` for real.
- Local end-to-end: `python tests/e2e.py local`. CI runs the docker one.
- Known gap: Windows CI covers a chosen set, not the whole suite. `check_test_moves` flags re-pointed assertion lines and needs a reviewer's judgment.

## History: earlier rounds, done

- Track A landed in PR #137: session-open fallback, both-converters test, 4,096 wording, untested auto-pick label, Windows shell detection, `--setup-doctor`.
- Enter on the model menu says "Keeping your pick". A piped or `--yes` run still says most capable.
- Two watch films. Setup: clone, .\run.bat, the model menu, the context line, one file at You >. Then a page walkthrough once the server is up: status, command, Home Chat, the Blender island, request path, timeline, details, budget, needs, and Harbor (create, chat, remember, forget, hard reset).
- Track C Home Chat later landed as the Fridge UI (PR #148). The old card is stale.

## History: review notes

- Track B docs consistency was on `docs/track-b-consistency` (PR #133, closed). Read that PR before reopening the card.

## History: done before that

- Typed `verify_claims` + first-session retry without tools (PR #123)
- LEVEL CLEAR / System Online only after the session opens (PR #123)
- Cmd vs PowerShell split in README and FIRST_RUN_WINDOWS (PR #123)
- `--serve` page labelled "Memory search / This is not chat" (PR #123)
