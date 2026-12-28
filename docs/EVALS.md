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

## The step check, four ways (2026-12-27, gpt-oss:20b-ctx16k)

Tasks T7 to T10, 3 trials each. We wanted 7 of 12 before changing how `/steps` behaves. Nothing got there, so nothing changed.

| Arm | What it does at a failed check | Passes | Check said no |
|---|---|---|---|
| S (2026-12-26) | stops | 4 of 12 | 7 of 24 |
| R1 | retries that step once | 3 of 12 | 8 of 20 |
| SKIP | skips it, only the oracle judges | 6 of 12 | 19 of 41 |
| CK2 | stops; the check also saw the whole task (not shipped) | 1 of 12 | - |

In SKIP, 14 of the check's "no" answers were in trials whose final files passed. That hints at a jumpy check, though a later step can also repair an earlier one.
Of the 34 failed `/steps` trials across the four arms, 19 had an Ollama HTTP 500 "error parsing tool call", 6 edited no file, 5 did part of the job, and 4 were the check reading the function name `pricing.price` as a file name. These were sorted by a script, not read one by one.

## Models for smaller cards (2026-12-27, one-shot)

| Model | All | Existing files | One-file (L1) | Multi-file (L2) | Calls tools |
|---|---|---|---|---|---|
| `qwen2.5:14b-ctx16k` | 8 of 30 | 5 of 21 | 4 of 18 | 4 of 12 | yes |
| `nanbeige4.1-3b` q4_k_m, 64K window | 2 of 5 (stopped early) | 2 of 4 | 1 of 3 | 1 of 2 | yes |

Both ran on the GPU alone (100%). A model counts as usable for a tier at 9 of 18 one-file passes. The `nanbeige` run was stopped after 5 of 30 trials, because 3 of them ran into the 10-minute limit, so it is only partly measured. The `qwen2.5:14b` row replaces the 10 of 30 from older code. Neither was shown to get there, so the picks did not change; they now say what was and was not measured.

## Unreadable tool calls (2026-12-27, gpt-oss:20b-ctx16k, one-shot)

Sometimes the model sends a tool call that Ollama can't parse, Ollama answers with a 500, and your task stops mid-flight. Could Homeport shrug it off? We ran tasks T7 to T10, 3 trials each, with Ollama 0.40.25 and SDK 0.1.23.

The bar, set before any trial: at most 3 of 12 trials ending on the error, and at least 2 more passes than the baseline.

| Arm | Passed | Trials ended by the error | 500s from the server |
|---|---|---|---|
| Nothing changed | 6 of 12 | 6 | 6 |
| `AGL_SDK_RETRY=1` | 3 of 12 | 8 | 8 |
| `AGL_TOOLCALL_RECOVER=1` | 7 of 12 | 0 | 5 |

`AGL_SDK_RETRY` has since been removed: it was measured to do nothing for this error.

**Nothing is switched on.** Recovery stopped every run-ending error (5 retries, none ran out), but it finished one pass short of the bar. Both switches were left off.

- The SDK's own retry settings never fire for this error: against a stub server they send one request.
- After the error the agent is dead and later messages come back empty, so recovery opens a fresh one. Homeport now does that even with the switch off, so your next message works.
- Of the 3 trials that needed a retry, 2 passed and 1 failed.
- 12 trials is a small sample. The baseline alone went from 3 of 12 and 2 of 12 on earlier days to 6 of 12 here.

| Raw text of the bad call | Nothing changed | SDK retry | Recovery |
|---|---|---|---|
| Broken JSON | 4 | 7 | 5 |
| Prose where JSON was expected | 1 | 2 | 0 |
| Garbled message header | 1 | 0 | 0 |

The SDK retry column adds to 9, not 8: one of its parse errors has no 500 line in the server log.

A retry starts a fresh agent, so in an interactive chat it forgets the earlier turns.

## Recovery on: the single-file and /steps check (2026-12-27, gpt-oss:20b-ctx16k)

Before turning recovery on for everyone, we checked it does no harm where things already work. Code `c5a38af`, `AGL_TOOLCALL_RECOVER=1`, Ollama 0.40.25. Both bars were set before any trial.

| Set | Passed | Bar | Retries | Trials with a retry that passed |
|---|---|---|---|---|
| One file, T1 to T6, 3 trials each | 18 of 18 | 16 of 18 | 2 | 2 of 2 |
| `/steps`, T7 to T10, 3 trials each | 3 of 12 | 4 of 12 | 9 | 2 of 5 |

No trial ran out of retries. **Recovery stays off:** `/steps` finished one pass short. The earlier `/steps` score was 4 of 12, and 12 trials is too few to say recovery caused the difference.

