"""Tests for the ingestion pipeline (task M2-03, blueprint 11.1).

No restricted microdata exists in the repo, so these tests run the real pipeline over a small
synthetic file with the same shape as the licensed export. The point of the tests is the
pipeline's contract: it refuses unapproved sources, records missingness and weights, drops
source identifiers, computes derived variables, checks published tables, and is reproducible.
"""
import csv
import json

import pytest

from services.population import registry
from services.population.ingestion import pipeline
from services.population.ingestion.spec import SPECS


@pytest.fixture
def approved(monkeypatch):
    """Pretend the ERF licence has been granted, so the pipeline will read the fixture."""
    real = registry.by_id

    def patched(source_id):
        entry = dict(real(source_id))
        entry["approval_status"] = "approved"
        return entry

    monkeypatch.setattr(registry, "by_id", patched)
    monkeypatch.setattr(pipeline.registry, "by_id", patched)
    return patched


def _fixture_csv(path, rows):
    cols = ["hhid", "hhweight", "governorate", "urban", "hh_size", "total_exp_month",
            "food_exp_month", "head_age", "head_female", "head_education", "head_employment"]
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    return path


def _household(i, size=4, exp=6517.0, food_share=0.393, weight=1.0, **kw):
    row = {"hhid": f"SRC-{i}", "hhweight": weight, "governorate": "cairo", "urban": 1,
           "hh_size": size, "total_exp_month": exp, "food_exp_month": round(exp * food_share, 2),
           "head_age": 40, "head_female": 0, "head_education": "secondary", "head_employment": "employed"}
    row.update(kw)
    return row


@pytest.fixture
def small_file(tmp_path):
    # mean size 4.02, mean expenditure 6517, food share 0.393: on the published HIECS targets
    rows = [_household(i, size=4, exp=6000.0) for i in range(49)]
    rows.append(_household(99, size=5, exp=31833.0))   # keeps the weighted mean on target
    return _fixture_csv(tmp_path / "hiecs_fixture.csv", rows)


def test_pipeline_refuses_a_source_whose_licence_is_not_recorded(small_file, tmp_path):
    with pytest.raises(pipeline.IngestionError, match="approval_status"):
        pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path, write=False)


def test_pipeline_runs_the_eleven_stages(approved, small_file, tmp_path):
    r = pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path)
    assert set(r["stages"]) == {"schema", "missingness", "weights", "clean", "derive", "published_checks"}
    assert r["n"] == 50
    assert r["stages"]["weights"]["sum"] == 50.0
    assert r["stages"]["weights"]["effective_n"] == 50.0, "equal weights means no design-effect loss"
    assert [d["name"] for d in r["stages"]["derive"]["variables"]] == ["pc_exp_month", "food_share", "stratum"]
    assert all(d["formula"] for d in r["stages"]["derive"]["variables"]), "every derived variable states its formula"


def test_published_checks_compare_with_the_published_tables(approved, small_file, tmp_path):
    r = pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path)
    checks = {c["name"]: c for c in r["stages"]["published_checks"]["checks"]}
    assert checks["mean_hh_size"]["published"] == 4.02
    assert checks["food_share_national"]["status"] == "pass"
    assert all(c["published_source"] for c in checks.values())
    assert r["ok"] is True


def test_a_sample_off_the_published_tables_fails_the_check(approved, tmp_path):
    f = _fixture_csv(tmp_path / "off.csv", [_household(i, size=9, exp=60000.0) for i in range(20)])
    r = pipeline.ingest("hiecs_2021_22", f, out_dir=tmp_path, write=False)
    assert r["ok"] is False
    assert any(c["status"] == "fail" for c in r["stages"]["published_checks"]["checks"])


