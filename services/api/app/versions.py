"""Real code and model versions of a run (issue #78, audit F05; blueprint 14.2, principle 5).

One builder for queue time and import time, so a stored run says which behaviour model, social model, scenario
engine, analysis code, confidence rubric and prompts actually produced it, and replay can detect real drift.
Values come from the constants the engines define (read-only imports) or from what the engine reports in its
result; nothing is hard-coded here except the documented fallbacks.
"""
import hashlib
import logging
from functools import lru_cache
from pathlib import Path
from typing import Optional

from services.api.app import schemas as S

log = logging.getLogger("ses")
ANALYTICS = Path(__file__).resolve().parents[2] / "analytics"
COLUMN_CHARS = {"behavioral_model": 80, "social_model": 80, "scenario": 40, "analysis_code": 80,
                "confidence_rubric": 40, "prompt_template": 200}  # v_* column lengths (db/models.py)


def _fit(field: str, value: Optional[str]) -> Optional[str]:
    n = COLUMN_CHARS.get(field)
    if value is None or n is None or len(value) <= n:
        return value
    log.warning("run version truncated", extra={"fields": {"field": field, "chars": len(value), "limit": n}})
    return value[:n - 3] + "..."


@lru_cache(maxsize=4)
def _analytics_hash(folder: str) -> str:
    """Checksum of the analysis code (services/analytics/*.py, tests excluded), same method as dataset_version."""
    h = hashlib.sha256()
    for p in sorted(Path(folder).glob("*.py")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return f"analytics@{h.hexdigest()[:12]}"


def analysis_version(folder: Path = ANALYTICS) -> str:
    import services.analytics as analytics
    return getattr(analytics, "ANALYSIS_VERSION", None) or _analytics_hash(str(folder))


def rubric_version() -> str:
    import services.trust as trust
    if getattr(trust, "RUBRIC_VERSION", None):  # package-level export (#89)
        return trust.RUBRIC_VERSION
    from services.trust.confidence import RUBRIC_VERSION
    return RUBRIC_VERSION


def persona_schema_version() -> str:
    import services.trust as trust
    if callable(getattr(trust, "versions", None)):  # #89
        try:
            return str(trust.versions()["persona_schema"])
        except Exception:  # fall through to the population constant
            pass
    from services.population import personas
    return str(getattr(personas, "PERSONA_SCHEMA_VERSION", "2"))


def consumer_prompt_version(creative: bool = False) -> str:
    """The consumer-agent prompt as the provider records it (system + template + output schema), plus the creative
    observation prompt when a creative was assessed by the LLM."""
    from services.llm.registry import template_version
    from services.simulation.consumers import explain
    v = template_version(explain.PROMPT_ID, explain.SYSTEM, explain.TEMPLATE, explain.ExplanationBatch)
    if creative:
        from services.simulation.creative import assess
        v += ";" + template_version("creative_observations", assess.SYSTEM, assess.TEMPLATE, assess.CreativeObservations)
    return v


def run_versions(engine: str, seed: int, repeats: int, result_versions: Optional[dict] = None,
                 model: Optional[str] = None, sampling_meta: Optional[dict] = None,
                 creative: bool = False) -> S.RunVersions:
    """`result_versions` is the engine result's top-level `engine_versions` (what the engine actually used);
    never the result's legacy `versions` block. `sampling_meta` is `result["sampling"]["sampling_meta"]`."""
    from services.api.app.db.legacy import dataset_version
    from services.api.app.main import APP_VERSION
    from services.simulation.behavior.model import MODEL_VERSION
    from services.simulation.scenarios.engine import ENGINE_VERSION
    from services.simulation.social.dynamics import SOCIAL_MODEL_VERSION
    rv = result_versions or {}
    llm = engine == "llm"
    if llm:
        from services.llm import get_provider, model_for
        provider = getattr(get_provider(), "name", None) or "anthropic"
    return S.RunVersions(
        app=APP_VERSION, dataset=dataset_version(),
        sampling_method=(sampling_meta or {}).get("method") or "aggregate-calibrated-selection",
        persona_schema=persona_schema_version(),
        behavioral_model=_fit("behavioral_model", rv.get("behavioral_model") or MODEL_VERSION),  # both engines
        social_model=_fit("social_model", rv.get("social_model") or SOCIAL_MODEL_VERSION),
        scenario=_fit("scenario", rv.get("scenario_engine") or ENGINE_VERSION),
        analysis_code=_fit("analysis_code", analysis_version()),
        confidence_rubric=_fit("confidence_rubric", rubric_version()),
        llm_provider=provider if llm else None,
        llm_model=(model or model_for("consumer")) if llm else None,
        prompt_template=_fit("prompt_template", consumer_prompt_version(creative)) if llm else None,
        seed=seed, repeats=max(1, repeats or 1))
