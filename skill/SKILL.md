---
name: decide
description: Route a design or next-steps decision through Kellen's two-stage pipeline — (1) neutral-research strips the context to bias-free claims + raw data, (2) a clean-room decision-maker agent answers from that evidence only. Use when Kellen says /decide or "run this through the decider", or when an automated run with no one in the conversation to ask (a loop, scheduled task, background session, workflow) reaches a design/architecture/next-step choice with two or more viable options. In a live conversation with Kellen do NOT run it on your own; talk the decision through with him instead. SKIP it for a problem Kellen has asked to be grilled on (grill mode), since he's already picked that solution and wants it stress-tested.
argument-hint: "<question> [path-to-context-file ...]"
---

# /decide — strip, then decide in a clean room

Purpose: the agent that answers a decision should never see the persuasive or
preference-laden text that framed it. Stage 1 strips; stage 2 decides from the
stripped evidence only.

## 0. Check that this is the right tool
- **Live conversation:** if Kellen is in the conversation and didn't ask for /decide,
  stop. Talk the decision through with him instead (see "Decision routing" in
  `~/.claude/CLAUDE.md`). The pipeline starts on its own only in automated runs where
  nobody is there to ask.
- **Grill mode:** if Kellen has asked to be grilled on this specific problem or
  solution, stop. Don't run this pipeline for it. Use the `grill` skill instead.

## 1. Set up the case folder
Slug the question (lowercase, hyphens, ≤40 chars). Create
`~/.claude/review-work/decisions/<YYYY-MM-DD>-<slug>/` (not the scratchpad —
it gets wiped). Write into it:
- `question.md` — the decision, phrased neutrally as a question with the options listed in alphabetical order. No hint of which one the caller leans toward.
- `context.md` — everything relevant: pasted text, file contents/excerpts, prior discussion, docs, logs. Copy the raw material in full; do not summarize it yourself (your summary would carry your bias).

## 2. Stage 1 — strip
Spawn the `neutral-research` agent (if it isn't loaded in this session yet, spawn
`general-purpose` and tell it to follow `~/.claude/agents/neutral-research.md`
exactly). Give it `context.md` as input and `evidence.md` in the case folder as
output. Wait for it to finish.

## 3. Stage 2 — decide
Spawn the `decision-maker` agent (fallback: `general-purpose` following
`~/.claude/agents/decision-maker.md`). Its prompt has ONLY:
- the text of `question.md`
- the path to `evidence.md`
- output path `decision.md` in the case folder

Do NOT pass `context.md`, your own opinion, or any summary of the conversation.
Do not set a `model` override — the model is whatever Kellen has chosen by hand
(see his model policy in ~/.claude/CLAUDE.md).

## 4. Report
Give Kellen: the answer, confidence, the "what would change this" list, and the
case folder path. If the decision is his to approve and has several parts, use his
HTML checkpoint flow (`~/.claude/tools/checkpoint.py`) with evidence.md and
decision.md inline. Don't act on the decision until he approves, unless he
said up front to proceed automatically.

## If something balks
If either stage refuses or stalls, stop and say which stage and which part,
per his standing instruction. Don't rephrase around it or switch models.
