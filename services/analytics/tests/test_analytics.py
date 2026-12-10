"""Task M3-07: segments, price response, themes, sensitivity and AnalysisResult rows."""
import asyncio
import math
import random

from services.analytics import clustering, pricing, segments, stats
from services.analytics.analysis import brand_preference, summarize
from services.analytics.results import analysis_results
from services.analytics.sensitivity import PARAMETERS, sensitivity
from services.api.app import schemas as S
from services.simulation.tests.conftest import make_brief


# ---------- stats ----------

def test_share_interval_is_the_bootstrap_limit():
    rng = random.Random(1)
    flags = [rng.random() < 0.3 for _ in range(200)]
    exact = stats.share_interval(flags)
    boot = stats.bootstrap([int(f) for f in flags], reps=20000, seed=3)
    assert abs(exact[0] - 100 * boot[0]) <= 1.0 and abs(exact[1] - 100 * boot[1]) <= 1.0
    assert exact[0] < 100 * sum(flags) / len(flags) < exact[1]


def test_share_interval_edges():
    assert stats.share_interval([]) is None
    assert stats.share_interval([True] * 7) == (100.0, 100.0)
    assert stats.share_interval([False] * 7) == (0.0, 0.0)


def test_paired_difference_needs_same_agents():
    d = stats.paired_difference([0, 1, 0, 1], [1, 1, 1, 1])
    assert d["diff"] == 0.5 and d["lower"] <= 0.5 <= d["upper"]
    try:
        stats.paired_difference([0], [1, 1])
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


# ---------- segments ----------

def test_segment_rows_keep_legacy_keys_and_flag_small_groups(people, run):
    final = run[1]["rounds"][-1]
    table = segments.segment_table(people, final)
    for dim in ("Area", "Spending quintile", "Gender", "Age", "Internet", "HIECS region", "Household size"):
        assert dim in table
    for dim, rows in table.items():
        assert sum(r["n"] for r in rows) <= len(people)
        for r in rows:
            assert {"segment", "n", "interested_pct", "avg_intent"} <= set(r)
            assert r["ci"][0] <= r["interested_pct"] <= r["ci"][1] + 0.5
            assert r["supported"] == (r["n"] >= segments.MIN_N and dim != "Governorate")
            if r["n"] < segments.MIN_N:
                assert any("too few" in w for w in r["warnings"])
    gov = table.get("Governorate", [])
    assert gov and all(segments.GOV_WARNING in r["warnings"] for r in gov)  # national run: precision warning
    # the stated share in a segment is recomputed from the same reactions
    urban = [p["id"] for p in people if p["urban"]]
    row = next(r for r in table["Area"] if r["segment"] == "Urban")
    assert row["interested_pct"] == round(100 * sum(final[i]["intent"] >= 4 for i in urban) / len(urban))


def test_largest_gaps_only_compare_supported_segments(people, run):
    table = segments.segment_table(people, run[1]["rounds"][-1])
    gaps = segments.largest_gaps(table)
    assert all(g["dimension"] != "Governorate" for g in gaps)
    assert [g["gap_pts"] for g in gaps] == sorted((g["gap_pts"] for g in gaps), reverse=True)
    for g in gaps:
        assert g["intervals_overlap"] == (g["high_ci"][0] <= g["low_ci"][1])


# ---------- pricing ----------

def test_logistic_fit_recovers_a_known_curve():
    a, b = 3.0, -0.4
    pts = [(x, 1 / (1 + math.exp(-(a + b * x)))) for x in range(0, 21)]
    fa, fb = pricing.logistic_fit(pts)
    assert abs(fa - a) < 0.05 and abs(fb - b) < 0.01
    assert pricing.logistic_fit([(x, 0.4) for x in range(10)]) is None  # flat curve: no fit


