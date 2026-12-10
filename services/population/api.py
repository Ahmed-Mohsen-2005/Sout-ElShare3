"""Population endpoints (tasks M2-01, M2-05, M2-08; blueprint 15.1).

Mounted by the API service under /api/v1/population. Kept in services/population/ so the data
and population work stays in one folder; services/api/ only includes the router.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.population import audiences, cpi, registry, sampling
from services.population.ingestion import pipeline
from services.population.sampling import AudienceDefinition

router = APIRouter(prefix="/api/v1/population", tags=["population"])

# Paths here never collide with the versioned contract M1 owns in services/api/app/api/v1/.
# GET /population/coverage and POST /population/preview are M1's; the richer registry and audience
# endpoints below sit beside them under their own names rather than shadowing them.

MAX_PREVIEW_N = 1000


class AudienceBody(BaseModel):
    """An audience definition. Unknown keys are reported back as unsupported, not ignored."""
    name: str = ""
    governorate: str = "egypt"
    area: str = "mix"
    age_bands: List[str] = []
    education: List[str] = []
    employment: List[str] = []
    income_quintiles: List[int] = []
    asset_proxy: List[str] = []
    hh_size_min: int = Field(1, ge=1, le=30)
    hh_size_max: int = Field(30, ge=1, le=30)
    has_children: Optional[bool] = None
    internet: Optional[bool] = None
    category: str = "food"

    def to_audience(self) -> AudienceDefinition:
        try:
            return AudienceDefinition.from_dict(self.model_dump())
        except ValueError as e:
            raise HTTPException(400, str(e))


class PreviewBody(BaseModel):
    audience: AudienceBody = AudienceBody()
    n: int = Field(200, ge=5, le=MAX_PREVIEW_N)
    seed: int = 7
    personas: int = Field(6, ge=0, le=25)


class CompareBody(BaseModel):
    a: AudienceBody
    b: AudienceBody
    n: int = Field(200, ge=5, le=MAX_PREVIEW_N)
    seed: int = 7


class SaveBody(BaseModel):
    name: str
    audience: AudienceBody
    notes: str = ""


@router.get("/registry")
def coverage():
    """Data registry and ingestion status: what the Trust Center and the Explorer show (M2-01)."""
    cov = registry.coverage()
    cov["microdata"] = pipeline.status()
    cov["sampling_method"], cov["sampling_method_meta"] = sampling.available_method()
    return cov


@router.get("/filters")
def filters():
    """Which audience filters the UI may offer, and which rest on modelled attributes (M2-05)."""
    return audiences.filter_options()


@router.post("/registry/check")
def coverage_check(body: AudienceBody):
    """How much of the population an audience is, and whether it can carry a claim (M2-05)."""
    return sampling.coverage(body.to_audience())


@router.post("/audience/preview")
def preview(body: PreviewBody):
    """Population Explorer payload for one audience (M2-08)."""
    try:
        return audiences.preview(body.audience.to_audience(), n=body.n, seed=body.seed,
                                 personas=body.personas)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/audience/compare")
def compare(body: CompareBody):
    """Two audience definitions side by side, same seed and method (M2-08)."""
    try:
        return audiences.compare(body.a.to_audience(), body.b.to_audience(), n=body.n, seed=body.seed)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/audiences")
def list_audiences():
    return audiences.saved()


@router.post("/audiences")
def save_audience(body: SaveBody):
    try:
        return audiences.save(body.name, body.audience.to_audience(), notes=body.notes)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/audiences/{audience_id}")
def get_audience(audience_id: int):
    row = audiences.get(audience_id)
    if not row:
        raise HTTPException(404, "No saved audience with that id")
    return row


@router.delete("/audiences/{audience_id}")
def delete_audience(audience_id: int):
    if not audiences.delete(audience_id):
        raise HTTPException(404, "No saved audience with that id")
    return {"deleted": audience_id}


@router.get("/cpi")
def cpi_index():
    """The price index behind every adjusted money figure (M2-14; blueprint 11.4)."""
    return {
        "groups": cpi.group_factors(),
        "monetary_fields": sorted(cpi.MONETARY_FIELDS),
        "caveat": cpi.CAVEAT,
    }
