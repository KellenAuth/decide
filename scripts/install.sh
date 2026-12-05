#!/bin/bash
# Install the decide skill and its agents into ~/.claude from this repo's main branch.
#   scripts/install.sh           back up what's installed, then copy
#   scripts/install.sh --check   show differences only; exit 1 if installed != repo
# loopd pastes ~/.claude/agents/decision-maker.md and neutral-research.md into its headless runs, so an
# install changes loop runs too. Only main is installed; variant branches are tested in worktrees.
set -euo pipefail
repo="$(cd "$(dirname "$0")/.." && pwd)"
skill_dst="$HOME/.claude/skills/decide"
agent_dst="$HOME/.claude/agents"
pairs=("skill/SKILL.md:$skill_dst/SKILL.md")
for f in "$repo"/agents/*.md; do pairs+=("agents/$(basename "$f"):$agent_dst/$(basename "$f")"); done

if [[ "${1:-}" == "--check" ]]; then
  rc=0
  for p in "${pairs[@]}"; do
    src="$repo/${p%%:*}"; dst="${p#*:}"
    if ! cmp -s "$src" "$dst"; then echo "differs: ${p%%:*} -> $dst"; rc=1; fi
  done
  [[ $rc == 0 ]] && echo "installed copy matches the repo"
  exit $rc
fi

branch="$(git -C "$repo" rev-parse --abbrev-ref HEAD)"
[[ "$branch" == "main" ]] || { echo "install: on $branch; only main is installed (test variants in a worktree)" >&2; exit 1; }
[[ -z "$(git -C "$repo" status --porcelain -- skill agents)" ]] || { echo "install: commit skill/ and agents/ first" >&2; exit 1; }

backup="$HOME/.claude/review-work/backups/decide-install-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$backup" "$skill_dst" "$agent_dst"
for p in "${pairs[@]}"; do
  dst="${p#*:}"
  [[ -e "$dst" ]] && cp -p "$dst" "$backup/"
  cp "$repo/${p%%:*}" "$dst"
  echo "installed ${p%%:*} -> $dst"
done
echo "backup of the previous copies: $backup"
echo "installed from $(git -C "$repo" rev-parse --short HEAD) (main)"
