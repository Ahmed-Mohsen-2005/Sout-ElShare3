"""Evaluation runner, confidence rubric, Trust Agent and dashboard (tasks M2-10..M2-13)."""
import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app
from services.population import attitudes
from services.trust import benchmarks, claims, confidence, dashboard, evaluation

c = TestClient(app)


@pytest.fixture(scope="module")
def ev():
    return evaluation.run(n=250, seed=7, repeats=2)


# --------------------------------------------------------------------------- M2-10
def test_every_scorable_question_is_scored_against_its_published_figure(ev):
    assert ev["questions_total"] == len(benchmarks.questions())
    assert ev["questions_scored"] == len(benchmarks.scorable()) >= 10
    for q in ev["questions"]:
        if q["scored"]:
            assert 0.0 <= q["predicted"] <= 1.0
            assert q["absolute_error"] == pytest.approx(abs(q["predicted"] - q["observed"]), abs=1e-4)
            assert isinstance(q["within_tolerance"], bool)
        else:
            assert q["predicted"] is None and q["reason"]


def test_the_result_contains_real_numbers_and_invents_none(ev):
    h = ev["headline"]
    assert 0.0 <= h["mean_absolute_error"] <= 1.0
    assert h["worst_error"] >= h["mean_absolute_error"]
    assert h["within_tolerance"] <= ev["questions_scored"]
    scored = [q for q in ev["questions"] if q["scored"]]
    assert h["worst_question"] == max(scored, key=lambda q: q["absolute_error"])["key"]


def test_metrics_are_chosen_for_the_benchmark_design_not_out_of_habit(ev):
    """Blueprint 7.8: aggregate benchmarks cannot support a log loss against real outcomes."""
    for q in ev["questions"]:
        assert "log_loss" not in q["metrics_used"]
        assert "absolute_error" in q["metrics_used"]
    assert any("Brier score or log loss against real outcomes" in lim for lim in ev["limitations"])


def test_subgroup_errors_are_reported_where_the_report_prints_a_subgroup(ev):
    rows = ev["subgroups"]["rows"]
    assert rows, "the report prints a few subgroup figures and we score them"
    for r in rows:
        assert r["n"] >= 20 and "absolute_error" in r
    assert ev["subgroups"]["error_gap"]["gap"] is not None
    assert "microdata" in ev["subgroups"]["limitation"]


def test_repeat_run_stability_is_measured_across_independent_populations(ev):
    assert ev["repeats"] == 2
    for key, s in ev["stability"]["by_question"].items():
        assert s["runs"] == 2 and s["sd"] is not None
    assert ev["stability"]["worst_sd"] < 0.15, "the same model on a fresh population should not swing wildly"


def test_response_collapse_is_checked(ev):
    assert ev["diversity"]["answer_pattern"]["collapsed"] is False
    assert ev["diversity"]["answer_pattern"]["distinct"] > 5


def test_anchored_and_prior_questions_are_reported_separately(ev):
    kinds = ev["by_intercept_kind"]
    assert kinds["anchored"]["questions"] >= 3
    assert kinds["prior"]["questions"] >= 5
    assert "out-of-sample" in kinds["anchored"]["note"]


def test_the_result_records_the_versions_that_produced_it(ev):
    v = ev["versions"]
    assert v["attitude_model"] and v["evaluation_code"] and v["benchmark_id"]
    assert v["dataset_versions"]["hiecs"] and v["sampling_method"]


def test_results_can_be_stored_and_read_back():
    stored = evaluation.run(n=120, seed=3, repeats=1, store=True)
    assert stored["validation_result_id"]
    back = evaluation.latest()
    assert back["validation_result_id"] == stored["validation_result_id"]
    assert back["headline"] == stored["headline"]
    assert any(h["id"] == stored["validation_result_id"] for h in evaluation.history())


def test_the_same_seed_gives_the_same_evaluation():
    a = evaluation.run(n=120, seed=11, repeats=1)
    b = evaluation.run(n=120, seed=11, repeats=1)
    assert a["headline"] == b["headline"]


# --------------------------------------------------------------------------- M2-11
def test_a_label_is_never_hard_coded(ev):
    card = confidence.rubric_card()
    assert card["version"] == "v2"
    assert "never set by hand" in card["never"]
    assert set(card["levels"]) == {"scenario", "question", "segment", "recommendation"}


def test_a_perfect_scenario_is_still_capped_by_the_evidence(ev):
    good = confidence.for_scenario({"interested_ci": [40, 45], "herding": {"flag": False}},
                                   {"sd": 1.0, "runs": 3}, 500, "published", "rules", False, ev)
    assert good["points"] == good["of"], "this scenario passes every check"
    assert good["label"] == "moderate", "but the benchmark and the fallback sampler cap it"
    assert any("microdata" in r for r in good["ceiling"]["reasons"])


