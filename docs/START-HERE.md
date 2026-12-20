# Dec 4 swarm brief (internal)

This is an internal swarm brief from Dec 4, 2026. It is not setup documentation. If you are new to Homeport, read `ZERO_TO_CODING.md` (the start-to-finish guide) or `README.md` instead.

You are Claude Code in Veeresh's homeport repo (previously named antigravity-local). This brief holds one job. Read it all before you act. Treat its branch, SHA and worktree details as a Dec 2026 snapshot, not the current state of the repo.

## Where the companion files live

The three companion files below are not in `docs/`. They live in the archived Dec 04 swarm folder, extracted at `.claude-tmp/dec04-zip/dec04/`. That folder is local only (git ignores `.claude-tmp/`). `docs/swarm-dec04.zip` holds the same files under `dec04/`; it is local only too and no longer in git (Dec 20). `.ai-context/dec04/` holds different, later Dec 04 notes (`.ai-context/dec04/relay-hardening.md`, `.ai-context/dec04/swarm-root-scripts.md`, `.ai-context/dec04/swarm-security-hardening.md`, `.ai-context/dec04/pr126-finish-1-8.md`), not these three.

1. `START-HERE.md` (this file): what to do and in what order.
2. `.claude-tmp/dec04-zip/dec04/swarm-three-lanes.md`: the job. Lanes, file ownership, boxes, gates, hand-back. It wins over anything here.
3. `.claude-tmp/dec04-zip/dec04/fix-video-game.md`: lane A's full brief. The lane brief points to it as dec04/fix-video-game.md; that dec04 folder is the archive folder above.
4. `.claude-tmp/dec04-zip/dec04/architecture-audit-2026-12-04.md`: the evidence pack for lane B and the council. Findings 1, 2 and 5 are lane B; finding 3 is lane C.

## The nine fields (AGENTS.md spawn template)
- **GOAL:** deliver the three lanes in swarm-three-lanes.md as two draft PRs that pass every gate.
- **SCOPE:** write only the files each lane owns (see "File ownership" in swarm-three-lanes.md). Worktrees: `.worktrees/site-video-game` (branch `fix/site-video-game`, PR 1) and `.worktrees/layer-seams` (branch `refactor/layer-seams`, PR 2). Both start from main `3f1068c`; if origin/main has moved, start from origin/main and say so.
- **CONTEXT:** the `path:line` pointers in swarm-three-lanes.md and the audit file. All were checked on `3f1068c` on Dec 4.
- **ACCEPTANCE:** each box's one-line test in swarm-three-lanes.md; the Gates section passes for each PR.
- **VERIFY:** the exact commands in the Gates section of swarm-three-lanes.md.
- **TIMEBOX:** total cap 600k cumulative billed tokens (lane A 300k, lanes B and C 300k); estimate about 400k. Per seat 60k. State the caps and your estimate first. Stop and ask Veeresh before any lane passes its cap. On expiry, return what you have with the branch and head SHA.
- **FORBIDDEN:** merge, rebase, force push, `git merge`; edits to `AGENTS.md` or the local CONTEXT_MEMORY.md notes; AI trailers; the banned word (s-t-r-a-t-a); committing _measure_mockup.py, tokmon.py, the homeport zip, `site/public/media/brag.*`, or anything in `.ai-context/`.
- **REPORT:** per PR: status, branch, full head SHA, commands run with pass or fail, deviations, tokens and cost. Use pstack:teach and i-have-adhd: one-sentence answer, 3 to 5 bullets with the key fact in bold, one question.
- **STANDING:** AGENTS.md rules apply, including R1 (read the local CONTEXT_MEMORY.md notes first, when they exist), R19 and R20 (no secrets anywhere).

## Order of work
1. Read `AGENTS.md`, the local CONTEXT_MEMORY.md notes if present, then the three companion files listed above.
2. Say the caps, your estimate and the lane plan in a few lines. Then start without waiting.
3. Lane A: create its worktree and ask Veeresh the A1 question (brag.mp4, brag.jpg and his uncommitted `site/index.html`). While you wait, do Parts B and C of fix-video-game.md.
4. Lanes B and C at the same time, in `.worktrees/layer-seams`, on seats using cheaper models. The main session plans, integrates and verifies.
5. Run the gates once per PR at the end. Push, open each PR as a draft, and hand back the merge lines from swarm-three-lanes.md. Veeresh merges.

Method for every lane: pstack (sharpen, statechart, swarm, architect, arena, how, tdd narrow regression only), dyl-stack (`/dyl-mode`, principle-the-algorithm, `/dyl-review` before handoff), a Council Panel on cheaper models, unslop on every changed sentence. Never name a model; say "cheaper models". Tag every claim tested or inferred.
