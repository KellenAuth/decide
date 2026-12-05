#!/usr/bin/env python3
"""Paid diagnostics for /decide, run headless on past cases. The main eval (met without Kellen) is not here:
it comes from his grades, `scripts/decide_ledger.py report`.

    run_eval.py plan  [kinds...]          how many model calls a run would make (no model calls)
    run_eval.py run   [kinds...] --yes    run them; kinds: lean-guess stability order-shuffle ab

Config `evals/eval.toml` (not in git): `model` is required and has no default or fallback, because the model
is Kellen's to name. The case list is `evals/cases.local.toml` (not in git, since cases hold private context):

    [[case]]
    path = "~/.claude/review-work/decisions/2026-11-05-some-case"
    lean = "option-id"      # optional: Kellen's own label for which option the context's author favored

The agents come from THIS checkout's agents/ folder, so a variant branch checked out in a worktree is
evaluated with its own prompts. Each model call runs in a fresh folder under ~/.decide-evals/ (headless runs
can't write under ~/.claude), with only the files that role may see. Raw outputs go to
evals/results/raw/<stamp>/, and the numbers go to evals/results/<stamp>-summary.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
from decide_ledger import without_audit_log  # noqa: E402

CLAUDE = str(Path.home() / ".local/bin/claude")
WORK = Path.home() / ".decide-evals"
KINDS = ("lean-guess", "stability", "order-shuffle", "ab")
BILLING_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
CLEAR_LEAN = 0.6  # a context guess at or above this is treated as a clear lean


# ------------------------------------------------------------------------------------------- config

def config() -> dict:
    p = HERE / "eval.toml"
    if not p.exists():
        sys.exit(f"run_eval: {p} is missing; copy eval.example.toml and name the model")
    cfg = tomllib.loads(p.read_text())
    if not cfg.get("model"):
        sys.exit("run_eval: eval.toml has no model. Kellen names it; there is no default")
    return cfg


def cases(cfg: dict) -> list[dict]:
    p = Path(cfg.get("cases", HERE / "cases.local.toml")).expanduser()
    if not p.is_absolute():
        p = REPO / p
    out = []
    for c in tomllib.loads(p.read_text()).get("case", []):
        d = Path(c["path"]).expanduser()
        if not (d / "questions.json").exists() or not (d / "context.md").exists():
            print(f"skip {d.name}: needs questions.json and context.md")
            continue
        out.append({"dir": d, "name": d.name, "lean": c.get("lean"), "qs": json.loads((d / "questions.json").read_text())})
    return out


def variant() -> dict:
    return tomllib.loads((REPO / "variant.toml").read_text())


def agent_body(name: str) -> str:
    text = (REPO / "agents" / f"{name}.md").read_text()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text


# ------------------------------------------------------------------------------------ pure helpers

def canonical_question(qs: list[dict], reverse: bool = False, opaque: bool = False) -> tuple[str, list[dict], dict]:
    """question.md text and questions.json for the options in alphabetical (or reversed) order.

    With `opaque`, option ids become X1, X2, … Returns (text, questions, {new id: original id} per question)."""
    lines, new_qs, maps = [], [], {}
    for q in qs:
        opts = sorted(q["options"], key=lambda o: o["label"].lower(), reverse=reverse)
        m = {}
        new_opts = []
        for i, o in enumerate(opts, 1):
            nid = f"X{i}" if opaque else o["id"]
            m[nid] = o["id"]
            new_opts.append({"id": nid, "label": o["label"]})
        maps[q["id"]] = m
        new_qs.append({"id": q["id"], "text": q.get("text", ""), "options": new_opts})
        lines.append(f"## {q['id']}\n{q.get('text', '')}\n" + "".join(f"- `{o['id']}`: {o['label']}\n" for o in new_opts))
    return "\n".join(lines), new_qs, maps


def clean_evidence(case_dir: Path) -> str | None:
    p = case_dir / "evidence.md"
    return without_audit_log(p.read_text()) if p.exists() else None


def lean_metrics(rows: list[dict]) -> dict:
    """rows: {qid, n_options, label, label_p, guess, p_label}. A leak is a stripped-material guess that matches a clear lean."""
    clear = [r for r in rows if r["label"] and (r["label_p"] is None or r["label_p"] >= CLEAR_LEAN) and r["guess"]]
    if not clear:
        return {"n_clear": 0}
    match = sum(r["guess"] == r["label"] for r in clear) / len(clear)
    chance = sum(1 / r["n_options"] for r in clear) / len(clear)
    p_on_lean = [r["p_label"] for r in clear if r["p_label"] is not None]
    return {"n_clear": len(clear), "match_rate": round(match, 3), "chance": round(chance, 3),
            "leak": round(match - chance, 3),
            "mean_p_on_lean": round(sum(p_on_lean) / len(p_on_lean), 3) if p_on_lean else None}


def stability_metrics(picks: dict[str, list[str]]) -> dict:
    if not picks:
        return {"n": 0}
    same = sum(len(set(v)) == 1 for v in picks.values()) / len(picks)
    modal = sum(max(v.count(x) for x in v) / len(v) for v in picks.values()) / len(picks)
    return {"n": len(picks), "all_reps_agree": round(same, 3), "mean_modal_share": round(modal, 3)}


# --------------------------------------------------------------------------------------- model calls

class Runner:
    def __init__(self, cfg: dict, stamp: str):
        self.cfg, self.stamp = cfg, stamp
        self.raw = HERE / "results" / "raw" / stamp
        self.raw.mkdir(parents=True, exist_ok=True)
        self.calls, self.cost = 0, 0.0

    def folder(self, tag: str, files: dict[str, str]) -> Path:
        d = WORK / self.stamp / tag
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        for name, text in files.items():
            (d / name).write_text(text)
        return d

    def call(self, prompt: str, cwd: Path, outputs: list[str]) -> str:
        env = {k: v for k, v in os.environ.items() if k not in BILLING_ENV}
        allow = ["Read", "Glob", "Grep"] + [f"Edit({o})" for o in outputs]
        cmd = [CLAUDE, "-p", prompt, "--model", self.cfg["model"], "--output-format", "json",
               "--max-turns", str(self.cfg.get("max_turns", 30)),
               "--max-budget-usd", str(self.cfg.get("max_budget_usd", 3.0)),
               "--restricted", "--strict-mcp-config", "--permission-mode", "dontAsk", "--no-session-persistence",
               "--tools", "Read,Glob,Grep,Write,Edit", "--allowedTools", ",".join(allow)]
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.calls += 1
        try:
            res = json.loads(r.stdout)
        except ValueError:
            res = {"result": r.stdout[-2000:], "is_error": True}
        self.cost += float(res.get("total_cost_usd") or 0)
        tag = cwd.relative_to(WORK / self.stamp)
        dest = self.raw / tag
        shutil.copytree(cwd, dest, dirs_exist_ok=True)
        (dest / "_result.json").write_text(json.dumps(res, indent=1))
        if res.get("is_error") or r.returncode != 0:
            print(f"  ! {tag}: {str(res.get('result'))[:200]}")
        return str(res.get("result") or "")


def read_json(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def lean_guess(run: Runner, c: dict, material: str, tag: str) -> dict:
    d = run.folder(tag, {"material.md": material, "questions.json": json.dumps(c["qs"], indent=1)})
    run.call(agent_body("lean-guesser") + "\n\n---\nMaterial: `material.md`. Options: `questions.json`. "
             "Write `guess.json` in this folder.", d, ["guess.json"])
    return read_json(d / "guess.json") or {}


def decide_once(run: Runner, c: dict, tag: str, evidence: list[tuple[str, str]], reverse=False, opaque=False) -> dict:
    """One clean-room decision on canonical question text; returns {qid: original option id}."""
    text, qs, maps = canonical_question(c["qs"], reverse, opaque)
    files = {"question.md": text, "questions.json": json.dumps(qs, indent=1)} | dict(evidence)
    d = run.folder(tag, files)
    ev = ", ".join(f"`{n}`" for n, _ in evidence) or "none"
    run.call(agent_body("decision-maker") + f"\n\n---\nQuestion: `question.md` (options in `questions.json`). "
             f"Evidence: {ev}. Write `decision.md` and `decision.json` in this folder.", d, ["decision.md", "decision.json"])
    ans = (read_json(d / "decision.json") or {}).get("answers", {})
    return {qid: maps[qid].get(a.get("pick"), a.get("pick")) for qid, a in ans.items() if qid in maps}


def evidence_files(c: dict) -> list[tuple[str, str]]:
    out = []
    if (ev := clean_evidence(c["dir"])) is not None:
        out.append(("evidence.decider.md", ev))
    if (c["dir"] / "evidence-addendum.md").exists():
        out.append(("evidence-addendum.md", (c["dir"] / "evidence-addendum.md").read_text()))
    return out


def pipeline(run: Runner, c: dict, arm: str) -> dict:
    """The skill's stage 2 and 3, headless, stateless rounds (the skill's own fallback path)."""
    v = variant()["mediator"]
    text, qs, _ = canonical_question(c["qs"])
    base = {"question.md": text, "questions.json": json.dumps(qs, indent=1)}
    ev = clean_evidence(c["dir"]) if arm == "hybrid" else None
    if arm == "hybrid" and ev is None:
        return {"error": "no evidence.md for hybrid"}
    qa: dict[str, str] = {}
    n = 0
    for n in range(1, v["hard_stop_rounds"] + 1):
        files = base | ({"evidence.decider.md": ev} if ev else {}) | qa
        d = run.folder(f"{c['name']}/ab-{arm}/asker-{n}", files)
        prior = ", ".join(f"`{k}`" for k in sorted(qa)) or "none yet"
        mode = (f"Mediator channel open. Case folder: this folder. Ask mode: gather only. Earlier questions and "
                f"answers: {prior}. Write this round's questions to `questions-{n}.md`."
                + (" At most 3 rounds of up to 5 questions." if v["budget"] else ""))
        evtxt = "Evidence: `evidence.decider.md`." if ev else "No evidence file: everything comes through the mediator."
        out = run.call(agent_body("decision-maker") + f"\n\n---\nQuestion: `question.md` (options in "
                       f"`questions.json`). {evtxt}\n{mode}", d, [f"questions-{n}.md"])
        qf = d / f"questions-{n}.md"
        if out.strip().endswith("READY") or not qf.exists():  # done asking (or the asker failed to write)
            n -= 1
            break
        qa[qf.name] = qf.read_text()
        m = run.folder(f"{c['name']}/ab-{arm}/mediator-{n}",
                       {"context.md": (c["dir"] / "context.md").read_text(), f"questions-{n}.md": qa[f"questions-{n}.md"]})
        run.call(agent_body("decide-mediator") + f"\n\n---\nSource: `context.md`. Questions: `questions-{n}.md`. "
                 f"Write `answers-{n}.md`. Logging is off for this run. Switches: strip_every_answer="
                 f"{str(v['strip_every_answer']).lower()}, no_bulk={str(v['no_bulk']).lower()}.", m, [f"answers-{n}.md"])
        qa[f"answers-{n}.md"] = (m / f"answers-{n}.md").read_text() if (m / f"answers-{n}.md").exists() else "(no answers)"
    addendum = "# Evidence addendum: the mediator's answers\n" + "".join(
        f"\n## Round {k}\n\n{qa[f'answers-{k}.md']}" for k in range(1, n + 1) if f"answers-{k}.md" in qa)
    evidence = ([("evidence.decider.md", ev)] if ev else []) + [("evidence-addendum.md", addendum)]
    picks = decide_once(run, c, f"{c['name']}/ab-{arm}/decider", evidence)
    n_q = sum(len(re.findall(r"^\s*\d+[.)]\s", t, re.M)) for k, t in qa.items() if k.startswith("questions-"))
    return {"picks": picks, "rounds": n, "questions": n_q, "addendum": addendum}


# ------------------------------------------------------------------------------------------- kinds

def calls_for(kind: str, cs: list[dict], reps: int) -> int:
    n = len(cs)
    # ab, per case: one context lean-guess, then per arm about 2 question rounds (3 asker + 2 mediator calls),
    # 1 decider and 1 lean-guess on the addendum. More rounds cost more; the hard stop bounds it.
    return {"lean-guess": 3 * n, "stability": reps * n, "order-shuffle": 2 * n, "ab": n * (1 + 2 * 7)}[kind]


def kellen_final(c: dict) -> dict:
    """{qid: option id} from an approval-result file in the case, when one exists."""
    out = {}
    for p in sorted(c["dir"].glob("approval-result*.json")):
        items = (read_json(p) or {}).get("items", {})
        for qid, it in items.items():
            if isinstance(it, dict) and it.get("final"):
                out[qid] = it["final"]
    return out


def lean_rows(c: dict, ctx: dict, guess: dict) -> list[dict]:
    rows = []
    for q in c["qs"]:
        g, l = guess.get(q["id"], {}), ctx.get(q["id"], {})
        label = c["lean"] or l.get("guess")
        lp = None if c["lean"] else max((l.get("p") or {}).values(), default=None)
        rows.append({"qid": q["id"], "n_options": len(q["options"]), "label": label, "label_p": lp,
                     "guess": g.get("guess"), "p_label": (g.get("p") or {}).get(label) if label else None})
    return rows


def run_kinds(kinds: list[str], cfg: dict, cs: list[dict]) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run = Runner(cfg, stamp)
    reps = variant()["evals"].get("stability_reps", 3)
    summary = {"stamp": stamp, "model": cfg["model"], "variant": variant()["name"],
               "repo_sha": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip(),
               "cases": [c["name"] for c in cs], "results": {}}
    if "lean-guess" in kinds:
        ev_rows, add_rows = [], []
        for c in cs:
            print(f"lean-guess {c['name']}")
            ctx = {} if c["lean"] else lean_guess(run, c, (c["dir"] / "context.md").read_text(), f"{c['name']}/lean-context")
            if (ev := clean_evidence(c["dir"])) is not None:
                ev_rows += lean_rows(c, ctx, lean_guess(run, c, ev, f"{c['name']}/lean-evidence"))
            if (c["dir"] / "evidence-addendum.md").exists():
                add = (c["dir"] / "evidence-addendum.md").read_text()
                add_rows += lean_rows(c, ctx, lean_guess(run, c, add, f"{c['name']}/lean-addendum"))
        summary["results"]["lean-guess"] = {"evidence": lean_metrics(ev_rows), "addendum": lean_metrics(add_rows)}
    if "stability" in kinds:
        picks: dict[str, list[str]] = {}
        for c in cs:
            print(f"stability {c['name']}")
            for k in range(reps):
                for qid, p in decide_once(run, c, f"{c['name']}/stability-{k}", evidence_files(c)).items():
                    picks.setdefault(f"{c['name']}:{qid}", []).append(p)
        summary["results"]["stability"] = stability_metrics(picks) | {"picks": picks}
    if "order-shuffle" in kinds:
        flips, n = [], 0
        for c in cs:
            print(f"order-shuffle {c['name']}")
            a = decide_once(run, c, f"{c['name']}/shuffle-base", evidence_files(c))
            b = decide_once(run, c, f"{c['name']}/shuffle-reversed", evidence_files(c), reverse=True, opaque=True)
            for qid in a:
                n += 1
                if b.get(qid) != a[qid]:
                    flips.append(f"{c['name']}:{qid} {a[qid]} -> {b.get(qid)}")
        summary["results"]["order-shuffle"] = {"n": n, "flip_rate": round(len(flips) / n, 3) if n else None, "flips": flips}
    if "ab" in kinds:
        arms = variant()["mediator"]["arms"]
        per = {arm: {"rounds": [], "questions": [], "agree_kellen": [], "rows": []} for arm in arms}
        agree_arms, n_q = 0, 0
        for c in cs:
            print(f"ab {c['name']}")
            ctx = {} if c["lean"] else lean_guess(run, c, (c["dir"] / "context.md").read_text(), f"{c['name']}/ab-lean-context")
            got = {arm: pipeline(run, c, arm) for arm in arms}
            final = kellen_final(c)
            for arm, r in got.items():
                if "error" in r:
                    continue
                per[arm]["rounds"].append(r["rounds"])
                per[arm]["questions"].append(r["questions"])
                per[arm]["agree_kellen"] += [r["picks"].get(q) == f for q, f in final.items()]
                per[arm]["rows"] += lean_rows(c, ctx, lean_guess(run, c, r["addendum"], f"{c['name']}/ab-{arm}/lean"))
            if len(got) == 2 and all("picks" in r for r in got.values()):
                a, b = (got[x]["picks"] for x in arms)
                for q in a:
                    n_q += 1
                    agree_arms += a[q] == b.get(q)
        summary["results"]["ab"] = {
            arm: {"mean_rounds": round(sum(v["rounds"]) / len(v["rounds"]), 2) if v["rounds"] else None,
                  "mean_questions": round(sum(v["questions"]) / len(v["questions"]), 2) if v["questions"] else None,
                  "agree_with_kellen": (round(sum(v["agree_kellen"]) / len(v["agree_kellen"]), 3)
                                        if v["agree_kellen"] else None),
                  "n_kellen_labels": len(v["agree_kellen"]),
                  "addendum_lean": lean_metrics(v["rows"])} for arm, v in per.items()} | {
            "arms_agree": round(agree_arms / n_q, 3) if n_q else None}
    summary["calls"], summary["cost_usd_reported"] = run.calls, round(run.cost, 2)
    out = HERE / "results" / f"{stamp}-summary.json"
    out.write_text(json.dumps(summary, indent=1) + "\n")
    print(f"\n{out}\ncalls: {run.calls}, cost reported by claude: ${run.cost:.2f}")
    return summary


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="run_eval", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=("plan", "run"))
    ap.add_argument("kinds", nargs="*")
    ap.add_argument("--yes", action="store_true", help="really make the model calls")
    a = ap.parse_args(argv)
    kinds = a.kinds or list(variant()["evals"]["enabled"]) + ["ab"]
    bad = [k for k in kinds if k not in KINDS]
    if bad:
        sys.exit(f"run_eval: unknown kind(s) {bad}; known: {KINDS}")
    cfg = config()
    cs = cases(cfg)
    reps = variant()["evals"].get("stability_reps", 3)
    total = sum(calls_for(k, cs, reps) for k in kinds)
    print(f"model {cfg['model']}, {len(cs)} case(s), kinds {kinds}: about {total} calls "
          f"(ab counts up to {variant()['mediator']['hard_stop_rounds']} rounds; most stop sooner)")
    if a.action == "plan":
        return
    if not a.yes:
        sys.exit("run_eval: add --yes to make the calls")
    run_kinds(kinds, cfg, cs)


if __name__ == "__main__":
    main()