def test_a_weak_scenario_gets_a_low_label(ev):
    weak = confidence.for_scenario({"interested_ci": [10, 60], "herding": {"flag": True}},
                                   {"sd": 12.0, "runs": 3}, 20, "assumption", "rules", True, ev)
    assert weak["label"] == "low"
    assert any("only 20 agents" in r for r in weak["reasons"])
    assert any("herding" in r for r in weak["reasons"])


def test_question_level_confidence_follows_the_benchmark_error(ev):
    scored = sorted([q for q in ev["questions"] if q["scored"]], key=lambda q: q["absolute_error"])
    best = confidence.for_question(scored[0]["key"], ev)
    worst = confidence.for_question(scored[-1]["key"], ev)
    assert confidence.LABELS.index(best["label"]) <= confidence.LABELS.index(worst["label"])
    assert best["reasons"] and worst["reasons"]


def test_an_unmodelled_question_is_low_confidence_with_the_reason(ev):
    key = benchmarks.unscorable()[0]["key"]
    r = confidence.for_question(key, ev)
    assert r["label"] == "low" and "not modelled" in r["reasons"][0]
    assert confidence.for_question("made_up", ev)["label"] == "low"


def test_segment_confidence_drops_when_the_segment_is_thin(ev):
    big = confidence.for_segment("Urban", 200, ev)
    small = confidence.for_segment("South Sinai", 4, ev)
    assert confidence.LABELS.index(big["label"]) <= confidence.LABELS.index(small["label"])
    assert any("only 4 agents" in r for r in small["reasons"])


def test_a_recommendation_is_as_strong_as_its_weakest_evidence(ev):
    strong = confidence.for_segment("Urban", 300, ev)
    weak = confidence.for_segment("Tiny", 3, ev)
    rec = confidence.for_recommendation([strong, weak])
    assert rec["label"] == weak["label"]
    assert rec["rests_on"] and "weakest link" in rec["reasons"][0]
    assert confidence.for_recommendation([])["label"] == "low"


def test_without_a_benchmark_nothing_rises_above_low():
    cap = confidence.ceiling(None)
    assert cap["cap"] == "low" and "no hold-out benchmark" in cap["reasons"][0]


# --------------------------------------------------------------------------- M2-12
@pytest.fixture(scope="module")
def run_and_report():
    run = c.post("/api/study", json={"engine": "rules", "n": 40}).json()
    html = c.get(f"/api/runs/{run['run_id']}/report").text
    return run, html


def test_the_trust_agent_passes_a_report_whose_claims_all_trace_to_the_run(run_and_report, ev):
    run, html = run_and_report
    a = claims.audit(run, html, ev)
    assert a["passed"] is True, a["failed_checks"]
    assert a["unsupported_claim_rate"] == 0.0
    assert a["checks"]["claims"]["claims_checked"] > 50


def invented_percentage(run) -> float:
    """A percentage this run does not contain, and cannot be a rounding of one it does.

    Hard-coding a number here would make the test depend on luck: a fabricated 88.7% that happens
    to sit within rounding distance of a real 89% is a supported claim, correctly. The mechanism
    under test is "a number with no stored source fails the report", so the test asks the index
    for a number with no stored source.
    """
    stored = claims._numbers_in(run)
    for tenth in range(1, 1000):
        value = tenth / 10
        if claims._match(value, stored, 0.5, "%") is None:
            return value
    raise AssertionError("every percentage between 0.1 and 99.9 traces to this run")


def test_a_claim_with_no_stored_source_fails_the_report(run_and_report, ev):
    """The acceptance criterion of M2-12."""
    run, html = run_and_report
    invented = invented_percentage(run)
    doctored = html + f"<p>Stated intent reached {invented}% among rural women.</p>"
    a = claims.audit(run, doctored, ev)
    assert a["passed"] is False and "claims" in a["failed_checks"]
    assert a["checks"]["claims"]["unsupported_count"] >= 1
    assert any(u["value"] == invented for u in a["checks"]["claims"]["unsupported"])


def test_a_fabrication_within_rounding_distance_of_a_real_figure_is_not_flagged(run_and_report, ev):
    """The limit of this check, stated rather than hidden.

    The Trust Agent matches numbers, so it cannot tell a fabricated 88.7% from a rounding of a
    real 89%. It catches invention, not a near miss, and the report says so.
    """
    run, html = run_and_report
    stored = claims._numbers_in(run)
    near = next((round(v - 0.3, 1) for v, paths in stored.items()
                 if 1 < v < 100 and any("_pct" in p for p in paths)), None)
    if near is None:
        pytest.skip("this run has no percentage figure to sit next to")
    a = claims.check_text(html + f"<p>Intent hit {near}% in Aswan.</p>", run)
    assert not any(u["value"] == near for u in a["unsupported"])


def test_forbidden_phrases_are_caught(run_and_report, ev):
    run, html = run_and_report
    for phrase, _ in [("We surveyed 400 real consumers in Cairo.", None),
                      ("This model is 95% accurate.", None),
                      ("This price will generate the most revenue, guaranteed.", None)]:
        a = claims.check_text(phrase, run)
        assert a["forbidden_phrases"], f"{phrase!r} should have been caught"


