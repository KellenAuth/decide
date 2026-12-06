#!/usr/bin/env python3
"""The /decide ledger: case setup, records, forecasts and Kellen's grades.

    decide_ledger.py new-case <case>     assign the variant (A/B arm) and write variant.json
    decide_ledger.py prep <case>         evidence.decider.md: evidence.md without the strip's audit log
    decide_ledger.py addendum <case>     evidence-addendum.md: the mediator's answers, in round order
    decide_ledger.py record <case>       ledger rows + sealed forecasts, then commit _decide/ in the vault
    decide_ledger.py elements <case> [--project FILE]
                                         elements.md: every question as an element (all options, the active pick,
                                         which picks depend on which); also kept as a block in the project's file
    decide_ledger.py verdict <case> <qid> approve|override:<option-id>
    decide_ledger.py due                 forecasts waiting for Kellen's grade, grouped by brain dump
    decide_ledger.py resolve (--intent ID | --run-id ID) --met yes|no --stepped-in yes|no [--note TEXT]
    decide_ledger.py grade-page OUT.html build a checkpoint page for everything due
    decide_ledger.py apply-grades RESULT.json   write the page's answers as resolutions
    decide_ledger.py report              met-without-Kellen rate and Brier, per arm

Files (in the ledger home, vault `_decide/` by default):
    ledger.jsonl       one "decision" row per decided question; "verdict" rows when Kellen approves or overrides
    forecasts.jsonl    forecast-ledger's hash-chained file; claim met_without_kellen
    resolutions.jsonl  Kellen's grades (run_id, met, stepped_in, at, by)
    intents/<id>.md    the brain dump each decision serves, word for word
    cases/<case>/      question.md, decision.md, decision.json, forecast.json, variant.json, elements.json/.md

In the case folder, `project.txt` (optional, one line) names the project file the case's elements block is kept
in; `new-case --project FILE` writes it.

Environment overrides (tests): DECIDE_HOME, DECIDE_REPO, FL_DIR, DECIDE_NO_GIT=1, DECIDE_NOW (UTC ISO).
No model is ever called from here.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import itertools
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(os.environ.get("DECIDE_REPO", Path(__file__).resolve().parent.parent))
FL_DIR = Path(os.environ.get("FL_DIR", Path.home() / "Projects/builds/forecast-ledger"))
SECTIONS = ("Answer", "Reasoning", "Strongest case against", "What would change", "Confidence")
COPY_TO_VAULT = ("question.md", "questions.json", "decision.md", "decision.json", "forecast.json", "variant.json",
                 "elements.json", "elements.md")
MAX_COMBOS = 2_000_000  # above this, elements.md says the number of valid combinations was not counted


# ----------------------------------------------------------------------------------------------- basics

def variant() -> dict:
    return tomllib.loads((REPO / "variant.toml").read_text())


def home() -> Path:
    raw = os.environ.get("DECIDE_HOME") or variant()["ledger"]["home"]
    return Path(raw).expanduser()


def now_utc() -> datetime:
    raw = os.environ.get("DECIDE_NOW")
    return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if raw else datetime.now(timezone.utc)


def z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_iso(dt: datetime) -> str:
    return dt.astimezone().isoformat(timespec="seconds")


def die(msg: str) -> None:
    print(f"decide_ledger: {msg}", file=sys.stderr)
    sys.exit(1)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def git(args: list[str], cwd: Path, check: bool = True) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def repo_state() -> dict:
    sha = git(["rev-parse", "HEAD"], REPO)
    branch = git(["rev-parse", "--abbrev-ref", "HEAD"], REPO)
    dirty = bool(git(["status", "--porcelain", "--", "skill", "agents", "variant.toml", "scripts"], REPO))
    return {"repo_sha": sha, "repo_branch": branch, "repo_dirty": dirty}


def run_id(case: str, qid: str) -> str:
    return f"decide.{case}.{qid}"


def questions(case_dir: Path) -> list[dict]:
    p = case_dir / "questions.json"
    if not p.exists():
        die(f"{p} is missing; write it before new-case (one entry per question: id, text, options[id,label])")
    qs = json.loads(p.read_text())
    if not isinstance(qs, list) or not qs or not all(isinstance(q, dict) and q.get("id") and q.get("options") for q in qs):
        die(f"{p}: expected a list of {{id, text, options}}")
    return qs


def intent_id(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()[:12]


def commit_vault(message: str) -> None:
    if os.environ.get("DECIDE_NO_GIT"):
        return
    h = home()
    try:
        top = Path(git(["rev-parse", "--show-toplevel"], h))
    except RuntimeError:
        print(f"note: {h} is not in a git repository; nothing committed")
        return
    rel = os.path.relpath(h, top)
    git(["add", "--", rel], top)
    if not git(["diff", "--cached", "--name-only", "--", rel], top):
        return
    git(["commit", "-q", "-m", message, "--", rel], top)
    r = subprocess.run(["git", "push", "-q"], cwd=top, capture_output=True, text=True, timeout=60)
    print("vault: committed and pushed" if r.returncode == 0 else f"vault: committed; push failed ({r.stderr.strip()[:200]})")


def fl(*args: str) -> subprocess.CompletedProcess:
    """forecast-ledger's CLI (stdlib only, no network, no model), called the way loopd calls it."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(Path.home()), "PYTHONPATH": str(FL_DIR / "src")}
    return subprocess.run([sys.executable, "-m", "forecast_ledger", *args], capture_output=True, text=True,
                          env=env, stdin=subprocess.DEVNULL, timeout=120)


