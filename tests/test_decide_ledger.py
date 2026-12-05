"""decide_ledger.py end to end, against the real forecast-ledger, in a temporary ledger home. No model calls."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "decide_ledger.py"
CASE = "2026-12-05-test-case"


@pytest.fixture
def env(tmp_path):
    e = {**os.environ, "DECIDE_HOME": str(tmp_path / "home"), "DECIDE_NO_GIT": "1", "DECIDE_NOW": "2026-12-05T21:00:00Z"}
    return e


def run(env, *args, ok=True):
    r = subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], env=env, capture_output=True, text=True)
    if ok:
        assert r.returncode == 0, r.stdout + r.stderr
    return r


@pytest.fixture
def case(tmp_path):
    d = tmp_path / CASE
    d.mkdir()
    (d / "question.md").write_text("## Q1\nWhere should the ledger live?\n- a-home: A\n- b-home: B\n## Q2\nHow often?\n- daily: D\n- weekly: W\n")
    (d / "questions.json").write_text(json.dumps([
        {"id": "Q1", "text": "Where should the ledger live?", "options": [{"id": "a-home", "label": "A"}, {"id": "b-home", "label": "B"}]},
        {"id": "Q2", "text": "How often?", "options": [{"id": "daily", "label": "D"}, {"id": "weekly", "label": "W"}]},
    ]))
    (d / "context.md").write_text("raw context, with opinions\n")
    (d / "intent.md").write_text("I want decisions saved and checked without me being the bottleneck.\n")
    return d


def decide(case_dir, p1=0.7, p2=0.4):
    (case_dir / "decision.md").write_text(
        "# Decision\n## Q1\n### Answer\nA home.\n### Reasoning\n1. cites E1\n### Strongest case against\nX\n"
        "### What would change this answer\nY\n### Confidence\nmedium\n"
        "## Q2\n### Answer\nWeekly.\n### Reasoning\n1. cites E2\n### Strongest case against\nZ\n"
        "### What would change this answer\nW\n### Confidence\nlow\n")
    (case_dir / "decision.json").write_text(json.dumps({"answers": {
        "Q1": {"pick": "a-home", "confidence": "medium", "answer": "A home."},
        "Q2": {"pick": "weekly", "confidence": "low", "answer": "Weekly."}}}))
    (case_dir / "forecast.json").write_text(json.dumps({"Q1": {"p": p1, "why": "w1"}, "Q2": {"p": p2, "why": "w2"}}))


def ledger_rows(env):
    p = Path(env["DECIDE_HOME"]) / "ledger.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()]


def test_new_case_assigns_an_arm_from_variant(env, case):
    out = run(env, "new-case", case).stdout
    v = json.loads((case / "variant.json").read_text())
    assert v["arm"] in ("hybrid", "pull-only") and v["arm"] in out
    assert v["assigned"] == "random" and len(v["repo_sha"]) == 40
    assert run(env, "new-case", case, ok=False).returncode == 1  # never reassigned


def test_new_case_forced_arm(env, case):
    run(env, "new-case", case, "--arm", "off")
    assert json.loads((case / "variant.json").read_text())["assigned"] == "forced"


def test_prep_drops_the_audit_log(env, case):
    (case / "evidence.md").write_text("# Neutral evidence\n## Claims\n- c\n## Data gaps\n- g\n## Stripped (audit log)\n- \"clearly better\" — removed\n")
    run(env, "prep", case)
    text = (case / "evidence.decider.md").read_text()
    assert "Data gaps" in text and "clearly better" not in text and "Stripped" not in text


def test_addendum_merges_rounds_in_order_without_printing_them(env, case):
    (case / "answers-2.md").write_text("SECOND\n")
    (case / "answers-1.md").write_text("FIRST\n")
    out = run(env, "addendum", case).stdout
    text = (case / "evidence-addendum.md").read_text()
    assert text.index("FIRST") < text.index("SECOND")
    assert "FIRST" not in out and "2 round(s)" in out


def test_record_writes_rows_and_seals_forecasts(env, case):
    run(env, "new-case", case, "--arm", "hybrid")
    (case / "questions-1.md").write_text("1. How much?\n2. When?\n")
    decide(case)
    out = run(env, "record", case).stdout
    assert "2 row(s)" in out and "forecasts sealed: 2" in out
    rows = ledger_rows(env)
    assert [r["run_id"] for r in rows] == [f"decide.{CASE}.Q1", f"decide.{CASE}.Q2"]
    assert rows[0]["pick"] == "a-home" and rows[0]["reasoning"]["Answer"] == "A home."
    assert rows[1]["reasoning"]["Strongest case against"] == "Z"
    assert rows[0]["mediator_questions"] == 2 and rows[0]["arm"] == "hybrid"
    home = Path(env["DECIDE_HOME"])
    preds = [json.loads(x) for x in (home / "forecasts.jsonl").read_text().splitlines()]
    assert [(p["claim"], p["p"]) for p in preds] == [("met_without_kellen", 0.7), ("met_without_kellen", 0.4)]
    assert (home / "intents" / f"{rows[0]['intent_id']}.md").exists()
    assert (home / "cases" / CASE / "decision.md").exists()
    out2 = run(env, "record", case).stdout  # a second record adds nothing
    assert "0 row(s)" in out2 and len(ledger_rows(env)) == 2


def test_record_refuses_without_intent(env, case):
    run(env, "new-case", case)
    decide(case)
    (case / "intent.md").unlink()
    assert run(env, "record", case, ok=False).returncode == 1


def test_due_resolve_grade_report(env, case):
    run(env, "new-case", case, "--arm", "pull-only")
    decide(case)
    run(env, "record", case)
    run(env, "verdict", case, "Q2", "override:daily")
    due = run(env, "due").stdout
    assert "[override:daily]" in due and f"decide.{CASE}.Q1" in due
    iid = ledger_rows(env)[0]["intent_id"]
    env2 = {**env, "DECIDE_NOW": "2026-12-20T17:00:00Z"}
    out = run(env2, "resolve", "--intent", iid, "--met", "yes", "--stepped-in", "no").stdout
    assert "resolved 2 forecast(s)" in out and "graded: 2 outcome(s) appended" in out
    assert run(env2, "due").stdout.strip() == "nothing waiting for a grade"
    rep = run(env2, "report").stdout
    line = next(ln for ln in rep.splitlines() if ln.startswith("pull-only"))
    assert line.split()[1:4] == ["2", "2", "1.00"]  # decided, graded, met-without-Kellen rate
    assert line.split()[-1] == "1"  # one override on record


def test_grade_page_and_apply(env, case, tmp_path):
    run(env, "new-case", case)
    decide(case)
    run(env, "record", case)
    page = tmp_path / "grades.html"
    run(env, "grade-page", page)
    iid = ledger_rows(env)[0]["intent_id"]
    assert iid in page.read_text()
    result = tmp_path / "result.txt"
    result.write_text("checkpoint page: http://127.0.0.1:1/\n" + json.dumps(
        {"decision": "approve", "grades": [{"intent": iid, "met": "no", "stepped_in": "no", "note": ""}]}) + "\n")
    out = run({**env, "DECIDE_NOW": "2026-12-21T00:00:00Z"}, "apply-grades", result).stdout
    assert "resolved 2 forecast(s)" in out
    res = [json.loads(x) for x in (Path(env["DECIDE_HOME"]) / "resolutions.jsonl").read_text().splitlines()]
    assert {r["met"] for r in res} == {False}
