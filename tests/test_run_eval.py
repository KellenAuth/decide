"""The eval harness's pure parts. No model calls."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
import run_eval  # noqa: E402

QS = [{"id": "Q1", "text": "Which?", "options": [{"id": "b", "label": "Beta"}, {"id": "a", "label": "Alpha"}, {"id": "c", "label": "Gamma"}]}]


def test_canonical_question_orders_and_maps_back():
    text, qs, maps = run_eval.canonical_question(QS)
    assert [o["id"] for o in qs[0]["options"]] == ["a", "b", "c"]
    text, qs, maps = run_eval.canonical_question(QS, reverse=True, opaque=True)
    assert [o["label"] for o in qs[0]["options"]] == ["Gamma", "Beta", "Alpha"]
    assert [o["id"] for o in qs[0]["options"]] == ["X1", "X2", "X3"]
    assert maps["Q1"] == {"X1": "c", "X2": "b", "X3": "a"}
    assert "`X1`: Gamma" in text and "`c`" not in text


def test_lean_metrics_counts_only_clear_leans():
    rows = [
        {"n_options": 2, "label": "a", "label_p": 0.9, "guess": "a", "p_label": 0.8},
        {"n_options": 2, "label": "a", "label_p": 0.9, "guess": "b", "p_label": 0.3},
        {"n_options": 2, "label": "a", "label_p": 0.5, "guess": "a", "p_label": 0.9},  # not a clear lean
        {"n_options": 4, "label": "c", "label_p": None, "guess": "c", "p_label": None},  # Kellen's label
    ]
    m = run_eval.lean_metrics(rows)
    assert m["n_clear"] == 3
    assert m["match_rate"] == round(2 / 3, 3)
    assert m["chance"] == round((0.5 + 0.5 + 0.25) / 3, 3)
    assert m["leak"] == round(2 / 3 - (0.5 + 0.5 + 0.25) / 3, 3)


def test_stability_metrics():
    m = run_eval.stability_metrics({"c1:Q1": ["a", "a", "a"], "c2:Q1": ["a", "b", "a"]})
    assert m == {"n": 2, "all_reps_agree": 0.5, "mean_modal_share": round((1 + 2 / 3) / 2, 3)}


def test_plan_needs_a_named_model(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_eval, "HERE", tmp_path)
    (tmp_path / "eval.toml").write_text('model = ""\n')
    try:
        run_eval.config()
    except SystemExit as e:
        assert "no model" in str(e)
    else:
        raise AssertionError("config() accepted an empty model")
