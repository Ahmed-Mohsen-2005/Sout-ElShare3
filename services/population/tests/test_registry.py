"""Tests for the data registry (task M2-01, blueprint 11.2)."""
import pytest

from services.population import registry


def test_every_source_declares_the_blueprint_fields():
    for s in registry.sources():
        for f in registry.REQUIRED_FIELDS:
            assert f in s, f"{s.get('id')} is missing {f}"
        assert s["limitations"], f"{s['id']} must state its limitations"


def test_registry_rejects_a_source_missing_a_required_field(tmp_path):
    bad = tmp_path / "registry.yaml"
    bad.write_text(
        "registry_version: 1\nupdated: '2026-12-10'\nsources:\n"
        "  - id: x\n    name: x\n    publisher: x\n",
        encoding="utf-8")
    registry.load.cache_clear()
    with pytest.raises(registry.RegistryError, match="missing required fields"):
        registry.load(str(bad))
    registry.load.cache_clear()


def test_restricted_microdata_is_never_declared_inside_data_processed():
    for s in registry.sources():
        if s.get("access_level") == "restricted":
            assert not str(s.get("file", "")).startswith("data/processed")


def test_unapproved_sources_cannot_be_used_in_a_run():
    pendings = registry.pending()
    assert pendings, "the microdata sources we have applied for belong in the registry"
    with pytest.raises(registry.RegistryError, match="may not be used"):
        registry.assert_source_registered(pendings[0]["id"])
    registry.assert_source_registered("hiecs_2021_22_published")


def test_unknown_source_is_refused():
    with pytest.raises(registry.RegistryError, match="not in the data registry"):
        registry.assert_source_registered("made_up_source")


def test_benchmark_source_is_never_used_for_persona_construction():
    """The hold-out split only means something if the two uses never touch the same source (M2-09)."""
    for s in registry.sources():
        used = set(s.get("used_for", []))
        assert not ({"benchmark_holdout"} & used and {"persona_construction"} & used), \
            f"{s['id']} is used for both construction and benchmarking"


def test_coverage_payload_has_what_the_trust_center_renders():
    cov = registry.coverage()
    assert cov["counts"]["total"] == len(registry.sources())
    row = cov["sources"][0]
    for key in ("name", "publisher", "wave", "licence", "limitations", "approval_status", "checksum"):
        assert key in row
    assert cov["microdata_available"] is False, "no microdata is licensed yet; do not claim otherwise"


def test_sources_used_builds_a_per_run_table():
    rows = registry.sources_used(["hiecs_2021_22_published", "cpi_capmas", "hiecs_2021_22_published"])
    assert [r["id"] for r in rows] == ["hiecs_2021_22_published", "cpi_capmas"]
    assert all(r["limitations"] for r in rows)


def test_checksum_verification_runs_over_the_files_in_the_repo():
    rows = {r["id"]: r for r in registry.verify_checksums()}
    assert rows["hiecs_2021_22_published"]["actual"], "published aggregates are in the repo and hashable"
    assert rows["hiecs_2021_22_microdata"]["status"] == "missing_file", "microdata must not be committed"
    assert not any(r["status"] == "mismatch" for r in rows.values())
