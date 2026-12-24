# Product dashboard

The product level: what Homeport is for, how well each promise is evidenced, and the bets we are placing, in order.
The live site renders it as the Product page. One iteration at a time, with its swim lanes and review, is in
`docs/KANBAN.md` (the Iteration review archive page). A card names its goal in the Goal column there, and goal progress also counts the GitHub issues labelled `goal: G#`.
Last updated Dec 23, 2026.

## Product goal

The first three lines are the README's own words. The last three are the numbers a Product Goal needs and are not
decided yet, so the page shows them as OPEN until the owner sets them.

- Goal: One command takes you from nothing to a local coding agent you chose, on your own model, with your project context, so work keeps going when a cloud limit hits.
- Vision: Local AI coding as easy as starting a game, and never stuck on an old model.
- Mission: Bootstrap, pick, pull only with your yes, serve, wire any agent, keep shared memory current, and recommend upgrades, all in a guided wizard with plain, readable logs and an arcade feel.
- Measure: OPEN | owner to set a number, for example how long a new user takes to get a first file written by the agent on a fresh Windows PC (a suggestion, not a decision)
- Target date: OPEN | owner to set
- Kill criterion: OPEN | owner to set: we abandon or replace this goal if the measure has not moved by the target date

## Pillars

The four value pillars from `docs/PRODUCT_SPEC.md`, each with the honest state of its evidence: Measured (a number from an instrument), Tested (tests or recorded runs prove it works), Asserted (we believe it, nothing proves it) or Not measured.

- One command setup: Tested | The launcher guards and path checks run for real on a Windows runner (about 150 tests), and 17 narrated films cover every capability on one Windows PC. Linux and macOS have unit tests only.
- Zero-download scheduler: Not measured | It scans the Ollama inventory before offering a download. No measurement of how often it saves a download is recorded in the repo.
- Three-tier memory: Measured | One manual run on one laptop: a median of 1,877.4 ms for naive full-repo ingestion against 8.10 ms for memory retrieval, over 5 alternating runs. No general speedup is claimed.
- Local tool execution: Tested | The film pass saw the agent make a real tool call and write `todo.txt` with the right content, and tool calls survive the bigger-context copy. How often it finishes real coding tasks is not measured.

## Not measured yet

- How often it finishes real coding tasks (the usefulness evaluation, card N-02, has never been run).
- Speed against a plain model.
- Linux or macOS behavior beyond unit tests (card B-01).

## Goals

Each goal is a bet on the roadmap: Delivered, Now, Next or Later. Its progress counts the Done cards that name it in the Goal column of `docs/KANBAN.md`, plus the GitHub issues labelled `goal: G#`. The build fails if a goal marked Delivered has a card in `docs/KANBAN.md` that is not Done. The Later goals group existing backlog cards and are drafts for the owner to reshape.

- G1: Refuse system folders | Delivered | Installs inside Windows or Program Files are refused, in every launcher
- G2: Clean uninstall | Delivered | One command previews, asks, and never touches `workspace/`
- G3: Tool calls keep working | Delivered | Tool calls survive the bigger-context copy, and raw ones get a hint
- G4: Home Chat: how to turn on | Delivered | The Home Chat page tells you how to turn it on instead of looking active
- G5: Provable on Windows | Delivered | Windows-only behavior is tested for real on CI
- G6: End-to-end proof | Now | Prompts written and films shot, then the run itself on a fresh Windows clone
- G7: Prove it is worth using | Next | The usefulness evaluation says whether it finishes real tasks
- G8: Friendly first run | Later | Novice surfaces never show a raw traceback, and `doctor` shows the loaded model's live window
- G9: Trustworthy output and fit | Later | Terminal escape codes, `HANDOFF.md` contents and model-fit claims are safe and true
- G10: Healthy delivery pipeline | Later | CI breadth, releases, the project board, path checks and the site gate stay healthy

## Values

The three promises on the site's home page. Each one names the test that proves it, so a reader can check it.

- It stays here: Your code and your prompts go to a model on your own computer. Setup needs no cloud account and no API key. | tests/test_offline.py refuses other hosts when the offline switch is on
- It tells you when it fails: If a task writes no file, the tool says so instead of reporting success. The limits are on this page, with numbers. | tests/test_task_report.py: a task that writes nothing is not reported completed
- It starts small: One command sets it up, or run one Docker image. Both pick a free port, so nothing fights with what you already run. | tests/test_port_probe.py: a port that answers is skipped

## Decisions

Newest last. Format: `Date: what we decided | why | revisit when`.

- Dec 10, 2026: The board's charts are goal channels and a tide table; no burnup or velocity chart | Cards carry no closed dates and the iteration is two days, so either chart would be invented | when cards get a closed date, or after three iterations
- Dec 10, 2026: A card belongs to at most one goal, set in the Goal column | Goal progress stays countable from the card table, with no second source to keep in sync | if a card truly serves two goals
- Dec 10, 2026: Cards are typed Story, Bug, Task or Spike, like Jira | The owner asked for a Jira or Azure DevOps look, and the type changes how a card is read | if no one uses the type to decide anything
- Dec 10, 2026: The product level and the iteration level are separate pages | The lean loop keeps the Product Goal, roadmap and backlog apart from one iteration's goal, swim lanes and review; one page was mixing them | if the two pages are never opened together
- Dec 23, 2026: The dark home theme is the site theme, and the audience is beginners running a local agent | the owner's call (owner, 2026-12-23) | when the theme or the audience changes
- Dec 24, 2026: The board wears the site theme and gains a backlog, a summary and filters; every page takes its header and footer from the home page | The light mockup look read as a separate site, and four different menus made it easy to get lost | if a page needs a menu of its own
