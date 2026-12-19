"""Study Designer Agent (task M1-09, blueprint 7.1, 9.1): proposes research questions, hypotheses, scenarios,
a sample size and a cost estimate. Nothing is saved or run: the user edits the proposal, saves it with
POST /studies/{id}/design and approves it.

Numbers never come from the LLM: the sample size follows the confidence rubric, the cost estimate follows
the run formula and measured token usage, and a scenario price is kept only if the brief states it.
"""
import math
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from services.api.app import schemas as S
from services.llm import get_provider, model_for, track
from services.llm.registry import cost_usd
from services.orchestrator.offer_text import ARABIC_DIGITS, extract as extract_offers

SYSTEM = (
    "You design a screening study for a simulated Egyptian consumer panel. From the brief, propose research "
    "questions, testable hypotheses and scenarios that compare the alternatives the brief names. Use only prices, "
    "discounts and messages stated in the brief; never invent a number. Hypotheses are proposals to test, not facts. "
    "Each scenario changes one thing against the baseline where possible."
)
TEMPLATE = "Brief (JSON):\n"
CI_TARGET_PTS = 20      # confidence rubric v1: 95% interval narrower than 20 points earns a point
RUBRIC_MIN_N = 100      # confidence rubric v1: 100 or more agents earns a point


class ProposedScenario(BaseModel):
    name: str
    price: Optional[float] = Field(None, description="Price stated in the brief, EGP; null to keep the baseline price")
    discount_pct: float = 0
    channel: Optional[Literal["online", "delivery", "store", "any"]] = None
    message: str = ""
    rationale: str = ""


class Drafted(BaseModel):
    research_questions: list[str]
    hypotheses: list[str]
    scenarios: list[ProposedScenario] = Field(description="Baseline first; 2 to 6 in total")
    complexity: Literal["low", "medium", "high"] = "medium"


def stated_numbers(brief: S.StudyBrief) -> set[float]:
    """Every number the brief states as a possible price (alternatives, price range, problem text). Numbers the
    text marks as a discount, a duration, a count or a year ("30% off", "2 hours", "100 customers") are left out."""
    text = " ".join([brief.business_problem, brief.current_proposition or "", *brief.alternatives])
    nums = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", text.translate(ARABIC_DIGITS).replace(",", ""))}
    nums -= extract_offers(text, cat_words={}).non_prices
    if brief.price_range:
        nums |= {x for x in (brief.price_range.min, brief.price_range.max) if x is not None}
    return nums


def sample_size(max_n: int) -> tuple[int, str]:
    """Smallest n meeting both rubric checks at the worst case p = 0.5 (derived, not an accuracy claim)."""
    half = CI_TARGET_PTS / 2 / 100
    n_ci = math.ceil((1.96 ** 2) * 0.25 / half ** 2)
    n = min(max(n_ci, RUBRIC_MIN_N), max_n)
    why = (f"{n} agents: a 95% interval narrower than {CI_TARGET_PTS} points at p = 0.5 needs at least {n_ci} "
           f"(1.96^2 x 0.25 / 0.10^2), and the confidence rubric v1 rewards 100 or more. This is sampling precision "
           f"of the simulation only, not accuracy against real consumers.")
    if n < max(n_ci, RUBRIC_MIN_N):
        why += f" Capped at the maximum sample size {max_n}."
    return n, why


def cost_estimate(n, rounds, scenarios, engine, repeats, measured: Optional[tuple[int, int, int]]) -> S.CostEstimate:
    """LLM calls follow the engine; cost only from measured tokens per call (never from a guessed token count)."""
    calls = 0 if engine == "rules" else n * (rounds + 1) * scenarios * repeats
    method = (f"rules engine: no LLM calls" if engine == "rules" else
              f"{n} agents x ({rounds} rounds + 1) x {scenarios} scenarios x {repeats} repeat(s) = upper bound on "
              f"consumer calls (word-of-mouth calls are skipped for agents who hear nothing relevant)")
    usd = None
    if calls and measured:
        mcalls, tin, tout = measured
        usd = round(cost_usd(model_for("consumer"), round(calls * tin / mcalls), round(calls * tout / mcalls)) or 0, 4) or None
        method += f"; cost from measured average tokens per call over {mcalls} stored calls"
    elif calls:
        method += "; cost unknown until a run has measured tokens per call"
    return S.CostEstimate(llm_calls=calls, cost_usd=usd, method=method)


LONG_PRODUCT = 60
REVIEW_PRODUCT = "Product name was shortened automatically: check it before approving"


def _product_label(brief: S.StudyBrief) -> str:
    p = brief.product_service or ""
    return p if 0 < len(p) <= LONG_PRODUCT else (extract_offers(p or brief.business_problem, cat_words={}).product or p)