**Decision (2026-12-27):** Recovery is on by default in normal chat (single-file 18/18, multi-file 7/12 with no run ended by the error, against 6/12 without); `/steps` stays off (3/12, bar 4). One smoke trial (T7, switch unset) retried twice, hit the error a third time and failed, which is the limit working as built.

## Gemma 4 26B on LiteRT (2026-12-27, one-shot): not yet

Could a second engine, LiteRT instead of Ollama, give you Gemma 4 26B with working file edits? Good news first: it edits files, and it did well on the multi-file tasks. Less good: it is slow, and it missed the single-file bar. So the answer is "not yet".

The bars were set before any trial. 3 trials per task, 600 second timeout each.

| Set | Passed | Bar | Median time | gpt-oss:20b-ctx16k |
|---|---|---|---|---|
| One file, T1 to T6 | 14 of 18 | 16 of 18 | 219 s | 18 of 18, 27 s |
| Several files, T7 to T10 | 10 of 12 | 8 of 12 | 165 s | 7 of 12, time not compared |

The speed bar was "under 3x gpt-oss". Single-file came in at about 8x. Each trial loads the model from scratch, so a warm model should be quicker; we did not measure how much.

- **Failures:** T6 three times, T10 twice, T5 once. Two hit the 600 second timeout, one made no tool call, one used the wrong tool or argument, and two are `unknown`. The T6 and T10 failures never called an edit tool, only `run_command` and `view_file`.
- **Tool calls seen:** `run_command` 75, `view_file` 44, `write_to_file` 37, `replace_file_content` 10.
- **Card:** a 16 GB RTX 5000 Ada laptop GPU, `--litert-backend npu`, peak 15,846 of 16,376 MiB. Yes, that is a snug fit. The logs do not confirm which engine did the work underneath, and `gpu` was not tried.
- **Outside writes:** none detected.
- **Versions:** `google-antigravity` 0.1.24, `litert-lm-nightly` 0.22.0.dev20261226, `ai-edge-litert-sdk-nvidia-nightly` 2.6.0.dev20261226. Nightlies move fast, so your results may differ.

**Heads up if you try Gemma elsewhere:** Homeport switches every tool off for a model with "gemma" in its name (`agl/app/agent_code.py`). Arm L drops that switch for its own trials only; normal chat still has it.

### Run arm L yourself

Arm L is arm B (`code_agent.py`, one-shot) with LiteRT running the model. It needs a Python with the LiteRT packages above (a separate venv keeps the nightlies out of your way) and a `.litertlm` file of about 17 GB:

```
python scripts/edit_eval.py --arms L --model gemma-4-26B-A4B-it --litert-model path/to/model.litertlm --trials 3 --out path/to/run
```

One trial at a time, several minutes each, so this is more "long lunch" than "quick tea".

## Check on pick (2026-12-27, one live run each)

Since this date, picking a never-checked Ollama model runs the quick probe first, and tools go off only when Ollama says a model has none (or, with no answer, for `gemma2`).

| Model | Quick check | Seconds | Full suite | Agree? |
|---|---|---|---|---|
| `gpt-oss:20b-ctx16k` | pass | 25 | 20/30 | yes |
| `qwen2.5:14b-ctx16k` | pass | 20 | 8/30 | no: the quick check is far more lenient |
| `qwen2.5-coder:14b` | fail, tool call written as plain text | 18 | no tool call in 30/30 | yes |
| `gemma2:27b` | fail, no tool support | 4 | no tools | yes |

## Dec 28: notes from lane 1

- **Asking the model to use `replace_file_content` (#350):** already measured (closed PR 351: 5/21 for qwen2.5:14b; gpt-oss 8/21 against 12/21 without) and rejected. We're not rebuilding it.
- **`qwen2.5-coder:14b` at 32K (#317):** the 30 of 30 "no tool call" trials above ran at **32768**, not 16K (15 GB, 7%/93% CPU/GPU). So the bigger window didn't rescue it. The 32K copy fails the quick check too (tool call written as text).
- **Quick check on the 32K copy (2026-12-28):** `qwen2.5-coder:14b-ctx32k` **fails**: no structured tool call, it wrote the call out as plain text (47 s, 32768 loaded). Same result as the 16K copy, so the window was never the problem. Pick another model for agent work.
- **Warm Gemma 4 (LiteRT):** `scripts/edit_eval_litert_warm.py` loads the engine once and gives each trial a fresh conversation. Engine load took 40.3 s (one load). All 18 single-file trials (T1 to T6, three each) finished: **12 of 18 passed, median 171 s a trial**. Cold was 14 of 18 at 219 s, and gpt-oss 18 of 18 at 27 s. So warming saves some seconds but nowhere near enough, and the answer is still "not yet". (T6 failed all three, and T3 two of three.)