def test_a_disclaimer_is_not_treated_as_a_forbidden_claim(run_and_report):
    run, _ = run_and_report
    a = claims.check_text("This is not a survey of real people and never a market forecast.", run)
    assert a["forbidden_phrases"] == []


def test_a_report_that_never_says_it_is_simulated_fails(run_and_report):
    run, _ = run_and_report
    a = claims.check_text("Stated intent was high.", run)
    assert a["missing_required"] and a["passed"] is False


def test_provenance_and_uncertainty_checks_read_the_stored_run(run_and_report, ev):
    run, _ = run_and_report
    p = claims.check_provenance(run)
    assert p["passed"] and p["checked"] > 100
    u = claims.check_uncertainty(run)
    assert u["passed"], u["problems"]


def test_a_run_whose_measure_has_no_provenance_fails(run_and_report):
    run, _ = run_and_report
    broken = {**run, "variants": [{**run["variants"][0]}]}
    broken["variants"][0]["summary"] = {**broken["variants"][0]["summary"]}
    broken["variants"][0]["summary"]["measures"] = {"made_up": {"value": 1}}
    p = claims.check_provenance(broken)
    assert p["passed"] is False and any("made_up" in x for x in p["problems"])


def test_a_run_with_a_stale_rubric_is_flagged(run_and_report):
    run, _ = run_and_report
    stale = {**run, "variants": [{**run["variants"][0]}]}
    stale["variants"][0]["summary"] = {**stale["variants"][0]["summary"],
                                       "confidence": {"label": "higher", "rubric": "v1", "reasons": ["x"]}}
    u = claims.check_uncertainty(stale)
    assert u["passed"] is False and any("rubric" in p for p in u["problems"])


def test_validation_status_is_stated_honestly(ev):
    assert claims.check_validation_status(None)["status"] == "unvalidated"
    ok = claims.check_validation_status(ev)
    assert ok["status"] == "validated_on_holdout" and ok["questions_not_scored"] > 0


# --------------------------------------------------------------------------- M2-13
def test_the_dashboard_shows_every_section_the_blueprint_lists(ev):
    o = dashboard.overview(ev)
    for section in ("dataset_coverage", "benchmark", "benchmark_results", "calibration",
                    "subgroup_performance", "confidence", "missingness", "assumptions",
                    "versions", "reproducibility", "limitations", "stability", "diversity"):
        assert o[section] is not None, f"{section} is missing"
    assert o["limitations"], "known limitations are never empty"
    assert "simulated" in o["label"]


def test_the_dashboard_says_the_holdout_was_never_tuned_on(ev):
    cal = dashboard.overview(ev)["calibration"]
    assert cal["holdout_untouched"] is True
    assert cal["attitude_model_calibration"]["status"] == "none"
    assert "stops measuring anything" in cal["attitude_model_calibration"]["why"]


def test_every_assumption_says_what_would_replace_it():
    for a in dashboard.assumptions():
        assert a["method"] and a["replace_from"]


def test_reproducibility_lists_what_a_replay_needs():
    r = dashboard.reproducibility()
    assert "seed" in r["stored_per_run"] and "audience definition" in r["stored_per_run"]
    assert r["verified_by"]


# --------------------------------------------------------------------------- endpoints
def test_trust_endpoints_return_real_numbers():
    o = c.get("/api/v1/trust/center").json()
    assert o["benchmark_results"]["headline"]["mean_absolute_error"] is not None
    assert c.get("/api/v1/trust/benchmark-suite").json()["questions_total"] >= 20
    ev = c.get("/api/v1/trust/evaluations").json()
    assert ev["questions_scored"] >= 10
    assert c.get("/api/v1/trust/confidence/rubric").json()["rubric"]["version"] == "v2"
    assert c.get("/api/v1/trust/model-card").json()["version"] == attitudes.ATTITUDE_MODEL_VERSION
    assert c.get("/api/v1/trust/confidence/question/economy_bad").json()["level"] == "question"


def test_the_audit_endpoint_fails_a_doctored_report():
    run = c.post("/api/study", json={"engine": "rules", "n": 30}).json()
    html = c.get(f"/api/runs/{run['run_id']}/report").text
    ok = c.post("/api/v1/trust/audit", json={"run": run, "text": html}).json()
    assert ok["passed"] is True
    invented = invented_percentage(run)
    bad = c.post("/api/v1/trust/audit",
                 json={"run": run, "text": html + f"<p>Intent hit {invented}% in Aswan.</p>"}).json()
    assert bad["passed"] is False
    assert c.post("/api/v1/trust/audit", json={"run": {}, "text": ""}).status_code == 400


def test_running_an_evaluation_through_the_api():
    r = c.post("/api/v1/trust/evaluations/run", json={"n": 100, "repeats": 1})
    assert r.status_code == 200 and r.json()["questions_scored"] >= 10
    assert c.post("/api/v1/trust/evaluations/run", json={"n": 5}).status_code == 422