def test_price_response_is_consistent(people, run):
    brief, v = run
    final = v["rounds"][-1]
    pr = pricing.price_response(people, final, brief)
    acc = [r["accept_pct"] for r in pr["curve"]]
    assert acc == sorted(acc, reverse=True)  # acceptance never rises with price
    for r in pr["curve"]:
        assert r["lower"] <= r["accept_pct"] + 0.5 and r["accept_pct"] <= r["upper"] + 0.5
    q = pr["wtp"]["quantiles"]
    assert q[10] <= q[25] <= q[50] <= q[75] <= q[90]
    assert pr["wtp"]["calibration_status"] == "uncalibrated" and pr["status"] == "simulated"
    assert sum(h["n"] for h in pr["wtp"]["histogram"]) == len(people)
    if pr["elasticity_at_price"] is not None:
        assert pr["elasticity_at_price"] <= 0
    lo, hi = pr["revenue_proxy_max_price_ci"]
    assert lo <= hi
    assert pricing.price_response(people, final, brief) == pr  # seeded: same input, same output


def test_price_sweep_same_population_and_falls_with_price(people):
    brief = make_brief()
    sw = asyncio.run(pricing.price_sweep(people[:60], brief, [5, 10, 20], rounds=1))
    vals = [p["stated_intent_pct"] for p in sw["points"]]
    assert vals[0] >= vals[1] >= vals[2]
    again = asyncio.run(pricing.price_sweep(people[:60], brief, [5, 10, 20], rounds=1))
    assert again == sw


# ---------- themes ----------

def test_themes_cover_every_agent_once_and_are_reproducible(people, run):
    final = run[1]["rounds"][-1]
    for group in ("objections", "motivations"):
        th = clustering.themes(people, final, group)
        assert sum(t["n"] for t in th["themes"]) == th["n"]
        assert abs(sum(t["pct"] for t in th["themes"]) - 100) < 1 or not th["themes"]
        assert clustering.themes(people, final, group) == th
        for t in th["themes"]:
            assert t["ci"][0] <= t["pct"] <= t["ci"][1] + 0.5
            assert t["quote"] is None or final[t["quote_agent"]]["reason"] == t["quote"]


def test_themes_separate_distinct_texts():
    people = [{"id": f"a{i}", "urban": i % 2 == 0, "quintile": 1 + i % 5, "gender": "female", "age": 30,
               "internet": True, "stratum": "x", "gov_name": "G", "hh_size": 3, "children": 1, "food_insecure": False, "news": "tv"}
              for i in range(40)]
    a = ["السعر غالي جدا علينا الشهر ده", "غالي قوي السعر ومش هقدر", "السعر عالي ومش في الميزانية"]
    b = ["مش بستخدم الانترنت خالص", "معنديش انترنت في البيت", "الانترنت مش متاح عندي"]
    final = {}
    for i, p in enumerate(people):
        price = i < 20
        final[p["id"]] = {"intent": 1, "objection": "price_too_high" if price else "no_internet",
                          "reason": (a if price else b)[i % 3]}
    th = clustering.themes(people, final, "objections")
    assert th["k"] == 2
    assert sorted(t["key_share_pct"] for t in th["themes"]) == [100, 100]


# ---------- sensitivity ----------

def test_sensitivity_moves_in_the_expected_direction(people):
    brief = make_brief()
    s = sensitivity(people, brief, conversion_rate=0.3)
    rows = {r["parameter"]: r for r in s["rows"]}
    assert set(rows) == set(PARAMETERS)
    assert rows["pain_price"]["metric_high"] <= rows["pain_price"]["metric_low"]  # more price pain, fewer buyers
    assert rows["fit_base"]["metric_high"] >= rows["fit_base"]["metric_low"]
    assert s["rows"][0]["swing_pts"] == max(r["swing_pts"] for r in s["rows"])
    assert all(r["status"] == "assumption" for r in s["rows"])
    assert s["conversion"]["low_rate"] < 0.3 < s["conversion"]["high_rate"]


def test_sensitivity_base_is_the_first_reaction(people, run):
    brief, v = run
    s = sensitivity(people, brief, seed=brief["seed"])
    first = v["rounds"][0]
    assert s["base"] == round(100 * sum(first[p["id"]]["intent"] >= 4 for p in people) / len(people), 1)


# ---------- summary and AnalysisResult rows ----------

