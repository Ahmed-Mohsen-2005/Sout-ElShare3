"""Population coverage and preview (blueprint 7.2, 8.5, 15.1)."""
import json
from collections import Counter

from fastapi import APIRouter, HTTPException

from services.api.app import schemas as S
from services.api.app.db import dataset_version
from services.api.app.db.legacy import PROCESSED, persona_from_legacy
from services.population.data_sources import CATS
from services.population.personas import build_population, population_check

from .deps import MAX_N, SUPPORTED_FILTERS, check_filters, demo_caps

router = APIRouter(tags=["population"])

USED_FOR = {
    "governorates.json": ("governorate population weights, urban share, HIECS region", "published"),
    "hiecs.json": ("household spending by region, household size, food share", "published"),
    "cpi.json": ("price inflators from 2021/22 to today", "published"),
    "arab_barometer.json": ("food insecurity, internet use, news source, women's work", "published"),
    "categories.json": ("share of household budget per product category", None),  # mix of published and assumptions
}


def coverage() -> S.DataCoverage:
    out = []
    for p in sorted(PROCESSED.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        src = d.get("_source") or {}
        used, status = USED_FOR.get(p.name, ("engine input", None))
        name = src.get("name") or d.get("_note") or p.name
        out.append(S.DataSource(file=f"data/processed/{p.name}", name=name, url=src.get("url"), used_for=used, status=status))
    return S.DataCoverage(dataset_version=dataset_version(), datasets=out, supported_filters=SUPPORTED_FILTERS,
                          note="Published aggregates only. The full registry (licence, checksum, weights, approval "
                               "status) is task M2-01; per-run sources are listed on each run's data provenance.")


@router.get("/population/coverage", response_model=S.DataCoverage)
def get_coverage():
    return coverage()


AGE_BANDS = [(0, 29, "20-29"), (30, 44, "30-44"), (45, 59, "45-59"), (60, 200, "60+")]


@router.post("/population/preview", response_model=S.PopulationPreview)
def preview(body: S.PopulationPreviewRequest):
    """Build the sample an audience would get, without running a simulation."""
    warnings = check_filters(body.filters)
    if body.sample_size > MAX_N:
        raise HTTPException(422, f"Sample size above {MAX_N}; raise SES_MAX_AGENTS to allow it")
    demo_caps(n=body.sample_size)
    if body.category not in CATS:
        raise HTTPException(422, f"Unknown category '{body.category}'")
    people = build_population(n=body.sample_size, governorate=body.filters.governorate, area=body.filters.area,
                              category=body.category, seed=body.seed)
    band = lambda a: next(lbl for lo, hi, lbl in AGE_BANDS if lo <= a <= hi)
    dims = {"area": lambda p: "urban" if p["urban"] else "rural", "gender": lambda p: p["gender"],
            "age": lambda p: band(p["age"]), "spending_quintile": lambda p: f"Q{p['quintile']}",
            "governorate": lambda p: p["gov"], "internet": lambda p: "uses internet" if p["internet"] else "offline"}
    composition = {k: dict(sorted(Counter(f(p) for p in people).items())) for k, f in dims.items()}
    tries = 25 if body.sample_size <= 300 else 3
    return S.PopulationPreview(
        n=len(people), composition=composition, population_check=population_check(people),
        personas=[persona_from_legacy(p) for p in people[:10]], warnings=warnings,
        weighting_method=f"aggregate calibrated selection: best of {tries} candidate samples against published targets")
