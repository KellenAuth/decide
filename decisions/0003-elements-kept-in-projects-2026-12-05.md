---
id: 0003
date: 2026-12-05
status: adopted
decided_by: Kellen, in a vault session ("Yes, option A"; layout and global rule picked on a question card)
supersedes: none (adds the `output.elements` and `output.project_file` elements)
---

# 0003: every multi-question case keeps its choices as elements, in the ledger and in the project

Append-only. A later choice gets a new note that names this one in `supersedes`; this note is never edited.

## His words (word for word)

On the checkpoint page for case `2026-12-05-local-context-agent-design`:

> secondly like I have said before which we should make a constant structure or part of an output skill or
> decisions made where we keep the choices and integrate change try different combos on how effective it is and
> there dependencies between them

Then, in the session: "Yes, option A", and while it was being built: "for all github repos or any type of project
file these decisions should be kept".

## What changed, and where

- `agents/decision-maker.md`, "Optional modes": **Elements**. On "Elements requested" the decider writes
  `elements.json`: couplings (`when` one question takes an option, `needs` another to be one of a list, with a
  one-line `why`) and a one-line `flip` per question. It switches on only when asked, so loopd's runs are unchanged.
- `scripts/decide_ledger.py`: `new-case --project FILE` (saved as `project.txt`), `variant.json` gains
  `"elements"`; `record` renders `elements.md` (every question, all options, the value in use, independent or
  coupled, couplings, conflicts, and how many combinations break no coupling) and copies both files to the vault
  case; `verdict` re-renders it; `elements <case> [--project FILE]` renders by hand. The project file gets one
  block per case between `<!-- decide:elements <case> -->` markers, rewritten in place, so hand-written text in
  the file stays.
- `variant.toml`: `[output] elements = "multi-question"`. `skill/SKILL.md`: steps 1, 4, 5 and 6.
- Outside this repo: a dated rule in `~/.claude/CLAUDE.md` so any session that makes several linked design
  choices records them in the project's `ELEMENTS.md`, not only /decide.

## The choices

1. **Where the structure is produced.** A: /decide writes it for every multi-question case | B: a separate skill
   writes `ELEMENTS.md` and `variant.toml` into any project. **Picked: A.** Recommended: A, because multi-part
   decisions are already made there and the decider already names what would flip each pick.
2. **Who writes the couplings.** the decider (it sees only the evidence) | the calling session | a script.
   **Built: the decider.** The caller is anchored by the conversation, and a script can't judge dependencies.
3. **Format.** machine-checkable couplings in `elements.json`, rendered to `elements.md` | prose only.
   **Built: checkable.** It lets the script flag a verdict that breaks a coupling and count the combinations
   left to try.
4. **When.** `off` | `multi-question` | `all`. **Built: `multi-question`.** A single question has nothing to couple.
5. **Where it lives in a project.** `<repo>/ELEMENTS.md` | `docs/ELEMENTS.md` | a section in the main doc.
   **Picked: `ELEMENTS.md` at the root** (recommended). In the vault: `projects/<name>/ELEMENTS.md`, and for an idea
   note (no folder) a sibling `<slug>-elements.md` that moves with the note between stage folders.
6. **A global rule for sessions outside /decide.** yes | no. **Picked: yes** (recommended).

## Not built

Running combinations against each other needs the project to exist and be measured. The elements file is the
record and the menu: `variant/<name>` branches (README) are still how a coupled combination is tried, and the
ledger's forecasts and grades are still how it is measured.
