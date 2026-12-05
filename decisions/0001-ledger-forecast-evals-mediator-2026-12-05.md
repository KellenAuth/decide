---
id: 0001
date: 2026-12-05
status: adopted
decided_by: Kellen, on a checkpoint page (approve, 2026-12-05T20:04:43Z)
supersedes: none
---

# 0001: Add a ledger, one forecast, evals and a mediator to /decide

Append-only. A later choice gets a new note that names this one in `supersedes`; this note is never edited.

## What Kellen asked (his words, in chat, 2026-12-05)

> i think the decide skill should also have evals and forcasts where we save each question the decision made
> and the reasonings and also from the vault i had another agent to agent communication architecture where you
> strip the context make it a very braod question or prompt then anything asked about more details the
> transcript or more context should me fed to a mediator and the new agent must ask the mediator for the other
> context this mediator should make sure it is not passing any bias to it. doesnt croud the parent agents
> context and amkes the communication not have any bias

> also the forcast and evals would jsut be did the end product or brain dumpo still get satisfied without me
> being the block or i forget the term

His note on the page:

> ok even all of these decisions should be kept and rechoosen depending on effectiveness like lets keep all of
> these on record make a GitHub repo and different branches can be used/testes with different combinations of
> elements if they are not independent of each other

## Evidence the options were built from

- **The sketch.** Vault `projects/psck/v2-roadmap-2026-08-19.md`, "the inverse handoff": a broad task, the child
  asks questions back, "the parent (or a scoped oracle over the parent's context) answers", and the Q&A never
  reaches the parent's window. It left two questions open: who answers, and how to keep the channel from
  becoming "a back door to the parent's full context". It also says "a question encodes a hypothesis".
- **E1** (vault `projects/consilium/e1-ephemeral-clarification-results-2026-08-24.md`; Haiku, MuSR, n=40,
  boundary-grade). Leaving a neutral clarification exchange in context dropped accuracy from 70 to 65. A loaded
  exchange flipped 11/40 verdicts, 8 of them toward the pressure. Evicting the exchange flipped 0.
- **R1-08** (vault `architecture/review/round-01-attack.md`). A free-text question from a child is an injection
  channel aimed at whatever answers it, and a model writing the answer can include more than it should.
- **Panel research** (vault `research/topics/llm-context-stripping-panels.md`). A realistic question-picker
  improved results on 45% of topics and made 19% worse (Aliannejadi 2019). A model simply told to ask asked
  "many unnecessary and repeated questions" (CollabLLM 2025). More user context, more sycophancy (Jain 2025).
- **State on 2026-12-05.** 128 case folders in `~/.claude/review-work/decisions/` (73 with `decision.json`, 93
  with `decision.md`), not in git. forecast-ledger already sealed and scored loop forecasts but only accepted
  its fixed claim names.

## The choices

Each line: the options offered, what Kellen picked, and what Claude recommended. Picks that differ from the
recommendation are his call and stand as they are.

1. **What the decider gets up front.** hybrid (broad question, stripped evidence, mediator for gaps) | pull-only
   (broad question and option names, everything else through the mediator) | build both and A/B them.
   **Picked: build both and A/B them.** Recommended: hybrid.
2. **Mediator guardrails** (any of six). **Kept:** a separate fresh agent, read-only on context.md; every answer
   follows the strip rules; every question and answer logged to `mediator-log.md`; a fresh decider makes the
   final pick. **Left off:** one question at a time with at most 150 words per answer and no dumps; a budget of 3
   rounds of up to 5 questions. Recommended: all six.
3. **Ledger home.** vault `_decide/` | next to the cases. **Picked: vault.** Recommended: vault.
4. **Backfill the 128 past cases.** all | the 73 with decision.json | none. **Picked: none.** Recommended: all.
5. **The forecast: `met_without_kellen`.** The end product still satisfies the brain dump without Kellen being
   the bottleneck (no override, no rescue, no blocking question). Who grades it: grader agent then a weekly batch
   confirm | Kellen grades each himself | agent only. **Picked: Kellen grades each himself.** Recommended: agent
   then batch confirm.
6. **Where forecasts are sealed.** extend forecast-ledger | a separate script. **Picked: extend forecast-ledger.**
   Recommended: extend forecast-ledger.
7. **Evals.** The outcome above is the main eval. Optional diagnostics: lean-guess leak test, stability, order
   shuffle. **Kept: all three.** Recommended: lean-guess only.
8. **When the paid evals run.** on request or when the skill changes | weekly as a loop. **Picked: weekly.**
   Recommended: on request.
9. **loopd's /decide steps.** skill first, loopd later | loopd ledger rows now | everything now.
   **Picked: skill first, loopd later.** Recommended: skill first.

## How the "re-choose on effectiveness" note is carried out

- Every element above is a named switch in `variant.toml`, catalogued in `ELEMENTS.md` with all its values,
  including the ones not picked, so any of them can be turned back on and measured.
- Elements that are independent of each other stay switches on `main`. A combination that needs prompts or
  code to change together (elements that aren't independent) goes on its own `variant/<name>` branch. The eval
  harness runs any switch setting or any branch against the same cases, so they're compared on equal terms.
- Live cases record the variant and the repo commit in every ledger row and forecast, so outcome rates can be
  split by variant once there are enough graded cases.
- A re-choice is a new note in `decisions/` that names what it supersedes and the numbers behind it, plus the
  matching change to `variant.toml`.