def _rules_draft(brief: S.StudyBrief) -> Drafted:
    """Baseline = the current (or first-mentioned) price; then other prices, discounts and channels in the order the
    brief states them, never sorted. Each alternative changes one thing against the baseline."""
    m = extract_offers(" ".join([brief.business_problem, brief.current_proposition or ""]), cat_words={})
    alt = extract_offers(" ; ".join(brief.alternatives), cat_words={})
    current = extract_offers(brief.current_proposition or "", cat_words={}).prices
    prices = list(dict.fromkeys([*m.prices, *alt.prices]))
    base = current[0] if current else (m.baseline_price if m.baseline_price is not None else (prices[0] if prices else None))
    audience = brief.target_audience or "the selected audience"
    channel = m.base_channel
    scen, hyps = [], []
    if base is not None:
        why = "current price stated in the brief" if current or m.baseline_reason == "marked as current" else \
              "first price stated in the brief (no current price marked)"
        scen.append(ProposedScenario(name=f"Baseline: {base:g} EGP", price=base, channel=channel, rationale=why))
        for p in prices:
            if p != base:
                lower = p < base
                scen.append(ProposedScenario(name=f"{'Lower' if lower else 'Higher'} price: {p:g} EGP", price=p,
                                             channel=channel, rationale="price stated in the brief"))
                if lower:
                    hyps.append(f"A lower price than the baseline raises stated intent among {audience}")
        messages = dict(zip(m.discounts_pct, m.discount_messages))
        for d in dict.fromkeys([*m.discounts_pct, *alt.discounts_pct]):
            scen.append(ProposedScenario(name=f"Promo: {d:g}% off", price=base, discount_pct=d, channel=channel,
                                         message=messages.get(d, f"{d:g}% off")[:200],
                                         rationale="discount stated in the brief, on the baseline price"))
        labels = dict(zip(m.channels, m.channel_labels)) | dict(zip(alt.channels, alt.channel_labels))
        for c, label in labels.items():
            if c != channel:
                scen.append(ProposedScenario(name=f"Channel: {label}", price=base, channel=c,
                                             rationale="ordering channel named in the brief, at the baseline price"))
    scen = scen[:6]
    hyps = list(dict.fromkeys(hyps))
    hyps += [f"Stated intent for '{x.name}' differs from the baseline '{scen[0].name}'" for x in scen[1:]]
    return Drafted(
        research_questions=[f"Which option for {_product_label(brief) or 'the offer'} gets the highest stated intent among {audience}?",
                            "Which segments (area, spending quintile, age, internet use) respond differently?",
                            "What are the main objections, and do they change through word of mouth?"],
        hypotheses=hyps, scenarios=scen, complexity="low" if len(scen) <= 2 else "medium")


def _unique(names: list[str]) -> list[str]:
    seen, out = {}, []
    for n in names:
        k = n.strip().lower()
        seen[k] = seen.get(k, 0) + 1
        out.append(n if seen[k] == 1 else f"{n} ({seen[k]})")
    return out


def _product_flagged(brief: S.StudyBrief) -> bool:
    p = brief.product_service or ""
    if len(p) > LONG_PRODUCT:
        return True
    m = extract_offers(brief.business_problem, cat_words={}) if p.endswith("...") else None
    return bool(m and m.product_needs_review and m.product == p)


async def propose(brief: S.StudyBrief, *, engine: str, rounds: int, max_n: int, use_llm: bool,
                  measured: Optional[tuple[int, int, int]] = None):
    """Returns (design, proposed scenario bodies, warnings, llm usage or None)."""
    usage, warnings = None, []
    draft = None
    if use_llm:
        with track() as t:
            try:
                draft = await get_provider().parse(role="study_design", user=TEMPLATE + brief.model_dump_json(),
                                                   output_format=Drafted, system=SYSTEM, prompt_id="study_design_v1",
                                                   template=TEMPLATE)
            except Exception as e:
                warnings.append(f"Study Designer LLM call failed ({type(e).__name__}); rules proposal used")
        usage = t.report()
    draft = draft or _rules_draft(brief)

    allowed = stated_numbers(brief)
    unit = brief.price_range.unit if brief.price_range else "per_purchase"
    base_price = next((s.price for s in draft.scenarios if s.price is not None and s.price in allowed),
                      brief.price_range.max if brief.price_range and brief.price_range.max is not None else None)
    scenarios = []
    for sc in draft.scenarios[:6]:
        if sc.price is not None and sc.price not in allowed:
            warnings.append(f"Dropped scenario '{sc.name}': price {sc.price:g} EGP is not stated in the brief")
            continue
        price = sc.price if sc.price is not None else base_price
        if price is None:
            warnings.append(f"Dropped scenario '{sc.name}': no price stated in the brief")
            continue
        offer = S.Offer(product=brief.product_service or brief.study_name, category=brief.category, price=price,
                        unit=unit, discount_pct=sc.discount_pct, list_price=price if sc.discount_pct else None,
                        channel=sc.channel or "online", message=sc.message)
        scenarios.append(S.ScenarioCreate(name=sc.name, offer=offer))
    for sc, name in zip(scenarios, _unique([x.name for x in scenarios])):
        sc.name = name  # two scenarios with one name cannot be told apart in results (F03)
    if not scenarios:
        warnings.append("No scenario could be proposed: add the prices or alternatives to test to the brief")
    if _product_flagged(brief):
        warnings.append(REVIEW_PRODUCT)
    if unit == "per_purchase":
        warnings.append("Purchases per month is not part of the brief; set offer.purchases_per_month before saving scenarios")

    n, why = sample_size(max_n)
    repeats = 3 if engine == "rules" else 1
    design = S.StudyDesign(
        research_questions=draft.research_questions, hypotheses=[S.Hypothesis(text=h) for h in draft.hypotheses],
        proposed_sample_size=n, sample_size_rationale=why, rounds=rounds, complexity=draft.complexity,
        cost_estimate=cost_estimate(n, rounds, max(len(scenarios), 1), engine, repeats, measured))
    plan = [f"Population: {n} simulated personas built from published Egyptian survey aggregates",
            f"Scenarios: {len(scenarios)} on the same population and seeds (baseline: {scenarios[0].name if scenarios else 'none'})",
            f"Engine: {engine}; first reaction + {rounds} word-of-mouth rounds; {repeats} repeat(s) for stability",
            "Outputs: interest, stated intent, modelled conversion (assumed rate), segments, objections, confidence label",
            "Nothing runs until you approve the plan"]
    return design, scenarios, plan, warnings, usage
