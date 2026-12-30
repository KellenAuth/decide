# decide

Kellen's `/decide` pipeline: the skill, its agents, the ledger and the evals, kept on record so every design
choice can be re-chosen when the numbers say so.

1. **Strip.** `neutral-research` turns the raw context into neutral claims and data.
2. **Ask.** The decider asks the **mediator** for any detail it needs. The mediator is the only agent that
   reads the raw context, and it answers in neutral facts with line references, never anyone's lean. The
   caller passes file paths only, so its own context stays small and unanchored.
3. **Decide.** A fresh decider that never asked anything picks from the evidence plus the mediator's answers.
4. **Record.** One ledger row per question: question, options, pick, full reasoning, and one forecast,
   `met_without_kellen`. That's the probability that the end product still satisfies Kellen's original brain
   dump without him having to step in.
   A case with more than one question also gets an **elements** file: each question with all its options,
   the value in use, and which picks depend on which. The same block is kept in the project's own
   `ELEMENTS.md`, so the choices live with the project and other combinations can be tried (decision 0003).
5. **Grade.** Kellen grades each brain dump himself once its end product lands. That outcome is the eval.

The idea for 2–3 is the "inverse handoff" in the vault (`projects/psck/v2-roadmap-2026-08-19.md`). The choices
behind this version are in `decisions/0001-*`.

## Layout

| path | what |
|---|---|
| `skill/SKILL.md` | the skill, installed to `~/.claude/skills/decide/` |
| `agents/` | `neutral-research`, `decision-maker`, `decide-mediator`, `lean-guesser`, installed to `~/.claude/agents/` |
| `variant.toml` | the active combination of elements on this branch |
| `ELEMENTS.md` | every element and all its values, including ones not in use |
| `decisions/` | append-only notes: what was chosen, what wasn't, and why |
| `scripts/decide_ledger.py` | case setup, ledger rows, sealed forecasts, grading, per-arm report (no model calls) |
| `scripts/install.sh` | back up and install from `main`; `--check` shows drift |
| `evals/run_eval.py` | paid diagnostics on past cases: lean-guess, stability, order shuffle, mediator A/B |

Data lives outside the repo. Case folders are in `~/.claude/review-work/decisions/`. The ledger,
forecasts, grades and brain dumps are in the vault, `~/Projects/vault/_decide/` (in git, backed up). Forecasts
are sealed with forecast-ledger (`~/Projects/builds/forecast-ledger`, claim `met_without_kellen`).

**No case material goes in this repo.** Case folders hold raw context, including private design work,
which stays off GitHub until its charter's conditions are met. Eval case lists and raw eval outputs are
gitignored. Only the summaries' numbers are committed.

## Install

```bash
scripts/install.sh --check   # what differs between the repo and ~/.claude
scripts/install.sh           # backs up the installed copies, then copies from main
```

loopd pastes `~/.claude/agents/decision-maker.md` and `neutral-research.md` into its headless /decide steps,
so an install reaches the loops too. The decider's new sections only switch on when a caller asks for them
("Mediator channel open", "Forecast requested", "Elements requested"). loopd's runs ask for neither, so they behave as before. Keep it
that way until loopd is changed on purpose (`variant.toml` `[loops] scope`).

## Elements, switches and branches

- An **independent** element (it changes one thing) is a switch in `variant.toml` on `main`, such as
  `mediator.no_bulk` or `mediator.budget`.
- **Live A/B.** `mediator.arms` holds more than one arm, so each new case is assigned an arm at random
  (`decide_ledger.py new-case`). Every ledger row and forecast records its arm and the repo commit, and
  `decide_ledger.py report` splits the met-without-Kellen rate and Brier score by arm.
- A **coupled** combination needs prompts or code to change together, so it goes on a branch named
  `variant/<name>`. Its own `variant.toml` names it. Test it in a worktree and never switch branches in the
  main checkout, because the installed skill reads `~/Projects/decide/variant.toml`:

  ```bash
  git worktree add ../decide-worktrees/<name> -b variant/<name>
  cd ../decide-worktrees/<name> && python3 evals/run_eval.py plan
  ```

  The eval harness uses the agents of the checkout it runs from, so a branch is measured with its own prompts.
  `evals/results/raw/` is gitignored, so move anything you want to keep out of a worktree before removing it.
- **Re-choosing.** Write `decisions/NNNN-*.md` with the numbers that justify the change and what it supersedes,
  change `variant.toml` (or merge the winning branch), then run `scripts/install.sh`.

## Evals

The main eval costs nothing to run. It's the share of brain dumps met without Kellen, and whether the decider's
`p` was calibrated:

```bash
python3 scripts/decide_ledger.py due                    # what's waiting for a grade
python3 scripts/decide_ledger.py grade-page /tmp/g.html # a checkpoint page to grade them
python3 scripts/decide_ledger.py report                 # per arm: decided, graded, met w/o Kellen, mean p, Brier, overrides
```

Paid diagnostics (`evals/run_eval.py`; set the model in `evals/eval.toml`, which has no default):

- **lean-guess**: can a fresh agent tell which option the author favored from the stripped evidence, or from
  the mediator's answers? Better than chance means bias got through.
- **stability**: does the same evidence give the same pick 3 times out of 3?
- **order-shuffle**: does reversing and relabeling the options change the pick?
- **ab**: the hybrid and pull-only arms side by side on the same cases: rounds, questions, agreement with each
  other and with Kellen's recorded picks, and the lean in each arm's answers.

`run_eval.py plan` prints the number of calls first. `run --yes` makes them. The decider costs measured on
2026-12-03 were 30–55k tokens per small-case call. Weekly scheduling waits for Kellen to name the model.

## Tests

```bash
uv run pytest -q
```
