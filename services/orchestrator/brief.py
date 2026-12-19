"""Brief Agent v2 (task M1-08, blueprint 7.1, 9.1): free text in Egyptian Arabic, English or Franco-Arabic ->
a structured, editable StudyBrief, with missing information and contradictions listed.

The LLM (role "brief", via services.llm) extracts what the text says and must leave out what it does not say.
Deterministic checks then add the critical gaps and contradictions that block approval, so the gate never
depends on the model noticing them. Without credentials, a rules extractor fills what it can.
"""
import re
from typing import Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

from services.api.app import schemas as S
from services.llm import get_provider, track
from services.orchestrator.offer_text import extract as extract_offers
from services.population.data_sources import CATS, GOVS, NATIONAL

ARABIC = re.compile(r"[؀-ۿ]")
FRANCO = re.compile(r"\b[a-z]*[2375][a-z]+\b|\b[a-z]+[2375][a-z]*\b", re.I)  # e.g. "3ayez", "7aga", "ta2reban"

SYSTEM = (
    "You extract a market-research brief for a simulated Egyptian consumer panel. The text may be Egyptian Arabic, "
    "English or Franco-Arabic (Arabic written with Latin letters and digits). Extract only what the text states. "
    "Never invent a price, audience, place, competitor or metric: leave the field empty and name the gap in "
    "missing_information instead. List any statements that contradict each other in contradictions. "
    "Write extracted values in the language of the brief; write missing_information and contradictions in English."
)
TEMPLATE = "Brief:\n"


class Extracted(BaseModel):
    """What the LLM returns; turned into a StudyBrief after deterministic checks."""
    study_name: str = Field(description="Short name for the study")
    business_problem: str = Field(description="The business problem in one or two sentences")
    product_service: str = Field(description="Product or service being tested; empty if not stated")
    category: Literal[tuple(CATS)] = Field(description="Household budget category the purchase comes from")
    current_proposition: Optional[str] = None
    target_market: Optional[str] = None
    target_audience: Optional[str] = Field(None, description="Who the offer is for, as stated")
    geographic_scope: Literal[tuple([NATIONAL] + list(GOVS))] = Field(description="Governorate key; 'egypt' if national or not stated")
    primary_decision: str = Field(description="The decision the business must make, e.g. which price; empty if not stated")
    alternatives: list[str] = Field(description="Options to compare (prices, messages, variants) as stated")
    competitors: list[str] = Field(description="Named competitors or current alternatives")
    price_min: Optional[float] = Field(None, description="Lowest price mentioned, EGP")
    price_max: Optional[float] = Field(None, description="Highest price mentioned, EGP")
    price_unit: Literal["per_purchase", "per_month", "one_time"] = "per_purchase"
    success_metric: Optional[str] = None
    constraints: list[str] = []
    evidence_required: Optional[str] = None
    risk_level: Literal["low", "medium", "high"] = Field("medium", description="high for health, finance or children")
    missing_information: list[str] = Field(description="Critical facts the brief does not state")
    contradictions: list[str] = Field(description="Statements in the brief that contradict each other")


def detect_language(text: str) -> str:
    has_ar = bool(ARABIC.search(text))
    latin = re.sub(r"[؀-ۿ]", " ", text)
    has_franco = bool(FRANCO.search(latin))
    has_en = bool(re.search(r"[A-Za-z]{3,}", latin))
    if has_ar and (has_en or has_franco):
        return "mixed"
    if has_ar:
        return "ar"
    return "franco" if has_franco else "en"


def check(brief: S.StudyBrief) -> tuple[list[str], list[str]]:
    """Critical gaps and contradictions found by rules. These block approval (POST /studies/{id}/approve)."""
    missing, contradictions = [], []
    if not brief.product_service.strip():
        missing.append("product or service to test")
    if not brief.primary_decision.strip():
        missing.append("the business decision to make (e.g. which price or message)")
    if not brief.alternatives and (brief.price_range is None or brief.price_range.min is None):
        missing.append("at least one price or alternative to test")
    if brief.category not in CATS:
        contradictions.append(f"category '{brief.category}' is not a known budget category")
    if brief.geographic_scope != NATIONAL and brief.geographic_scope not in GOVS:
        contradictions.append(f"geographic scope '{brief.geographic_scope}' is not an Egyptian governorate key")
    pr = brief.price_range
    if pr and pr.min is not None and pr.max is not None and pr.min > pr.max:
        contradictions.append(f"price range minimum {pr.min:g} is above the maximum {pr.max:g}")
    return missing, contradictions


