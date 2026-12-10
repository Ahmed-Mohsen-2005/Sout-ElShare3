"""Population preview, saved audiences and comparison (task M2-08; blueprint 7.2, 8.5, 15.1)."""
import os

os.environ.setdefault("SES_DB", os.path.join(os.path.dirname(__file__), "..", "..", "..", "runs.sqlite"))

import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app
from services.population import audiences as au
from services.population.sampling import AudienceDefinition as A

c = TestClient(app)
NATIONAL = {"governorate": "egypt"}


@pytest.fixture(scope="module")
def pv():
    return au.preview(NATIONAL, n=150, seed=7)


def test_preview_reports_composition_counted_off_the_sample(pv):
    comp = pv["composition"]
    assert comp["n"] == 150 and comp["status"] == "derived"
    assert 3.0 < comp["mean_household_size"] < 5.0
    assert 0.0 < comp["urban_share"] < 1.0
    assert comp["governorates_covered"] > 5


def test_preview_shows_every_distribution_the_explorer_needs(pv):
    for name in ("Governorate", "Area", "Age band", "Gender", "Education", "Employment",
                 "Expenditure quintile", "Purchasing power", "Household size", "Children at home",
                 "Internet", "Food insecurity", "HIECS stratum"):
        rows = pv["distributions"][name]
        assert rows, f"{name} has no rows"
        assert abs(sum(r["share"] for r in rows) - 1.0) < 0.02
        for r in rows:
            assert {"label", "n", "weighted_n", "share", "weighted_share"} <= set(r)


def test_weighted_and_unweighted_counts_are_both_shown(pv):
    assert pv["counts"]["unweighted_n"] == 150
    assert pv["counts"]["weighted_n"] == 150.0
    assert pv["counts"]["weights_available"] is False, "we have no survey weights yet and must say so"


def test_every_preview_names_its_sources_and_their_vintage(pv):
    assert pv["sources"]
    for s in pv["sources"]:
        assert s["wave"] and s["publisher"] and s["limitations"]
    assert any("HIECS" in s["name"] for s in pv["sources"])


def test_preview_says_the_sample_is_simulated_and_which_method_drew_it(pv):
    assert "is a real person" in pv["labels"]["simulated"] and "simulated" in pv["labels"]["simulated"]
    assert pv["method"] == "calibrated_aggregate"
    assert "modelled, not observed" in pv["labels"]["method"]


def test_persona_preview_carries_provenance_badges(pv):
    assert len(pv["personas"]) == 6
    for p in pv["personas"]:
        assert p["label"] == "simulated persona, not a real person"
        assert p["facts"] and all(f["status"] and f["layer"] for f in p["facts"])
        assert p["tone"]["language"] == "egyptian_arabic"


def test_provenance_summary_separates_the_four_layers(pv):
    assert set(pv["provenance"]["layer_counts"]) >= {"observed", "derived", "modelled", "generated"}


def test_a_filtered_preview_carries_its_warnings():
    pv = au.preview({"governorate": "sohag", "education": ["tertiary"], "income_quintiles": [5]}, n=40)
    codes = {w["code"] for w in pv["warnings"]}
    assert "governorate_precision" in codes
    assert "modelled_education" in codes
    assert pv["coverage"]["population_share"] < 0.1


def test_comparing_two_audiences_isolates_the_definition_not_the_noise():
    cmp = au.compare(NATIONAL, {"governorate": "egypt", "area": "rural", "income_quintiles": [1, 2]},
                     n=100, seed=7)
    assert cmp["a"]["seed"] == cmp["b"]["seed"]
    diffs = {d["metric"]: d for d in cmp["composition_differences"]}
    assert diffs["urban_share"]["b"] == 0.0
    assert diffs["mean_pc_exp_2122"]["difference"] < 0, "the poorest two rural quintiles must spend less"
    assert "audience definition, not from sampling noise" in cmp["note"]
    assert cmp["distribution_differences"]["Expenditure quintile"]


def test_the_same_audience_and_seed_preview_identically():
    a = au.preview(NATIONAL, n=60, seed=3)
    b = au.preview(NATIONAL, n=60, seed=3)
    assert a["composition"] == b["composition"]
    assert [p["id"] for p in a["personas"]] == [p["id"] for p in b["personas"]]


# --------------------------------------------------------------------------- saved audiences
def test_an_audience_can_be_saved_listed_fetched_and_deleted():
    row = au.save("Delta mothers", A(governorate="dakahlia", area="rural", has_children=True),
                  notes="for the FMCG pilot")
    assert row["id"] and row["definition"]["governorate"] == "dakahlia"
    assert any(r["id"] == row["id"] for r in au.saved())
    assert au.get(row["id"])["notes"] == "for the FMCG pilot"
    assert au.delete(row["id"]) is True
    assert au.get(row["id"]) is None


def test_a_saved_audience_needs_a_name():
    with pytest.raises(ValueError, match="needs a name"):
        au.save("  ", A())


# --------------------------------------------------------------------------- endpoints
def test_coverage_endpoint_backs_the_trust_center_dataset_registry():
    j = c.get("/api/v1/population/registry").json()
    assert j["counts"]["total"] >= 8
    assert j["microdata_available"] is False
    assert j["sampling_method"] == "calibrated_aggregate"
    assert all(m["ingested"] is False for m in j["microdata"])


def test_filters_endpoint_marks_modelled_filters():
    j = c.get("/api/v1/population/filters").json()
    assert len(j["governorates"]) == 28
    assert all(e["source"] == "assumption" for e in j["education"])
    assert all(q["source"] == "derived" for q in j["income_quintiles"])


def test_preview_endpoint_backs_the_population_explorer():
    r = c.post("/api/v1/population/audience/preview", json={"audience": {"governorate": "giza"}, "n": 50})
    assert r.status_code == 200
    j = r.json()
    assert j["n"] == 50 and j["distributions"]["Area"]
    assert j["marginal_check"] and all("applies" in m for m in j["marginal_check"])


def test_compare_endpoint_returns_both_sides():
    r = c.post("/api/v1/population/audience/compare", json={
        "a": {"governorate": "cairo"}, "b": {"governorate": "sohag"}, "n": 40})
    assert r.status_code == 200
    j = r.json()
    assert j["a"]["audience"]["governorate"] == "cairo"
    assert j["b"]["audience"]["governorate"] == "sohag"
    assert j["composition_differences"]


def test_bad_audiences_are_rejected_with_a_reason():
    r = c.post("/api/v1/population/audience/preview", json={"audience": {"governorate": "atlantis"}, "n": 20})
    assert r.status_code == 400 and "governorate" in r.text
    r = c.post("/api/v1/population/audience/preview", json={"audience": {"education": ["phd"]}, "n": 20})
    assert r.status_code == 400
    assert c.post("/api/v1/population/audience/preview", json={"audience": {}, "n": 100000}).status_code == 422


def test_saved_audience_endpoints_round_trip():
    r = c.post("/api/v1/population/audiences",
               json={"name": "Cairo young professionals",
                     "audience": {"governorate": "cairo", "age_bands": ["20-29"], "employment": ["employed"]}})
    assert r.status_code == 200
    aid = r.json()["id"]
    assert c.get(f"/api/v1/population/audiences/{aid}").json()["name"] == "Cairo young professionals"
    assert any(x["id"] == aid for x in c.get("/api/v1/population/audiences").json())
    assert c.delete(f"/api/v1/population/audiences/{aid}").status_code == 200
    assert c.get(f"/api/v1/population/audiences/{aid}").status_code == 404
