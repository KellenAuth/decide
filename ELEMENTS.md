# Elements

Every part of /decide that can be chosen differently, with all its values. This includes values that aren't
in use, so any of them can be switched back on and measured. The active values are in `variant.toml`, and the
reasons are in `decisions/`.

**Independent** elements change one thing and can be flipped as a switch on `main`. **Coupled** elements
only make sense together with another element's value. A new combination of those needs prompts or code to
change together, so it goes on its own `variant/<name>` branch (see README, "Branches").

| element | values | now | kind | notes |
|---|---|---|---|---|
| `mediator.arms` | `hybrid`, `pull-only`, `off` | A/B `hybrid` vs `pull-only` | coupled with stage 1 | `pull-only` skips the strip; `off` is the pre-2026-12-05 pipeline |
| `mediator.separate_agent` | `true`, `false` | `true` | coupled with `arms` != off | `false`: the calling session answers, which anchors it ("a question encodes a hypothesis") |
| `mediator.strip_every_answer` | `true`, `false` | `true` | independent | `false`: the mediator may quote opinions from the source |
| `mediator.no_bulk` | `true`, `false` | `false` | independent | caps answers at 150 words, one question at a time, refuses dumps |
| `mediator.budget` | `true`, `false` | `false` | independent | 3 rounds of up to 5 questions |
| `mediator.log` | `true`, `false` | `true` | independent | `mediator-log.md` in the case folder |
| `mediator.fresh_decider` | `true`, `false` | `true` | coupled with `arms` != off | E1's evict arm: the asker's questions never reach the final decider |
| `forecast.claim` | `met_without_kellen` | it | independent | graded from `_decide/resolutions.jsonl` |
| `forecast.horizon` | any `Nd` | `30d` | independent | when an ungraded forecast shows as overdue |
| `forecast.grader` | `kellen`, `agent-then-batch`, `agent-only` | `kellen` | independent | only `kellen` is built; the others are on record |
| `forecast.store` | `forecast-ledger`, `own-script` | `forecast-ledger` | independent | only `forecast-ledger` is built |
| `ledger.home` | vault `_decide/`, `~/.claude/review-work/decisions/` | vault | independent | the vault is in git and backed up |
| `ledger.backfill` | `none`, `json-only`, `all` | `none` | independent | not built; would import past cases without forecasts |
| `evals.enabled` | `lean-guess`, `stability`, `order-shuffle` | all three | independent | the outcome eval is always on |
| `evals.cadence` | `weekly`, `on-change` | `weekly` | independent | waits for a model name in `evals/eval.toml` |
| `loops.scope` | `skill-first`, `ledger-now`, `all-now` | `ledger-now` | independent | loopd lives in `~/Projects/loops` (decision 0002) |
| `loops.arm` | `off`, `hybrid`, `pull-only` | `off` | coupled with loopd's pipeline | set in loopd's code; the other two need mediator rounds in loopd |
| `loops.intent` | the loop's brief (prompt; build source note for builder), thesis line | brief | independent | set in loopd's code; not built: thesis line |
| `loops.intent_grouping` | `per-case`, `per-loop-week` | `per-case` | independent | set in loopd's code; one grade card per case |
| `loops.forecast_gate` | `metric`, `check` | `metric` | independent | set in loopd's code; `check` would turn a bad forecast into an open decision |
| `evals.model_source` | `match-both`, `run-eval-flag` | `match-both` | coupled with `run_eval.py` | loopd's `decide-eval` table and `evals/eval.toml` must name the same model |
| `evals.runner` | by hand, loopd `decide-eval` (weekly) | loopd, draft (off) | independent | on once Kellen pastes the table and names the model |
| `output.elements` | `off`, `multi-question`, `all` | `multi-question` | independent | decision 0003: the decider writes couplings to `elements.json`; `record` renders `elements.md` |
| `output.project_file` | `<repo>/ELEMENTS.md`, `docs/ELEMENTS.md`, a section in the main doc | `<repo>/ELEMENTS.md` (vault: `projects/<name>/ELEMENTS.md`, `<slug>-elements.md` beside an idea) | independent | decision 0003; passed per case with `new-case --project` |

## Fixed parts (not elements yet)

- Stage 1 is the `neutral-research` agent, and its rules are unchanged.
- The decider never sees `context.md`, `intent.md` or the strip's audit log. `decide_ledger.py prep` writes
  `evidence.decider.md` without it, which matches loopd's `without_audit_log`.
- The parent passes only file paths between asker and mediator, and never opens the questions or answers.
- No model override anywhere. The model is the one Kellen chose for the session or named in a config.
