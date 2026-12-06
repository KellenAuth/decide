---
name: decide
description: Route a design or next-steps decision through Kellen's pipeline — neutral-research strips the context, a decider asks a bias-checking mediator for any detail it needs (the mediator alone holds the raw context), a clean-room decider picks, and every question, pick, reasoning and forecast is recorded in the vault ledger. Use when Kellen says /decide or "run this through the decider", or when an automated run with no one in the conversation to ask (a loop, scheduled task, background session, workflow) reaches a design/architecture/next-step choice with two or more viable options. In a live conversation with Kellen do NOT run it on your own; talk the decision through with him instead. SKIP it for a problem Kellen has asked to be grilled on (grill mode), since he's already picked that solution and wants it stress-tested.
argument-hint: "<question> [path-to-context-file ...]"
---

# /decide — strip, ask through a mediator, decide in a clean room, record, forecast

The agent that answers a decision should never see the persuasive or preference-laden text that framed it.
Stage 1 strips. In stage 2 the decider asks for details through a mediator, the only agent that reads the
raw context, which answers in neutral facts. Stage 3 picks. Every decision is recorded with a forecast that
Kellen grades later: **did the end product still satisfy his brain dump without him having to step in?**

Source of truth: the repo `~/Projects/decide`. This file is an installed copy, so edit the repo and run
`scripts/install.sh`. The active elements are in `~/Projects/decide/variant.toml`, and every element and
past choice is on record in `ELEMENTS.md` and `decisions/`. `L` below means
`python3 ~/Projects/decide/scripts/decide_ledger.py`.

## 0. Check that this is the right tool
- **Live conversation:** if Kellen is in the conversation and didn't ask for /decide, stop. Talk the
  decision through with him instead (see "Decision routing" in `~/.claude/CLAUDE.md`). The pipeline starts
  on its own only in automated runs where nobody is there to ask.
- **Grill mode:** if Kellen has asked to be grilled on this specific problem or solution, stop. Use the
  `grill` skill instead.

## 1. Set up the case folder
Slug the question (lowercase, hyphens, at most 40 chars). Create
`~/.claude/review-work/decisions/<YYYY-MM-DD>-<slug>/` (not the scratchpad, which gets wiped). Write:
- `question.md`: the decision as a **broad**, neutral question, with options in alphabetical order, each
  with a short id. No hint of which one the caller leans toward. Several questions get `## Q1`, `## Q2`, …
  That includes references to a status quo, such as "the chosen option", "the current plan" or "the
  default". They tell the decider which option is favored. If a criterion needs a baseline, name the
  baseline's figures (minutes, dollars) without naming the option. (The 2026-12-05 smoke run found
  this in a loop-written question; the mediator held back the answer, but the question already hinted it.)
- `questions.json`: `[{"id": "Q1", "text": "...", "options": [{"id": "...", "label": "..."}]}]`
  (the same shape loopd uses).
- `context.md`: everything relevant, copied in full: pasted text, files, prior discussion, logs. Don't
  summarize it, because your summary would carry your bias.
- `intent.md`: **Kellen's original brain dump, word for word.** That's the ask this decision ultimately
  serves: his messages, not your summary. If the decision sits inside a larger piece of work, use the brain
  dump that started that work. In an automated run with no ask from him, copy the loop's or task's brief and
  put `source: brief` on the first line. Only Kellen reads it, when he grades. Never pass it to any agent.

Then run `L new-case <case> [--project <file>]`. It assigns this case's arm (`hybrid`, `pull-only` or `off`, at
random among `variant.toml`'s arms), writes `variant.json`, and prints the arm, the switches and the steps.
Follow them.

`--project` names the file in the project this decision is about, where its elements are kept (decision 0003):
`<repo>/ELEMENTS.md` for a code repo, `projects/<name>/ELEMENTS.md` for a vault project, and
`<slug>-elements.md` beside a vault idea note. Leave it out when the decision belongs to no project. When it
prints `elements: requested` (`output.elements` in `variant.toml`; by default every case with more than one
question), the decider also gets "Elements requested" (stage 3 below).

## 2. Stage 1 — strip (arms `hybrid` and `off`; skipped for `pull-only`)
Spawn `neutral-research` (fallback: `general-purpose` told to follow `~/.claude/agents/neutral-research.md`
exactly) with `context.md` as input and `evidence.md` in the case folder as output. Then run `L prep <case>`,
which writes `evidence.decider.md`: the evidence without the strip's audit log. The audit log quotes every
removed phrase word for word, so deciders only ever get `evidence.decider.md`.

## 3. Stage 2 — ask (arms `hybrid` and `pull-only`; skipped for `off`)
Two roles. The **asker** is a `decision-maker`. The **mediator** is a `decide-mediator`. Fallback for either:
`general-purpose` told to follow `~/.claude/agents/<name>.md` exactly. Agents installed during this session
need the fallback.

