"""Benchmark hold-out suite (task M2-09; blueprint 7.8)."""
import json

import pytest

from services.population.data_sources import AB
from services.trust import benchmarks as bm


def test_the_suite_meets_the_blueprint_and_plan_minimums():
    card = bm.split_card()
    assert card["questions_total"] >= 20, "blueprint 7.8 asks for 20-30 hold-out questions"
    assert card["questions_scorable"] >= 10, "the plan asks for at least 10 scorable for the final"
    assert card["meets_blueprint_minimum"] and card["meets_final_minimum"]


def test_every_question_carries_its_published_figure_and_where_it_came_from():
    for q in bm.questions():
        assert 0.0 <= q["observed"] <= 1.0
        assert q["question"] and q["response"]
        assert q["page"], f"{q['key']} must cite the page it was read from"
        assert q["precision"] in ("exact", "approximate", "derived_sum")
        if q["precision"] == "derived_sum":
            assert abs(sum(q["components"].values()) - q["observed"]) < 0.011


def test_the_source_is_registered_as_a_holdout_and_not_used_for_construction():
    src = bm.load()["_source"]
    from services.population import registry
    entry = registry.by_id(src["registry_id"])
    assert entry["used_for"] == ["benchmark_holdout"]
    assert "persona_construction" not in entry["used_for"]


def test_hold_out_answers_are_not_in_the_construction_data():
    """The whole point of a hold-out: construction must never have seen the 2025 answers.

    The construction file may hold 2022 figures for the same questions (those are what the
    attitude model anchors on and predicts forward from), and the Wave IX media and internet
    items, which the benchmark excludes. It may hold nothing else from Wave IX.
    """
    holdout_keys = {q["key"] for q in bm.questions()}
    construction_keys = {k for k in AB if not k.startswith("_")}
    assert not (holdout_keys & construction_keys), "a hold-out question is stored in the construction data"

    allowed_2025 = {"no_internet_2025", "online_daily_2025", "news_tv_2025", "news_social_2025"}
    for key in construction_keys - {"anchors_2022"}:
        assert key.endswith("_2022") or key in allowed_2025, \
            f"{key} is a Wave IX attitude item and belongs in the hold-out, not in construction"

    anchors = {k for k in AB["anchors_2022"] if not k.startswith("_")}
    assert all(k.endswith("_2022") for k in anchors), "anchors are 2022 figures, never 2025 answers"
    for leaked in ("economy_bad_2025", "top_issue_cost_of_living_2025"):
        assert leaked not in AB


def test_the_split_records_what_was_excluded_and_why():
    card = bm.split_card()
    assert card["excluded_because_used_in_construction"]
    assert any("internet" in x for x in card["excluded_because_used_in_construction"])
    assert any("news" in x for x in card["excluded_because_used_in_construction"])
    assert "never fitted" in card["tuning_rule"] or "never" in card["tuning_rule"]


def test_questions_the_model_cannot_answer_stay_in_the_suite_with_a_reason():
    unscored = bm.unscorable()
    assert unscored, "pretending we can answer everything would be the dishonest option"
    for q in unscored:
        assert q["not_modelled_reason"]
    assert len(bm.scorable()) + len(unscored) == len(bm.questions())


def test_tolerance_follows_the_surveys_own_margin_of_error():
    exact = next(q for q in bm.questions() if q["precision"] == "exact")
    approx = next(q for q in bm.questions() if q["precision"] == "approximate")
    assert bm.tolerance(exact) == pytest.approx(0.03)
    assert bm.tolerance(approx) > bm.tolerance(exact), "a 'roughly 60 percent' figure needs more slack"


def test_a_malformed_suite_is_refused(tmp_path, monkeypatch):
    bad = {"_source": bm.load()["_source"], "_split": bm.load()["_split"], "_precision": {},
           "questions": [{"key": "x", "question": "q", "response": "r", "observed": 0.5,
                          "precision": "exact", "page": 1, "modelled": False,
                          "not_modelled_reason": "fixture"}]}
    p = tmp_path / "bad.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    monkeypatch.setattr(bm, "BENCHMARK_DIR", tmp_path)
    bm.load.cache_clear()
    with pytest.raises(bm.BenchmarkError, match="at least 20"):
        bm.load("bad")
    bm.load.cache_clear()
