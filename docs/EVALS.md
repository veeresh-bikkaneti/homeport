# Evals: can a local model really edit your files?

We all love a model that *says* it fixed the bug. This suite checks whether it did. Ten small coding tasks, each with a hidden check that the agent never gets to see, run against your own Ollama model.

## What is in the box

| Folder or file | What it is |
|---|---|
| `evals/edit_suite/T1` to `T10` | `start/` (what the agent gets), `task.txt` (what it is asked), `oracle/check.py` (the hidden check), `oracle/reference/` (one correct answer) |
| `scripts/edit_eval.py` | The driver: selftest, trial runs, summary |
| `agl/core/eval_score.py` | Pure scoring and failure classes |

Two arms take the same task text:

- **Arm A**: the bare SDK, default tools and policy. No Homeport prompt, no memory.
- **Arm B**: `code_agent.py`, the way you would run Homeport yourself.

(Careful: `tests/prompts/usefulness-eval.md` uses the letters the other way round. Here A is the bare SDK.)

## Run it

First make sure the checks themselves are honest. No model needed, a few seconds:

```
python scripts/edit_eval.py --selftest
```

Every task must fail on the untouched files and pass with the reference. A check that passes on untouched files is only saying "true equals true".

Then the real thing:

```
python scripts/edit_eval.py --arms A,B --model qwen2.5:14b-ctx16k --trials 3 --out path/to/run
python scripts/edit_eval.py --summary --out path/to/run
```

That is 60 trials, one at a time, so go make tea (maybe a few). Each trial has a 600 second timeout (`--timeout`). If it stops half way, run the same command again: only the missing trials run. Point `--out` at a folder outside your project, and leave that folder and the checkout alone while it runs, because any change there is counted as an "outside write".

## Reading the results

Each line of `results.jsonl` is one trial: pass or fail, seconds, files touched, tool calls, and a failure class (`no_tool_call`, `wrong_tool_or_argument`, `refused_overwrite`, `file_emptied`, `truncated`, `wrong_content`, `timeout`, `crash`, `unknown`). When the evidence does not show why, it says `unknown`. We would rather shrug than guess.

## What it cannot see

- Writes outside the run folder and the checkout are not detected.
- `truncated` needs a finish reason that the SDK does not save, so it does not show up today.
- Ten tiny tasks are a smoke test of editing skill, not a verdict on your model. Encouraging or not, treat one run as one sample.

## Multi-file tasks with /steps (2026-12-26, gpt-oss:20b-ctx16k)

Tasks T7 to T10, 3 trials each, main 6c1b3cc. Plan accepted, no test command, no retries, shell commands declined.

| Task | One-shot passes | /steps passes |
|---|---|---|
| T7 to T10 total | 3 of 12 | 4 of 12 (T8 1, T9 3, T7 0, T10 0) |

All 8 failures stopped at a failed step check. 2 of the 4 passes were also stopped by the check, although the hidden oracle then passed them. The arm moves `.agl/` out of the workspace before the oracle, since its notes quote the task.