# --------------------------------------------------------------------------------------------- new-case

def cmd_new_case(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    for name in ("question.md", "context.md"):
        if not (case_dir / name).exists():
            die(f"{case_dir / name} is missing")
    qs = questions(case_dir)
    if (case_dir / "variant.json").exists():
        die(f"{case_dir / 'variant.json'} exists; this case already has its variant")
    v = variant()
    mode = v.get("output", {}).get("elements", "off")
    if mode not in ("off", "multi-question", "all"):
        die(f"variant.toml: output.elements is {mode!r}; expected off, multi-question or all")
    elements_on = mode == "all" or (mode == "multi-question" and len(qs) > 1)
    if a.project:
        (case_dir / "project.txt").write_text(str(Path(a.project).expanduser()) + "\n")
    arms = v["mediator"]["arms"]
    arm = a.arm or random.SystemRandom().choice(arms)
    if arm not in ("hybrid", "pull-only", "off"):
        die(f"unknown arm {arm!r}")
    switches = {k: v["mediator"][k] for k in
                ("separate_agent", "strip_every_answer", "no_bulk", "budget", "log", "fresh_decider", "hard_stop_rounds")}
    record = {"variant": v["name"], "arm": arm, "arms": arms, "assigned": "forced" if a.arm else "random",
              "switches": switches, "elements": elements_on, "assigned_at": z(now_utc()), **repo_state()}
    (case_dir / "variant.json").write_text(json.dumps(record, indent=1) + "\n")
    if not (case_dir / "intent.md").exists():
        print("WARNING: intent.md is missing. Write Kellen's brain dump (his words) before record.")
    print(f"arm: {arm}  (from {arms}, {record['assigned']})")
    print("switches: " + ", ".join(f"{k}={str(val).lower()}" for k, val in switches.items()))
    steps = {
        "hybrid": "strip -> prep -> ask rounds (asker gets evidence.decider.md) -> addendum -> decide -> record",
        "pull-only": "no strip -> ask rounds (asker gets question + options only) -> addendum -> decide -> record",
        "off": "strip -> prep -> decide -> record",
    }[arm]
    print("steps: " + steps)
    if elements_on:
        print(f"elements: requested (output.elements = {mode}): tell the decider \"Elements requested\" and name "
              f"{case_dir / 'elements.json'}")
        if (case_dir / "project.txt").exists():
            print(f"project file: {(case_dir / 'project.txt').read_text().strip()}")
        else:
            print("project file: none yet. Pass --project FILE or write project.txt before record to keep the "
                  "elements in the project too")


# ----------------------------------------------------------------------------------- prep and addendum

def without_audit_log(evidence: str) -> str:
    """Same rule as loopd's: the strip's audit log quotes every removed phrase, which the decider must not see."""
    m = re.search(r"^#+\s*Stripped\b.*$", evidence, re.M | re.I)
    if not m:
        return evidence
    nxt = re.search(r"^#{1,%d}\s" % len(m.group(0).split()[0]), evidence[m.end():], re.M)
    return evidence[:m.start()] + (evidence[m.end() + nxt.start():] if nxt else "")


def cmd_prep(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    ev = case_dir / "evidence.md"
    if not ev.exists():
        die(f"{ev} is missing; run the strip first")
    out = case_dir / "evidence.decider.md"
    out.write_text(without_audit_log(ev.read_text()))
    print(out)


def rounds(case_dir: Path) -> list[int]:
    return sorted(int(m[1]) for p in case_dir.glob("answers-*.md") if (m := re.fullmatch(r"answers-(\d+)\.md", p.name)))


def cmd_addendum(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    ns = rounds(case_dir)
    out = case_dir / "evidence-addendum.md"
    parts = ["# Evidence addendum: the mediator's answers\n"]
    parts += [f"\n## Round {n}\n\n" + (case_dir / f"answers-{n}.md").read_text() for n in ns]
    out.write_text("".join(parts))
    print(f"{out} ({len(ns)} round(s))")  # the content is never printed: the caller must not read it


# --------------------------------------------------------------------------------------------- record

def split_sections(text: str) -> dict:
    found = {}
    heads = list(re.finditer(r"^#{2,4}\s+(.+?)\s*$", text, re.M))
    for i, h in enumerate(heads):
        title = h[1]
        name = next((s for s in SECTIONS if title.lower().startswith(s.lower())), None)
        if name is None or name in found:
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        found[name] = text[h.end():end].strip()
    return found


def sections_for(decision_md: str, qid: str, n_questions: int) -> dict:
    if n_questions == 1:
        return split_sections(decision_md)
    m = re.search(rf"^##\s+{re.escape(qid)}\b.*$", decision_md, re.M)
    if not m:
        return {}
    nxt = re.search(r"^##\s+(?!#)", decision_md[m.end():], re.M)
    return split_sections(decision_md[m.end(): m.end() + nxt.start() if nxt else len(decision_md)])


def count_questions(case_dir: Path) -> tuple[int, int]:
    files = sorted(case_dir.glob("questions-*.md"))
    n = sum(len(re.findall(r"^\s*\d+[.)]\s", p.read_text(), re.M)) for p in files)
    return len(files), n


def cmd_record(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    case = case_dir.name
    qs = questions(case_dir)
    for name in ("decision.json", "decision.md", "variant.json"):
        if not (case_dir / name).exists():
            die(f"{case_dir / name} is missing")
    decision = json.loads((case_dir / "decision.json").read_text())["answers"]
    forecast = json.loads((case_dir / "forecast.json").read_text()) if (case_dir / "forecast.json").exists() else {}
    var = json.loads((case_dir / "variant.json").read_text())
    decision_md = (case_dir / "decision.md").read_text()
    intent_path = case_dir / "intent.md"
    if not intent_path.exists():
        die(f"{intent_path} is missing: the forecast can't be graded without the brain dump it serves")
    intent_text = intent_path.read_text()
    iid = intent_id(intent_text)
    v = variant()
    h = home()
    ledger = h / "ledger.jsonl"
    existing = {r["run_id"] for r in read_jsonl(ledger) if r.get("type") == "decision"}
    (h / "intents").mkdir(parents=True, exist_ok=True)
    if not (h / "intents" / f"{iid}.md").exists():
        (h / "intents" / f"{iid}.md").write_text(intent_text)
    elements_note = None
    if var.get("elements") or (case_dir / "elements.json").exists():
        elements_note = write_elements(case_dir)
    dest = h / "cases" / case
    dest.mkdir(parents=True, exist_ok=True)
    for name in COPY_TO_VAULT:
        if (case_dir / name).exists():
            shutil.copy2(case_dir / name, dest / name)
    n_rounds, n_asked = count_questions(case_dir)
    ts = now_utc()
    wrote, sealed, problems = 0, 0, []
    for q in qs:
        rid = run_id(case, q["id"])
        if rid in existing:
            problems.append(f"{rid}: already in the ledger; skipped")
            continue
        ans = decision.get(q["id"], {})
        fc = forecast.get(q["id"]) or {}
        p = fc.get("p")
        row = {
            "type": "decision", "run_id": rid, "case": case, "case_dir": str(case_dir), "qid": q["id"],
            "question": q.get("text", ""), "options": q["options"], "pick": ans.get("pick"),
            "confidence": ans.get("confidence"), "answer": ans.get("answer"),
            "reasoning": sections_for(decision_md, q["id"], len(qs)),
            "forecast": {"claim": v["forecast"]["claim"], "p": p, "why": fc.get("why"),
                         "horizon": v["forecast"]["horizon"]} if p is not None else None,
            "intent_id": iid, "variant": var.get("variant"), "arm": var.get("arm"), "switches": var.get("switches"),
            "repo_sha": var.get("repo_sha"), "repo_branch": var.get("repo_branch"),
            "mediator_rounds": n_rounds, "mediator_questions": n_asked, "source": a.source,
            "recorded_at": z(ts),
        }
        append_jsonl(ledger, row)
        wrote += 1
        if p is None:
            problems.append(f"{rid}: no forecast in forecast.json; nothing sealed")
            continue
        r = fl("predict", "--ledger", str(h / "forecasts.jsonl"), "--run-id", rid, "--repo", str(REPO),
               "--base-sha", var.get("repo_sha") or repo_state()["repo_sha"], "--claim", v["forecast"]["claim"],
               "--p", str(p), "--horizon", v["forecast"]["horizon"], "--tier", v["forecast"]["tier"], "--ts", z(ts))
        if r.returncode != 0:
            problems.append(f"{rid}: forecast not sealed ({r.stderr.strip()})")
        else:
            sealed += 1
    print(f"ledger: {wrote} row(s) in {ledger}; forecasts sealed: {sealed}; intent {iid}")
    for msg in problems:
        print("  " + msg)
    if elements_note:
        print(elements_note)
    commit_vault(f"decide: record {case}")
    if any("not sealed" in m for m in problems):
        sys.exit(1)


# ------------------------------------------------------------------------------------------- elements
# Each question is an element: all its options, the active value (the pick, or Kellen's override), and the
# couplings the decider wrote to elements.json ("when Qa = x, Qb must be one of [...]"). Independent elements can
# change alone; coupled ones change together. The same block is kept in the project's own file (project.txt) so
# the choices live with the project, and the count of valid combinations says how many there are to try.

PROJECT_HEADER = """# Elements

Every design choice made for this project, with all its options, the value in use, and which choices depend on
each other, so any choice can be revisited or another combination tried and measured. Each block below is written
by /decide (`decide_ledger.py elements`) from one case and rewritten when a verdict changes a pick. Change the
case, not the block.
"""


def latest_verdicts(case: str) -> dict:
    out = {}
    for r in read_jsonl(home() / "ledger.jsonl"):
        if r.get("type") == "verdict" and str(r.get("run_id", "")).startswith(f"decide.{case}."):
            out[r["run_id"]] = r.get("verdict")
    return out


def check_couplings(couplings: list, qs: list[dict]) -> list[str]:
    ids = {q["id"]: {o["id"] for o in q["options"]} for q in qs}
    errs = []
    for i, c in enumerate(couplings, 1):
        when, needs = c.get("when"), c.get("needs")
        if not isinstance(when, dict) or not when or not isinstance(needs, dict) or not needs:
            errs.append(f"coupling {i}: needs a non-empty 'when' and 'needs'")
            continue
        for q, o in when.items():
            if o not in ids.get(q, ()):
                errs.append(f"coupling {i}: 'when' {q} = {o!r} is not an option")
        for q, allowed in needs.items():
            if not isinstance(allowed, list) or not allowed or any(x not in ids.get(q, ()) for x in allowed):
                errs.append(f"coupling {i}: 'needs' {q} in {allowed!r} is not a list of options")
    return errs


def breaks(c: dict, combo: dict) -> bool:
    return (all(combo.get(q) == o for q, o in c["when"].items())
            and any(combo.get(q) not in allowed for q, allowed in c["needs"].items()))


def count_valid(qs: list[dict], couplings: list, coupled: set) -> tuple[int | None, int]:
    """(combinations that break no coupling, all combinations). Only the coupled questions are enumerated."""
    total, free = 1, 1
    for q in qs:
        total *= len(q["options"])
        if q["id"] not in coupled:
            free *= len(q["options"])
    inner = [q for q in qs if q["id"] in coupled]
    if total // free > MAX_COMBOS:
        return None, total
    ids = [q["id"] for q in inner]
    n = sum(1 for combo in itertools.product(*[[o["id"] for o in q["options"]] for q in inner])
            if not any(breaks(c, dict(zip(ids, combo))) for c in couplings))
    return n * free, total


def cell(s) -> str:
    return " ".join(str(s or "").split()).replace("|", "\\|")


def render_elements(case_dir: Path, level: int = 1) -> str:
    qs = questions(case_dir)
    if not (case_dir / "decision.json").exists():
        die(f"{case_dir / 'decision.json'} is missing")
    decision = json.loads((case_dir / "decision.json").read_text())["answers"]
    el = json.loads((case_dir / "elements.json").read_text()) if (case_dir / "elements.json").exists() else {}
    couplings, flip = el.get("couplings") or [], el.get("flip") or {}
    errs = check_couplings(couplings, qs)
    if errs:
        die("elements.json: " + "; ".join(errs))
    case = case_dir.name
    verdicts = latest_verdicts(case)
    active, how = {}, {}
    for q in qs:
        pick = (decision.get(q["id"]) or {}).get("pick")
        v = verdicts.get(run_id(case, q["id"])) or ""
        if v.startswith("override:"):
            active[q["id"]], how[q["id"]] = v.split(":", 1)[1], f"override (pick was `{pick}`)"
        else:
            active[q["id"]], how[q["id"]] = pick, "approved" if v == "approve" else "pick, no verdict yet"
    partners: dict[str, set] = {}
    for c in couplings:
        group = set(c["when"]) | set(c["needs"])
        for q in group:
            partners.setdefault(q, set()).update(group - {q})
    valid, total = count_valid(qs, couplings, set(partners))
    h1, h2 = "#" * level, "#" * (level + 1)
    out = [f"{h1} Elements: {case}", "",
           f"From `{case_dir}`, written {local_iso(now_utc())[:10]}. Each question is an element with all its options and "
           "the value in use. Independent elements can change alone; coupled ones only together with their partners.",
           ""]
    if valid is None:
        out.append(f"Combinations: {total:,} (not counted: more than {MAX_COMBOS:,} among the coupled questions).")
    else:
        out.append(f"Combinations: {valid:,} of {total:,} break no coupling.")
    if not couplings:
        out.append("The decider listed no couplings, so every element is shown as independent.")
    out += ["", "| element | question | options (in use in bold) | in use | how | kind | would flip when |",
            "|---|---|---|---|---|---|---|"]
    for q in qs:
        qid = q["id"]
        opts = ", ".join(f"**`{o['id']}`**" if o["id"] == active[qid] else f"`{o['id']}`" for o in q["options"])
        kind = f"coupled with {', '.join(sorted(partners[qid]))}" if qid in partners else "independent"
        out.append(f"| {qid} | {cell(q.get('text'))} | {opts} | `{active[qid]}` | {how[qid]} | {kind} | {cell(flip.get(qid))} |")
    if couplings:
        out += ["", f"{h2} Couplings", ""]
        for i, c in enumerate(couplings, 1):
            when = " and ".join(f"{q} = `{o}`" for q, o in c["when"].items())
            needs = "; ".join(f"{q} must be " + " or ".join(f"`{x}`" for x in allowed) for q, allowed in c["needs"].items())
            out.append(f"{i}. When {when}: {needs}. {cell(c.get('why'))}".rstrip())
    broken = [i for i, c in enumerate(couplings, 1) if breaks(c, active)]
    if broken:
        out += ["", f"{h2} Conflicts", "",
                "The values in use break coupling " + ", ".join(map(str, broken)) + ". Re-decide one side."]
    return "\n".join(out) + "\n"


def project_file(case_dir: Path, given: str | None) -> Path | None:
    if given:
        p = Path(given).expanduser().resolve()
        (case_dir / "project.txt").write_text(str(p) + "\n")
        return p
    if (case_dir / "project.txt").exists():
        raw = (case_dir / "project.txt").read_text().strip()
        return Path(raw).expanduser().resolve() if raw else None
    return None


def keep_in_project(path: Path, case: str, block: str) -> None:
    start, end = f"<!-- decide:elements {case} -->", f"<!-- /decide:elements {case} -->"
    text = path.read_text() if path.exists() else PROJECT_HEADER
    new = f"{start}\n{block.rstrip()}\n{end}"
    if start in text and end in text:
        text = text[:text.index(start)] + new + text[text.index(end) + len(end):]
    else:
        text = text.rstrip() + "\n\n" + new + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def write_elements(case_dir: Path, project: str | None = None, copy_to_vault: bool = False) -> str:
    (case_dir / "elements.md").write_text(render_elements(case_dir))
    note = f"elements: {case_dir / 'elements.md'}"
    if copy_to_vault and (home() / "cases" / case_dir.name).is_dir():
        for name in ("elements.json", "elements.md"):
            if (case_dir / name).exists():
                shutil.copy2(case_dir / name, home() / "cases" / case_dir.name / name)
    p = project_file(case_dir, project)
    if p:
        keep_in_project(p, case_dir.name, render_elements(case_dir, level=2))
        note += f"; kept in {p} (commit it under that project's own rules)"
    else:
        note += "; no project file (project.txt), so it is kept in the case and the ledger only"
    return note


def cmd_elements(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    print(write_elements(case_dir, a.project, copy_to_vault=True))
    if (home() / "cases" / case_dir.name).is_dir():
        commit_vault(f"decide: elements {case_dir.name}")


# -------------------------------------------------------------------------------------------- verdict

def cmd_verdict(a) -> None:
    case_dir = Path(a.case).expanduser().resolve()
    if a.verdict != "approve" and not a.verdict.startswith("override:"):
        die("verdict is approve or override:<option-id>")
    rid = run_id(case_dir.name, a.qid)
    if rid not in {r["run_id"] for r in read_jsonl(home() / "ledger.jsonl") if r.get("type") == "decision"}:
        die(f"{rid} is not in the ledger; record the case first")
    append_jsonl(home() / "ledger.jsonl", {"type": "verdict", "run_id": rid, "verdict": a.verdict, "at": z(now_utc())})
    print(f"{rid}: {a.verdict}")
    if (case_dir / "elements.md").exists():
        print(write_elements(case_dir, copy_to_vault=True))
    commit_vault(f"decide: verdict {rid}")


# --------------------------------------------------------------------------------------- due / resolve

def state() -> tuple[list[dict], dict, dict]:
    h = home()
    rows = read_jsonl(h / "ledger.jsonl")
    decisions = [r for r in rows if r.get("type") == "decision"]
    verdicts = {}
    for r in rows:
        if r.get("type") == "verdict":
            verdicts[r["run_id"]] = r["verdict"]
    resolved = {r["run_id"] for r in read_jsonl(h / "resolutions.jsonl")}
    return decisions, verdicts, resolved


def due_groups() -> list[dict]:
    decisions, verdicts, resolved = state()
    now = now_utc()
    groups: dict[str, dict] = {}
    for d in decisions:
        if not d.get("forecast") or d["run_id"] in resolved:
            continue
        g = groups.setdefault(d["intent_id"], {"intent_id": d["intent_id"], "items": [], "oldest": d["recorded_at"]})
        g["items"].append({**d, "verdict": verdicts.get(d["run_id"])})
        g["oldest"] = min(g["oldest"], d["recorded_at"])
    out = []
    for g in groups.values():
        horizon = int(str(g["items"][0]["forecast"]["horizon"]).rstrip("d"))
        age = now - datetime.strptime(g["oldest"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        g["age_days"] = age.days
        g["overdue"] = age >= timedelta(days=horizon)
        g["any_override"] = any((i["verdict"] or "").startswith("override") for i in g["items"])
        path = home() / "intents" / f"{g['intent_id']}.md"
        g["intent_text"] = path.read_text() if path.exists() else "(intent file missing)"
        out.append(g)
    return sorted(out, key=lambda g: g["oldest"])


def cmd_due(a) -> None:
    groups = due_groups()
    if not groups:
        print("nothing waiting for a grade")
        return
    for g in groups:
        first = g["intent_text"].strip().splitlines()[0][:100] if g["intent_text"].strip() else ""
        flag = "OVERDUE " if g["overdue"] else ""
        print(f"{flag}intent {g['intent_id']} ({g['age_days']}d): {first}")
        for i in g["items"]:
            v = f"  [{i['verdict']}]" if i["verdict"] else ""
            print(f"    {i['run_id']}  pick={i['pick']}  p={i['forecast']['p']}{v}")


def yesno(s: str) -> bool:
    if s.lower() in ("yes", "y", "true"):
        return True
    if s.lower() in ("no", "n", "false"):
        return False
    die(f"expected yes or no, got {s!r}")


def write_resolutions(run_ids: list[str], met: bool, stepped_in: bool, note: str | None) -> None:
    at = local_iso(now_utc())
    for rid in run_ids:
        row = {"run_id": rid, "met": met, "stepped_in": stepped_in, "at": at, "by": "kellen"}
        if note:
            row["note"] = note
        append_jsonl(home() / "resolutions.jsonl", row)


def grade_all() -> None:
    h = home()
    if not (h / "forecasts.jsonl").exists():
        return
    r = fl("grade", "--ledger", str(h / "forecasts.jsonl"), "--repo", str(REPO), "--now", z(now_utc()),
           "--resolutions", str(h / "resolutions.jsonl"))
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith(("graded", "fl: error"))]
    print("\n".join(lines) or r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
        sys.exit(1)


def cmd_resolve(a) -> None:
    decisions, _, resolved = state()
    if a.intent:
        rids = [d["run_id"] for d in decisions if d["intent_id"] == a.intent and d.get("forecast")]
    else:
        rids = [d["run_id"] for d in decisions if d["run_id"] == a.run_id]
    rids = [r for r in rids if r not in resolved]
    if not rids:
        die("nothing to resolve for that id (unknown, or already graded)")
    write_resolutions(rids, yesno(a.met), yesno(a.stepped_in), a.note)
    print(f"resolved {len(rids)} forecast(s)")
    grade_all()
    commit_vault("decide: grades")


# ------------------------------------------------------------------------------------------ grade page

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>/decide grades</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>
:root{--bg:#f7f6f3;--card:#fff;--ink:#1d1d1b;--muted:#6b6a65;--line:#e3e1da;--accent:#2f5d50;--bad:#9b2c2c}
@media (prefers-color-scheme: dark){:root{--bg:#161615;--card:#1f1f1d;--ink:#ecebe6;--muted:#a09e96;--line:#34332f;--accent:#8cc5b1;--bad:#f08a8a}}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,sans-serif}
main{max-width:820px;margin:0 auto;padding:24px 18px 110px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:0 0 12px}
pre{white-space:pre-wrap;font:13px ui-monospace,Menlo,monospace;background:var(--bg);padding:8px;border-radius:6px;max-height:260px;overflow:auto}
.muted{color:var(--muted);font-size:13.5px}label{margin-right:14px}textarea{width:100%;min-height:50px;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:6px}
.bar{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-top:1px solid var(--line);padding:12px}.bar div{max-width:820px;margin:0 auto;display:flex;gap:10px;align-items:center}
#st{flex:1;color:var(--muted)}button{font:inherit;font-weight:600;padding:8px 16px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink)}
button.p{background:var(--accent);color:#fff;border-color:var(--accent)}button:disabled{opacity:.45}#closed{display:none;background:var(--bad);color:#fff;padding:10px;text-align:center;font-weight:600}
</style></head><body><div id="closed">This sheet has closed. Tell Claude to reopen it.</div><main id="f">
<h1>/decide grades</h1><p class="muted">For each brain dump: did what shipped satisfy it, and did you have to step in
(override a pick, rescue the work, or answer a blocking question)? Skip any that isn't ready; it stays on the list.</p>
__CARDS__<div class="card"><b>Notes</b><textarea id="notes"></textarea></div></main>
<div class="bar"><div><span id="st"></span><button id="hold">Hold</button><button id="ok" class="p">Save grades</button></div></div>
<script>
const IDS=__IDS__;
function val(n){const e=document.querySelector(`input[name="${n}"]:checked`);return e?e.value:null}
function grades(){return IDS.map(id=>({intent:id,met:val("met-"+id),stepped_in:val("si-"+id),note:document.getElementById("n-"+id).value}))}
function upd(){const g=grades();const done=g.filter(x=>x.met&&x.stepped_in).length;document.getElementById("st").textContent=`${done} of ${g.length} graded`;document.getElementById("ok").disabled=done===0}
async function send(d){try{const r=await fetch("/done",{method:"POST",body:JSON.stringify({decision:d,grades:grades(),notes:document.getElementById("notes").value})});if(!r.ok)throw 0;document.body.innerHTML="<main><div class=card><h2>Sent.</h2><p class=muted>You can close this tab.</p></div></main>"}catch(e){document.getElementById("closed").style.display="block"}}
document.addEventListener("change",upd);document.getElementById("ok").onclick=()=>send("approve");document.getElementById("hold").onclick=()=>send("hold");
setInterval(async()=>{try{const r=await fetch("/",{cache:"no-store"});if(!r.ok)throw 0}catch(e){document.getElementById("closed").style.display="block"}},45000);upd();
</script></body></html>"""


def cmd_grade_page(a) -> None:
    groups = due_groups()
    if not groups:
        die("nothing waiting for a grade")
    cards = []
    for g in groups:
        iid = g["intent_id"]
        items = "".join(
            f"<li>{html.escape(i['question'] or i['qid'])}: picked <b>{html.escape(str(i['pick']))}</b>, "
            f"forecast p={i['forecast']['p']}{' · <b>' + html.escape(i['verdict']) + '</b>' if i['verdict'] else ''}</li>"
            for i in g["items"])
        si_yes = " checked" if g["any_override"] else ""
        cards.append(
            f"<div class='card'><b>Brain dump {iid}</b> <span class='muted'>{g['age_days']} days"
            f"{' · overdue' if g['overdue'] else ''}{' · you overrode a pick' if g['any_override'] else ''}</span>"
            f"<pre>{html.escape(g['intent_text'])}</pre><ul>{items}</ul>"
            f"<div>Met? <label><input type=radio name='met-{iid}' value=yes>yes</label>"
            f"<label><input type=radio name='met-{iid}' value=no>no</label></div>"
            f"<div>You stepped in? <label><input type=radio name='si-{iid}' value=yes{si_yes}>yes</label>"
            f"<label><input type=radio name='si-{iid}' value=no>no</label></div>"
            f"<textarea id='n-{iid}' placeholder='note (optional)'></textarea></div>")
    page = PAGE.replace("__CARDS__", "".join(cards)).replace("__IDS__", json.dumps([g["intent_id"] for g in groups]))
    Path(a.out).write_text(page)
    print(f"{a.out} ({len(groups)} brain dump(s)); serve it with: python3 ~/.claude/tools/checkpoint.py {a.out}")


def cmd_apply_grades(a) -> None:
    # The checkpoint helper prints its URL line first and the page's JSON after it; take the last JSON line.
    lines = [ln for ln in Path(a.result).read_text().splitlines() if ln.lstrip().startswith("{")]
    if not lines:
        die(f"{a.result} holds no page result")
    data = json.loads(lines[-1])
    if data.get("decision") != "approve":
        die("the page was held; nothing written")
    decisions, _, resolved = state()
    n = 0
    for g in data.get("grades", []):
        if not g.get("met") or not g.get("stepped_in"):
            continue
        rids = [d["run_id"] for d in decisions
                if d["intent_id"] == g["intent"] and d.get("forecast") and d["run_id"] not in resolved]
        if rids:
            write_resolutions(rids, g["met"] == "yes", g["stepped_in"] == "yes", g.get("note") or None)
            n += len(rids)
    print(f"resolved {n} forecast(s)")
    if n:
        grade_all()
        commit_vault("decide: grades")


# --------------------------------------------------------------------------------------------- report

def brier(pairs: list[tuple[float, int]]) -> float | None:
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else None


def cmd_report(a) -> None:
    decisions, verdicts, _ = state()
    h = home()
    recs = read_jsonl(h / "forecasts.jsonl")
    final = {r["run_id"]: r["outcome"] for r in recs if r.get("type") == "outcome" and r["outcome"] != "censored"}
    by_arm: dict[str, list] = {}
    for d in decisions:
        by_arm.setdefault(d.get("arm") or "?", []).append(d)
    print(f"{'arm':<10} {'decided':>7} {'graded':>6} {'met w/o K':>9} {'mean p':>6} {'brier':>6} {'overrides':>9}")
    for arm, ds in sorted(by_arm.items()):
        graded = [(d["forecast"]["p"], final[d["run_id"]]) for d in ds if d.get("forecast") and d["run_id"] in final]
        rate = f"{sum(y for _, y in graded) / len(graded):.2f}" if graded else "-"
        mp = f"{sum(p for p, _ in graded) / len(graded):.2f}" if graded else "-"
        b = brier(graded)
        ov = sum(1 for d in ds if (verdicts.get(d["run_id"]) or "").startswith("override"))
        print(f"{arm:<10} {len(ds):>7} {len(graded):>6} {rate:>9} {mp:>6} {(f'{b:.3f}' if b is not None else '-'):>6} {ov:>9}")
    if (h / "forecasts.jsonl").exists():
        r = fl("report", "--ledger", str(h / "forecasts.jsonl"), "--k", str(a.k))
        if r.stdout.strip():
            print("\nforecast-ledger:\n" + r.stdout.rstrip())


# ----------------------------------------------------------------------------------------------- main

def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="decide_ledger", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new-case"); p.add_argument("case"); p.add_argument("--arm", help="force an arm (evals only)")
    p.add_argument("--project", help="the project file this case's elements are kept in (written to project.txt)")
    p = sub.add_parser("elements"); p.add_argument("case")
    p.add_argument("--project", help="the project file to keep the elements block in (saved to project.txt)")
    p = sub.add_parser("prep"); p.add_argument("case")
    p = sub.add_parser("addendum"); p.add_argument("case")
    p = sub.add_parser("record"); p.add_argument("case"); p.add_argument("--source", default="live")
    p = sub.add_parser("verdict"); p.add_argument("case"); p.add_argument("qid"); p.add_argument("verdict")
    sub.add_parser("due")
    p = sub.add_parser("resolve")
    g = p.add_mutually_exclusive_group(required=True); g.add_argument("--intent"); g.add_argument("--run-id")
    p.add_argument("--met", required=True); p.add_argument("--stepped-in", required=True); p.add_argument("--note")
    p = sub.add_parser("grade-page"); p.add_argument("out")
    p = sub.add_parser("apply-grades"); p.add_argument("result")
    p = sub.add_parser("report"); p.add_argument("--k", type=int, default=5)
    a = ap.parse_args(argv)
    {"new-case": cmd_new_case, "prep": cmd_prep, "addendum": cmd_addendum, "record": cmd_record, "elements": cmd_elements,
     "verdict": cmd_verdict, "due": cmd_due, "resolve": cmd_resolve, "grade-page": cmd_grade_page,
     "apply-grades": cmd_apply_grades, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