**Pass only file paths. Never open `questions-*.md`, `answers-*.md`, `mediator-log.md` or
`evidence-addendum.md` yourself, and never summarize or quote them.** That keeps your context small, and
keeps you from being anchored by the asker's questions (each one encodes a hypothesis).

Round 1: spawn the asker with only:
- the text of `question.md`, and the path to `questions.json`
- `hybrid`: the path to `evidence.decider.md`. `pull-only`: no evidence file at all.
- "Mediator channel open. Case folder: <path>. Write this round's questions to `questions-1.md`."
- the ask mode: "gather only" when `fresh_decider` is true, otherwise "decide when done", plus the
  `decision.md`, `decision.json` and `forecast.json` paths and "Forecast requested"
- `budget` true: "At most 3 rounds of up to 5 questions."
- always: "Do not open any other file in the case folder (context.md, intent.md, mediator-log.md or anything
  else): the mediator holds the source, and you only see what you ask for." The asker shares the case
  folder with `context.md`, so this line is what keeps it out. The eval harness isolates by folder instead.

When the asker ends with `QUESTIONS <path>`:
- Spawn the mediator on round 1 (on later rounds use SendMessage to the same mediator; load it with
  ToolSearch `select:SendMessage` if needed. If that isn't possible, spawn a fresh mediator each round). Give
  it only: the paths of `context.md`, the questions file, `answers-<n>.md`, `mediator-log.md` (when `log`
  is true), and the switches `strip_every_answer` and `no_bulk` from `variant.json`.
- Resume the asker with "Answers: <path to answers-n.md>. Next round's questions, if any, go to
  `questions-<n+1>.md`." Use SendMessage if you can. Otherwise spawn a fresh asker with round 1's prompt plus
  the paths of every earlier questions and answers file.
- `separate_agent` false is a variant on record: then you answer the questions yourself from `context.md`
  under the mediator's rules, which means you do read them.

Stop when the asker ends with `READY` (gather only), or has written the decision files (decide when done), or
at `hard_stop_rounds`. Note a hard stop in the report.

## 4. Stage 3 — decide
- **`fresh_decider` true, and the arm isn't `off`:** run `L addendum <case>`, which writes
  `evidence-addendum.md` from the answers without printing them. Spawn a **new** `decision-maker` that never
  asked anything. Give it only: the text of `question.md`, the paths of `questions.json`,
  `evidence.decider.md` (hybrid only) and `evidence-addendum.md`, the output paths `decision.md`,
  `decision.json` and `forecast.json`, and "Forecast requested."
- **arm `off`:** spawn a `decision-maker` with the text of `question.md`, the path of `evidence.decider.md`,
  the same three output paths, and "Forecast requested."
- Otherwise the asker's own decision files stand.
- **`elements: requested`:** add "Elements requested" and the path of `elements.json` in the case folder to the
  prompt of whichever agent writes the decision files (the fresh decider, the `off` decider, or the asker in
  "decide when done").

Never pass `context.md`, `intent.md`, your own opinion or a summary of the conversation. Don't set a `model`
override. The model is whatever Kellen has chosen by hand (see his model policy in ~/.claude/CLAUDE.md).

## 5. Record
Run `L record <case>`. In the vault `_decide/` it writes one ledger row per question (question, options,
pick, full reasoning, forecast, arm, repo commit), seals each forecast in `forecasts.jsonl` (forecast-ledger,
hash-chained), copies the brain dump and the decision files, and commits. If it fails, report the error. Never
hand-edit the ledgers.

When elements were requested, `record` also writes `elements.md`: each question as an element with all its
options, the value in use, its couplings, and how many combinations break no coupling. It keeps the same block in
the project file from `project.txt`, between `<!-- decide:elements <case> -->` markers, and every later
`L verdict` rewrites that block. `record` commits only the vault's `_decide/`, so commit the project file under
that project's own rules (the vault: commit and push). `L elements <case> [--project <file>]` re-renders by hand.

## 6. Report
Give Kellen the answer, confidence, the forecast `p`, the "what would change this" list, the arm, and the case
folder path. If the decision is his to approve and has several parts, use his HTML checkpoint flow
(`~/.claude/tools/checkpoint.py`) with `decision.md` inline. Don't act on the decision until he approves,
unless he said up front to proceed automatically. Record what he says:
`L verdict <case> <qid> approve` or `L verdict <case> <qid> override:<option-id>`. An override counts as
stepping in when he grades. If an override breaks a coupling, the elements block lists it under "Conflicts": tell
Kellen which other pick it collides with.

## Grading (Kellen grades each one himself)
`L due` lists forecasts waiting for his grade, grouped by brain dump. `L grade-page <out.html>` builds a
checkpoint page for them. Serve it, then run `L apply-grades <helper-output-file>`. A single grade:
`L resolve --intent <id> --met yes|no --stepped-in yes|no`. `L report` shows the met-without-Kellen rate,
mean forecast and Brier score per arm.

## If something balks
If any stage refuses or stalls, stop and say which stage and which part, per his standing instruction. Don't
rephrase around it or switch models.
