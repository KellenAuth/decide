---
id: 0002
date: 2026-12-05
status: adopted
decided_by: Kellen, on a checkpoint page (approve, about 2026-12-05T21:04Z)
supersedes: 0001, choice 9 only (loopd's /decide steps)
---

# 0002: loopd's /decide steps go into the ledger; the paid evals get a weekly loop

Append-only. A later choice gets a new note that names this one in `supersedes`; this note is never edited.

## What changed, and where

The code is in `~/Projects/loops` (loopd), branch `loopd-decide-ledger` (commit 61767d5), merged into its live
branch `decide-loops` as d5c7075. That repo has no remote, so this note is the GitHub record of the choices.
loopd's README ("Decisions: /decide inside loops", item 7, and "decide-eval") describes the behaviour.

- After a loop's decide step passes, loopd files the case with `scripts/decide_ledger.py`: it writes
  `intent.md`, then runs `new-case <case> --arm off`, then `record <case> --source loop:<loop>`. A failed record
  is logged and notified and never fails the loop run.
- loopd's decide prompt says "Forecast requested", so the decider writes `forecast.json` (`agents/decision-maker.md`,
  "Optional modes"), and `record` seals it as `met_without_kellen`, tier A.
- `decide-eval` runs `evals/run_eval.py run --yes` weekly under loopd's governor (gate, lock, make-up runs, a stop
  on usage, PAUSE or a timeout). It is not live: its table is in `loops.decide-eval.draft.toml` with a blank model.

## His note on the page (word for word)

> Again I set up GitHub so all these decision should be kept somewhere to be looked at and tweaked with other
> options definitely if they are dependent of each other and multiple branches to test them all if it is not
> being effective

## The choices

Each line: the options, what was picked, and what Claude recommended. "Built" means it was in the reviewed diff
without its own question on the page; Kellen approved that part by ticking it.

1. **loopd's /decide steps** (supersedes 0001 choice 9). skill first, loopd later | loopd ledger rows now |
   everything now. **Now: loopd ledger rows now** (with the forecast). Asked for by Kellen's 12-05 session;
   approved on the page. The mediator arms are not in loopd.
2. **The arm for loop cases.** `off` (strip, then decide: loopd's pipeline as it stands) | `hybrid` | `pull-only`.
   **Built: `off`, forced** (`new-case --arm off`). The other two would need loopd to run mediator rounds.
3. **What `intent.md` holds for a loop case.** The skill says: the loop's or task's brief, with `source: brief` on
   the first line. **Built:** the loop's prompt, word for word (`prompts/<loop>.md`; `prompts/frontier-chair.md`
   for frontier, since the chair writes the cards /decide picks from); for builder forks, the build's
   `.build/source.md`, the note that started the build, with who queued it. Not offered: the loop's thesis line
   from `loops.toml`.
4. **How loop forecasts are grouped for grading.** The ledger grades every forecast that shares an intent with
   one answer. one card per case (the case name is on `intent.md`'s second line) | one card per loop per week.
   **Picked: one card per case.** Recommended: one card per case. Cost: since 11-21, 13 explorer and 4 accendo
   cases were decided, so roughly 15 to 20 cards per two weeks at that rate.
5. **Does a bad forecast gate the decision?** no, it's a scorecard metric (`metrics.forecast`), and the case is
   recorded without a forecast | yes, a check that turns the decision into an open one. **Built: no.** A
   `forecast.json` is copied into the case only if every question has a `p` from 0 to 1.
6. **How the eval loop gets its model.** `run_eval.py` reads it only from `evals/eval.toml`. Name it in both
   loopd's table and `eval.toml`, and loopd refuses unless they match | change `run_eval.py` to take the model
   from loopd. **Picked: name it in both places.** Recommended: both places (no change to this repo).
7. **Turning the eval loop on.** live now | draft table with a blank model. **Built: draft.** Kellen pastes the
   table into `loops.toml`, names the model there and in `evals/eval.toml`, writes `evals/cases.local.toml`, the
   thesis and the kill line, and runs `python3 loopd.py install`.

## Re-choosing these

- `variant.toml`'s `[loops] scope` now reads `ledger-now`. Nothing in this repo reads it; it records the state.
- Elements 2 to 7 live in loopd's code, not in `variant.toml`, so a different value is a change in
  `~/Projects/loops` (a local branch there; that repo has no remote) plus a new note here that supersedes this one.
- Loop rows are tagged `source: loop:<loop>` and `arm: off`, so `decide_ledger.py report` already splits them from
  hand-run cases, and outcome rates per loop can be compared once there are graded cases.