def test_brand_preference_needs_a_reference(people, run):
    brief, v = run
    bp = brand_preference(people, v["rounds"][-1])
    assert bp["status"] == "derived" and bp["ci"][0] <= bp["prefer_pct"] <= bp["ci"][1]
    no_ref = {k: dict(r, scores={**r["scores"], "brand_pref": None}) for k, r in v["rounds"][-1].items()}
    assert brand_preference(people, no_ref)["status"] == "missing"


def test_summary_is_deterministic_and_backward_compatible(people, run):
    brief, v = run
    sm = summarize(people, v, brief)
    assert summarize(people, v, brief) == sm
    for k in ("n", "measures", "interested_ci", "first", "final", "avg_intent", "median_wtp", "segments", "price_curve",
              "objections", "transitions", "switched", "quotes", "herding", "social"):
        assert k in sm
    assert all({"price", "accept_pct"} <= set(r) for r in sm["price_curve"])
    for k in ("pricing", "segment_gaps", "brand_preference", "themes", "sensitivity"):
        assert k in sm
    lite = summarize(people, v, brief, deep=False)
    assert "themes" not in lite and lite["measures"] == sm["measures"]


def test_analysis_results_validate_against_the_shared_schema(people, run):
    brief, v = run
    sm = summarize(people, v, brief)
    sm["stability"] = {"runs": 3, "values": [10, 12, 11], "mean": 11, "sd": 0.8, "min": 10, "max": 12}
    rows = analysis_results("run1", "S0", sm)
    parsed = [S.AnalysisResult.model_validate(r) for r in rows]
    assert len({r.id for r in parsed}) == len(parsed)
    names = {r.metric_name for r in parsed}
    assert {"interest_pct", "stated_intent_pct", "modelled_conversion_pct", "actual_purchases", "median_wtp_egp"} <= names
    actual = next(r for r in parsed if r.metric_name == "actual_purchases")
    assert actual.metric_value is None and actual.status == "missing"
    conv = next(r for r in parsed if r.metric_name == "modelled_conversion_pct")
    assert conv.status == "assumption"
    head = next(r for r in parsed if r.metric_name == "stated_intent_pct" and r.segment_key == "all")
    assert head.metric_value == sm["measures"]["stated_intent_pct"]["value"] and head.uncertainty is not None
    assert any(r.segment_key.startswith("Area=") for r in parsed)


def test_comparison_rows_validate(people):
    from services.analytics.results import comparison_results
    from services.simulation.scenarios.engine import build_briefs, run_scenarios
    from services.simulation.tests.test_scenarios import BASE, CTX
    briefs = build_briefs(BASE, [{"name": "Base"}, {"name": "Cheaper", "offer": {"price": 8}, "types": ["price_change"]}], CTX)
    res = asyncio.run(run_scenarios(people[:50], briefs, rounds=1, repeats=2))
    rows = [S.AnalysisResult.model_validate(r) for r in comparison_results("r1", res["comparison"], 50)]
    assert {r.metric_name for r in rows} == {"scenario_rank", "stated_intent_diff_vs_baseline_pts"}
    diff = next(r for r in rows if r.metric_name == "stated_intent_diff_vs_baseline_pts")
    assert diff.uncertainty.lower <= diff.metric_value <= diff.uncertainty.upper


def test_every_points_difference_in_a_recommendation_is_stored_as_data():
    """A sentence may only state a number the run also stores, or the Trust Agent cannot trace it."""
    from services.analytics.analysis import recommend
    briefs = [dict(make_brief(price=10), scenario_name="A"), dict(make_brief(price=5), scenario_name="B"),
              dict(make_brief(price=8), scenario_name="C")]
    sums = [{"measures": {"stated_intent_pct": {"value": v}}, "interested_ci": [0, 1], "segments": {"Internet": []}, "n": 30}
            for v in (13, 37, 9)]
    for sm in sums:
        sm["objections"] = []
    recs = recommend(sums, briefs)
    assert "vs_baseline" not in sums[0]
    for sm, sign in zip(sums[1:], ("+24", "-4")):
        assert sm["vs_baseline"]["stated_intent_diff_pct"] == int(sign)
        assert sm["vs_baseline"]["status"] == "derived" and sm["vs_baseline"]["baseline"] == "A"
        assert any(f"{sign} points stated intent" in r for r in recs)