def _merge(own: list[str], found: list[str]) -> list[str]:
    seen = {x.lower() for x in own}
    return own + [x for x in found if x.lower() not in seen]


def _finish(data: dict, parsed_by: str) -> S.StudyBrief:
    brief = S.StudyBrief(**data, parsed_by=parsed_by)
    missing, contradictions = check(brief)
    return brief.model_copy(update={"missing_information": _merge(missing, brief.missing_information),
                                    "contradictions": _merge(contradictions, brief.contradictions)})


def _price_range(lo, hi, unit):
    if lo is None and hi is None:
        return None
    lo, hi = (lo, hi) if hi is not None else (lo, lo)
    return S.PriceRange(min=lo, max=hi, unit=unit)


def rules_extract(text: str) -> S.StudyBrief:
    """No-LLM fallback: the legacy regex parser for place, category and unit; offer_text for the product name and the
    offers in the order the brief gives them (current price first, then other prices, discounts, channels)."""
    from services.api.app.main import CAT_WORDS, regex_brief  # lazy: main imports the API routers
    r, m = regex_brief(text), extract_offers(text, cat_words=CAT_WORDS)
    base = m.baseline_price
    prices = ([base] if base is not None else []) + [p for p in m.prices if p != base]
    alternatives = ([f"{p:g} EGP" for p in prices] + [f"{d:g}% off" for d in m.discounts_pct]
                    + list(m.channel_labels))
    return _finish({
        "study_name": m.product[:60] or "Untitled study", "business_problem": text.strip()[:500],
        "product_service": m.product, "category": r["category"], "geographic_scope": r["governorate"],
        "current_proposition": f"{base:g} EGP" if base is not None else None,
        "primary_decision": "Which option to launch: keep the current offer or change it" if len(alternatives) > 1 else "",
        "alternatives": alternatives,
        "price_range": _price_range(min(prices), max(prices), r["unit"]) if prices else None,
        "input_language": detect_language(text),
    }, parsed_by="regex")


async def extract_brief(text: str, use_llm: bool) -> tuple[S.StudyBrief, Optional[dict]]:
    """Returns (brief, llm usage report or None). Falls back to rules if the LLM call fails."""
    if not use_llm:
        return rules_extract(text), None
    with track() as usage:
        try:
            x = await get_provider().parse(role="brief", user=TEMPLATE + text, output_format=Extracted, system=SYSTEM,
                                           prompt_id="brief_v2", template=TEMPLATE)
        except Exception as e:
            brief = rules_extract(text)
            return brief.model_copy(update={"parsed_by": "regex"}), {**usage.report(), "fallback": type(e).__name__}
    d = x.model_dump()
    pr = _price_range(d.pop("price_min"), d.pop("price_max"), d.pop("price_unit"))
    brief = _finish({**d, "price_range": pr, "input_language": detect_language(text)}, parsed_by="llm")
    return brief, usage.report()


async def screened_brief(text: str, use_llm: bool) -> tuple[S.StudyBrief, list[dict]]:
    """Responsible-use screen first (M1-17): a blocked brief raises 422 with the reasons and nothing is extracted.
    A flagged brief is extracted, carries the screen result and is marked high risk."""
    from .guardrails import blocked_detail, screen
    result, screen_usage = await screen(text, use_llm=use_llm)
    if result.decision == "block":
        raise HTTPException(422, blocked_detail(result))
    brief, usage = await extract_brief(text, use_llm=use_llm)
    update = {"guardrail": result}
    if result.decision == "flag":
        update["risk_level"] = "high"
    usages = [{"step": "safety", **screen_usage}] if screen_usage else []
    if usage:
        usages.append({"step": "brief", **usage})
    return brief.model_copy(update=update), usages