def test_rerunning_reproduces_the_same_checksum(approved, small_file, tmp_path):
    a = pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path / "a")
    b = pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path / "b")
    assert a["checksum"] == b["checksum"], "the processed dataset must be byte-reproducible"
    assert (tmp_path / "a" / "hiecs_2021_22.v1.json").read_bytes() == (tmp_path / "b" / "hiecs_2021_22.v1.json").read_bytes()
    manifest = json.loads((tmp_path / "a" / "hiecs_2021_22.v1.manifest.json").read_text(encoding="utf-8"))
    assert manifest["checksum"] == a["checksum"] and manifest["source_sha256"]
    assert "ingested_at" in manifest and "ingested_at" not in (tmp_path / "a" / "hiecs_2021_22.v1.json").read_text(encoding="utf-8")


def test_source_identifiers_never_reach_the_processed_file(approved, small_file, tmp_path):
    pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path)
    text = (tmp_path / "hiecs_2021_22.v1.json").read_text(encoding="utf-8")
    assert "SRC-" not in text and "hhid" not in text, "blueprint 11.3: no source identifiers"
    data = json.loads(text)
    assert all(r["_id"].startswith("HI-") for r in data["rows"])


def test_missingness_and_out_of_range_values_are_recorded_not_hidden(approved, tmp_path):
    rows = [_household(i) for i in range(10)]
    rows[0]["head_age"] = 999          # a survey missing code
    rows[1]["head_age"] = 4            # below the declared minimum
    rows[2]["head_education"] = ""     # blank
    f = _fixture_csv(tmp_path / "gaps.csv", rows)
    r = pipeline.ingest("hiecs_2021_22", f, out_dir=tmp_path, write=False)
    assert r["stages"]["missingness"]["by_column"]["head_age"] == 0.2
    assert r["stages"]["missingness"]["by_column"]["head_education"] == 0.1
    assert any("below minimum" in v["reason"] for v in r["stages"]["schema"]["examples"])


def test_rows_without_a_weight_are_dropped_and_counted(approved, tmp_path):
    rows = [_household(i) for i in range(10)]
    rows[0]["hhweight"] = ""
    f = _fixture_csv(tmp_path / "noweight.csv", rows)
    r = pipeline.ingest("hiecs_2021_22", f, out_dir=tmp_path, write=False)
    assert r["stages"]["clean"]["dropped_no_weight"] == 1 and r["n"] == 9


def test_unequal_weights_change_the_design_effect(approved, tmp_path):
    rows = [_household(i, weight=1.0 if i % 2 else 5.0) for i in range(20)]
    f = _fixture_csv(tmp_path / "w.csv", rows)
    r = pipeline.ingest("hiecs_2021_22", f, out_dir=tmp_path, write=False)
    assert r["stages"]["weights"]["design_effect_kish"] > 1.3
    assert r["stages"]["weights"]["effective_n"] < 20


def test_missing_columns_are_refused(approved, tmp_path):
    p = tmp_path / "short.csv"
    p.write_text("hhid,hhweight\n1,1\n", encoding="utf-8")
    with pytest.raises(pipeline.IngestionError, match="missing required columns"):
        pipeline.ingest("hiecs_2021_22", p, out_dir=tmp_path, write=False)


def test_status_reports_pending_microdata_honestly():
    rows = {s["dataset"]: s for s in pipeline.status()}
    assert set(rows) == set(SPECS)
    for s in rows.values():
        assert s["ingested"] is False and s["blocked_reason"], "we must not imply microdata we do not have"


def test_population_engine_gets_none_until_microdata_is_ingested():
    assert pipeline.load_processed("hiecs_2021_22") is None


def test_processed_dataset_can_be_loaded_back(approved, small_file, tmp_path):
    r = pipeline.ingest("hiecs_2021_22", small_file, out_dir=tmp_path)
    data = pipeline.load_processed("hiecs_2021_22", directory=tmp_path)
    assert data["n"] == 50 and data["_checksum"] == r["checksum"]
    assert data["weight_variable"] == "hhweight"
    assert abs(sum(row["_weight"] for row in data["rows"]) - 50) < 1e-6
