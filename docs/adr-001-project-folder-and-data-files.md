# ADR-001: One owner for "the project folder" and for Homeport's data files

**Status:** Proposed
**Date:** 2026-12-13
**Deciders:** veeresh

## Context

A black-box run of PR 180 found two failures with the same shape: one fact, kept in two places that drifted apart. Nobody was careless here. Each half looked right from inside its own file.

**The project folder.** `/steps` writes the checkpoint under the shell's workspace (#94). `handoff --from-checkpoint` reads it from the git root of the current folder (#104). In your own project those are the same folder. In a plain `run.bat`, the workspace is `workspace/` inside the Homeport repo, so they are not.

**The data files.** Home Chat stored personas from #148. Uninstall arrived a day later (PR 158) and never listed them. #170 then stopped uninstall removing a data folder it did not create, because `HOMEPORT_HOME` pointed at a user profile could have wiped it. That was the right fix, and it left a three-name list to maintain by hand. #178 added a start log without touching the list. README still says the data folder is removed.

Constraints: never delete a file Homeport did not make (#170), and `app` cannot import `platform`.

## Decision 1: where is the project?

| Option | How it works | For | Against |
|---|---|---|---|
| A. One resolver | `/steps`, the stage 4 offer and handoff call one function for the project folder | One answer everywhere; the next feature copies the right one | Touches three callers; handoff must learn the Homeport-repo case |
| B. Handoff looks twice | Git root first, then `workspace/` | Small change | Two checkpoints can both exist, and the stale one can win |
| C. `handoff --workspace` | The user says which | No guessing | The plain README command still fails |

**Proposed: A.** B is the quick patch, and it keeps the two owners.

## Decision 2: what does uninstall do with chats?

| Option | How it works | For | Against |
|---|---|---|---|
| A. Remove all of Homeport's data | Personas, cache, logs and state join the list | Matches the README | One `y` deletes family chats and facts, with no way back |
| B. Keep chats, say so | Remove cache, logs and state. Name `personas/`, its path and how to delete it | Nothing precious is lost by surprise; the screen tells the truth | README needs a line; chats stay on a shared PC unless removed |
| C. Leave as is, fix README | Docs only | No code change | Logs and cache still pile up unmentioned |

**Proposed: B**, with a `--remove-chats` flag only if someone asks for it.

## Consequences

- Easier: a new data file has one obvious place to register, and `tests/test_uninstall_data_folder.py` fails if it doesn't.
- Harder: that test reads source for `<data folder> / name`. A writer handed the folder as a parameter slips past it. A single registry module in `core` would close the gap, at the cost of moving every writer's file name.
- Revisit: the registry, if the test misses one.

## Action items

1. [ ] Owner picks an option for each decision.
2. [ ] Implement, shrinking `LEFT_BEHIND` in the test as entries are handled.
3. [ ] Update README "Updating, and uninstalling".
