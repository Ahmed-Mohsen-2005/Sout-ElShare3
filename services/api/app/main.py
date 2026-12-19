"""Sout El Share3 API (FastAPI). Run from the repo root:  uvicorn services.api.app.main:app --port 8000

Generic: any offer, any of Egypt's 27 governorates (or all Egypt), any sample size (default 50).
Every number used in a run is reported back with its source in `run_data`."""
import asyncio
import json
import os
import re
import sqlite3
import time
from datetime import timezone
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from services.api.app.api.v1 import router as v1_router
from services.api.app.ops import install as install_ops
from services.api.app.security import install as install_security
from services.analytics.analysis import DEFAULT_CONVERSION, confidence, recommend, stability, summarize
from services.population.data_sources import CATS, GOVS, NATIONAL, category_options, governorate_options, inflator, run_data
from services.population.personas import build_population, population_check
from services.reporting.report import build_report
from services.llm import get_provider, track
from services.population.api import router as population_router
from services.trust.api import router as trust_router
from services.simulation.simulate import LAMBDA, MAX_STEP, llm_available, run_variant

ROOT = Path(__file__).resolve().parents[3]          # repo root
DB = Path(os.environ.get("SES_DB") or ("/tmp/runs.sqlite" if os.environ.get("VERCEL") else ROOT / "runs.sqlite"))
DEMO = ROOT / "services" / "api" / "demo_run.json"
WEB = ROOT / "apps" / "web" / "out"            # Next.js static export (cd apps/web && npm ci && npm run build)
MAX_N = int(os.environ.get("SES_MAX_AGENTS", "1000"))
APP_VERSION = "0.2.0"

app = FastAPI(title="Sout El Share3")
install_security(app)  # CORS from SES_CORS_ORIGINS, body limit, rate limits, security headers (M1-19)
install_ops(app)  # request ids, structured logs, error handler, /healthz, /readyz, SES_ENV checks (M1-22)
app.include_router(v1_router)  # /api/v1 (M1-04); registered before the SPA catch-all route at the end

# M2 owns these routers; they are defined in services/population/ and services/trust/ and only
# mounted here. See the PR note on cross-folder changes.
app.include_router(population_router)
app.include_router(trust_router)


def db():
    """The old sqlite run table (SES_DB). Read-only since issue #81: every run is stored in the v1 database
    (db.legacy.legacy_table_rows reads it without creating the file); kept for scripts that still open it."""
    c = sqlite3.connect(DB)
    c.execute("create table if not exists runs (id integer primary key, created real, title text, payload text)")
    return c


Unit = Literal["per_purchase", "per_month", "one_time"]
Channel = Literal["online", "delivery", "store", "any"]
Area = Literal["mix", "urban", "rural"]


class Scenario(BaseModel):
    """One alternative tested on the same population. Only the fields set here change; the rest come from the study."""
    name: str
    price: float
    discount_pct: float = Field(0, ge=0, le=90)
    channel: Optional[Channel] = None
    reference_price: Optional[float] = None
    message: str = ""                      # ad text / proposition; read by LLM agents only


class Study(BaseModel):
    product: str = "تطبيق توصيل بقالة (Grocery delivery app)"
    business_question: str = ""
    category: str = "food"
    governorate: str = "dakahlia"          # one of 27 keys, or "egypt"
    area: Area = "mix"
    city: str = ""                         # optional label; defaults to the governorate name
    notes: str = ""
    price_a: float = 10
    price_b: float = 5
    unit: Unit = "per_purchase"
    purchases_per_month: float = 4
    channel: Channel = "online"
    reference_price: Optional[float] = None
    n: int = Field(50, ge=5)
    rounds: int = Field(3, ge=0, le=5)
    scenarios: List[Scenario] = []         # baseline first; empty = [price_a, price_b]
    repeats: int = Field(0, ge=0, le=10)   # repeated runs for stability; 0 = auto (3 rules, 1 llm)
    conversion_rate: float = Field(DEFAULT_CONVERSION, gt=0, le=1)
    engine: Literal["auto", "llm", "rules"] = "auto"
    seed: int = 7


class BriefText(BaseModel):
    text: str


def _place_label(s: Study):
    if s.city:
        return s.city
    if s.governorate == NATIONAL:
        return "كل مصر (عينة موزونة بالسكان)"
    g = GOVS[s.governorate]
    return {"urban": f"{g['capital_ar']} (حضر)", "rural": f"ريف {g['name_ar']}"}.get(s.area, f"{g['name_ar']} (حضر وريف)")


@app.get("/api/meta")
def meta():
    return {"llm_available": llm_available(), "model": os.environ.get("SES_MODEL", "claude-haiku-5-5"),
            "governorates": governorate_options(), "categories": category_options(),
            "units": [{"key": "per_purchase", "label": "per purchase / order"}, {"key": "per_month", "label": "per month (subscription)"},
                      {"key": "one_time", "label": "one-time price"}],
            "channels": [{"key": "online", "label": "Online / app"}, {"key": "delivery", "label": "Delivery (phone or app)"},
                         {"key": "store", "label": "Physical store"}, {"key": "any", "label": "Any channel"}],
            "max_agents": MAX_N, "herding": {"lambda": LAMBDA, "max_step": MAX_STEP},
            "inflators": {k: round(inflator(v["cpi"]), 2) for k, v in CATS.items()}}


# ---------------------------------------------------------------- brief agent
CAT_WORDS = {
    "restaurants": ["restaurant", "food delivery", "meal", "cafe", "coffee", "مطعم", "وجبات", "كافيه", "أكل جاهز", "talabat"],
    "food": ["grocery", "groceries", "supermarket", "بقالة", "سوبر ماركت", "خضار", "food", "أكل"],
    "health": ["pharmacy", "clinic", "doctor", "health", "medicine", "صيدلية", "دكتور", "عيادة", "دوا", "أدوية", "دواء", "علاج", "تحاليل"],
    "education": ["course", "school", "tutor", "lesson", "education", "كورس", "دروس", "مدرسة", "سنتر", "تعليم"],
    "communication": ["internet", "mobile", "data", "telecom", "sim", "باقة", "نت", "موبايل", "اتصالات"],
    "transport": ["ride", "taxi", "bus", "transport", "uber", "مواصلات", "توصيلة", "تاكسي", "أوبر", "ميكروباص"],
    "clothing": ["clothes", "clothing", "shoes", "fashion", "لبس", "هدوم", "جزم", "ملابس"],
    "furnishings": ["appliance", "furniture", "fridge", "washing machine", "أجهزة", "غسالة", "تلاجة", "أثاث"],
    "housing": ["rent", "electricity", "water", "gas", "solar", "إيجار", "كهربا", "شقة", "عداد"],
    "recreation": ["game", "cinema", "streaming", "netflix", "gym", "club", "سينما", "جيم", "نادي", "اشتراك ألعاب"],
    "personal": ["salon", "barber", "cosmetic", "laundry", "كوافير", "حلاق", "مكوجي", "مغسلة"],
}


def regex_brief(text: str) -> dict:
    t = text.lower()
    out = Study().model_dump()
    out.update(product=text.strip().split("\n")[0][:120] or out["product"], notes=text.strip()[:500], city="")
    nums = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?:egp|le|l\.e|جنيه|ج\b|pound)", t)] or \
           [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t) if 0 < float(x) < 10_000_000]
    if nums:
        out["price_a"] = nums[0]
        out["price_b"] = nums[1] if len(nums) > 1 else round(nums[0] / 2, 2)
    for k, g in GOVS.items():
        if g["name"].lower() in t or g["name_ar"] in text or g["capital_ar"] in text or k.replace("_", " ") in t:
            out["governorate"] = k
            break
    else:
        if any(w in t for w in ("egypt", "مصر", "national")):
            out["governorate"] = NATIONAL
    for cat, words in CAT_WORDS.items():
        if any(w in t for w in words):
            out["category"] = cat
            break
    if any(w in t for w in ("month", "subscription", "شهري", "اشتراك", "في الشهر")):
        out["unit"] = "per_month"
    elif any(w in t for w in ("one-time", "one time", "device", "appliance", "مرة واحدة", "جهاز")):
        out["unit"] = "one_time"
    if any(w in t for w in ("store", "shop", "branch", "محل", "فرع")):
        out["channel"] = "store"
    elif any(w in t for w in ("app", "online", "website", "أبلكيشن", "تطبيق", "اونلاين", "أونلاين", "موقع")):
        out["channel"] = "online"
    elif any(w in t for w in ("delivery", "توصيل", "دليفري")):
        out["channel"] = "delivery"
    if any(w in t for w in ("village", "rural", "ريف", "قرى", "قرية")) and not any(w in t for w in ("city", "urban", "مدينة")):
        out["area"] = "rural"
    return out


BRIEF_TEMPLATE = "Extract a price-test brief for a simulated Egyptian consumer panel. Brief:\n"


@app.post("/api/brief")
async def parse_brief(b: BriefText):
    """Brief agent: free text (Arabic/English/Franco) -> structured offer. Regex fallback without a key."""
    from services.orchestrator.guardrails import blocked_detail, rule_screen, decide
    g = decide(rule_screen(b.text))
    if g.decision == "block":
        raise HTTPException(422, blocked_detail(g))
    out = regex_brief(b.text)
    out["parsed_by"] = "regex"
    out["guardrail"] = g.model_dump(mode="json")
    if llm_available():
        try:
            gov_keys = [NATIONAL] + list(GOVS)

            class Parsed(BaseModel):
                product: str = Field(description="Short name of the product or service")
                category: Literal[tuple(CATS)] = Field(description="Household budget category the purchase comes from")
                governorate: Literal[tuple(gov_keys)] = Field(description="Target governorate key; 'egypt' if national or not stated")
                area: Area
                price_a: float = Field(description="Proposed price in EGP")
                price_b: float = Field(description="Alternative price to compare; if none given, a meaningful lower price")
                unit: Unit
                purchases_per_month: float = Field(description="Typical uses per month for per_purchase; 1 otherwise")
                channel: Channel
                reference_price: Optional[float] = Field(description="What people pay today for the closest alternative, if stated; else null")
                notes: str

            with track() as usage:
                try:
                    parsed = await get_provider().parse(
                        role="brief", user=BRIEF_TEMPLATE + b.text, output_format=Parsed,
                        prompt_id="brief_extract", template=BRIEF_TEMPLATE)
                    out.update(parsed.model_dump())
                    out["parsed_by"] = "llm"
                finally:
                    out["llm_usage"] = usage.report()
        except Exception as e:
            out["parsed_by"] = f"regex ({type(e).__name__})"
    return out


# ---------------------------------------------------------------- study
def engine_versions(engine: str, seed: int, repeats: int) -> dict:
    """Versions of the code that produce a run (blueprint 14.2); stored with every run."""
    return {"app": APP_VERSION, "persona_schema": "1", "behavioral_model": "rules-utility-1" if engine == "rules" else "llm-1",
            "social_model": "fj-anchor-0.4-step1", "confidence_rubric": "v1", "seed": seed, "repeats": repeats}


def resolve_engine(requested: str) -> str:
    engine = "llm" if (requested == "llm" or (requested == "auto" and llm_available())) else "rules"
    if engine == "llm" and not llm_available():
        raise HTTPException(400, "No Claude credentials set; use engine=rules")
    return engine


@app.post("/api/study")
async def study(s: Study):
    """Legacy run endpoint: runs the study and stores it in the v1 store (no study attached). The result carries
    run_id (integer, for the legacy picker) and v1_run_id."""
    from services.api.app.api.v1.deps import database
    from services.api.app.db import import_legacy_run
    from services.api.app.db import models as M
    result = await execute_study(s)
    with database().session() as ss:
        rid = import_legacy_run(ss, result)
        ss.flush()
        return ss.get(M.SimulationRun, rid).payload


async def execute_study(s: Study, progress=None) -> dict:
    """Run a study and return the engine result; callers store it (v1 store, issue #81). `progress(event: dict)` is called as work completes:
    {"type": "population_built"} and {"type": "variant_completed", "scenario_index", "repeat", "rounds"}; it is
    also passed to the engine (run_variant), which may report finer progress."""
    emit = progress or (lambda event: None)
    from services.orchestrator.guardrails import blocked_detail, decide, rule_screen
    g = decide(rule_screen(" ".join([s.product, s.business_question, s.notes, *(x.message for x in s.scenarios)])))
    if g.decision == "block":
        raise HTTPException(422, blocked_detail(g))
    if s.governorate != NATIONAL and s.governorate not in GOVS:
        raise HTTPException(400, f"Unknown governorate '{s.governorate}'")
    if s.category not in CATS:
        raise HTTPException(400, f"Unknown category '{s.category}'")
    if s.n > MAX_N:
        raise HTTPException(400, f"Sample size above {MAX_N}; raise SES_MAX_AGENTS to allow it")
    if s.price_a < 0 or s.price_b < 0:
        raise HTTPException(400, "Prices must be zero or more")
    engine = resolve_engine(s.engine)
    t0 = time.time()
    scen = s.scenarios or [Scenario(name=f"A: {s.price_a:g} EGP", price=s.price_a), Scenario(name=f"B: {s.price_b:g} EGP", price=s.price_b)]
    if not 1 <= len(scen) <= 6:
        raise HTTPException(400, "Use 1 to 6 scenarios")
    people = build_population(n=s.n, governorate=s.governorate, area=s.area, category=s.category, seed=s.seed)
    emit({"type": "population_built", "n": len(people)})
    scale = max([x.price for x in scen] + [1])
    base = {"product": s.product, "category": s.category, "category_label": CATS[s.category]["label"],
            "city": _place_label(s), "unit": s.unit, "purchases_per_month": s.purchases_per_month if s.unit == "per_purchase" else 1,
            "channel": s.channel, "reference_price": s.reference_price, "notes": s.notes,
            "price_scale": scale, "conversion_rate": s.conversion_rate, "seed": s.seed}
    briefs = []
    for i, x in enumerate(scen):
        b = {**base, "scenario_id": f"S{i}", "scenario_name": x.name, "is_baseline": i == 0,
             "list_price": x.price, "discount_pct": x.discount_pct, "price": round(x.price * (1 - x.discount_pct / 100), 2),
             "message": x.message}
        if x.channel:
            b["channel"] = x.channel
        if x.reference_price is not None:
            b["reference_price"] = x.reference_price
        b["changed_variables"] = {k: b[k] for k in ("price", "discount_pct", "channel", "reference_price", "message")
                                  if i > 0 and b[k] != briefs[0][k]} if briefs else {}
        briefs.append(b)
    repeats = s.repeats or (3 if engine == "rules" else 1)
    # same population and same seed across scenarios: only the scenario variables change (blueprint 10.3)
    async def one(i, b, k):
        v = await run_variant(people, b, s.rounds, engine, seed=s.seed + k, progress=progress)
        emit({"type": "variant_completed", "scenario_index": i, "repeat": k, "rounds": v["rounds"], "people": people})
        return v

    try:
        main_runs = await asyncio.gather(*[one(i, b, 0) for i, b in enumerate(briefs)])
        extra = await asyncio.gather(*[one(i, b, k) for k in range(1, repeats) for i, b in enumerate(briefs)]) if repeats > 1 else []
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    variants = []
    for i, (b, v) in enumerate(zip(briefs, main_runs)):
        sm = summarize(people, v, b)
        reps = [sm["measures"]["stated_intent_pct"]["value"]] + [
            summarize(people, extra[(k - 1) * len(briefs) + i], b)["measures"]["stated_intent_pct"]["value"] for k in range(1, repeats)]
        sm["stability"] = stability(reps)
        sm["confidence"] = confidence(sm, sm["stability"], s.n, CATS[s.category]["status"], engine, bool(b["message"]) and engine == "rules")
        variants.append({"brief": b, "summary": sm, "rounds": v["rounds"]})
    result = {
        "study": s.model_dump(), "engine": engine, "seconds": round(time.time() - t0, 1),
        "personas": people, "population_check": population_check(people),
        "run_data": run_data(s.governorate, s.area, s.category, people),
        "variants": variants,
        "recommendations": recommend([v["summary"] for v in variants], briefs),
        "llm_calls": sum(v["llm_calls"] for v in main_runs + list(extra)),
        "llm_fallbacks": sum(v["llm_fallbacks"] for v in main_runs + list(extra)),
        "llm_first_error": next((v["llm_first_error"] for v in main_runs if v["llm_first_error"]), None),
        "model": os.environ.get("SES_MODEL", "claude-haiku-5-5") if engine == "llm" else None,
        "versions": engine_versions(engine, s.seed, repeats),
    }
    return result


def load_payload(rid: str) -> dict:
    """One resolver for a run's stored engine result (issue #81): a legacy integer id (the v1 store first, then the
    old sqlite table, read-only) or a v1 run id. The payload carries run_id (integer or null) and v1_run_id."""
    from sqlalchemy import select
    from services.api.app.api.v1.deps import database
    from services.api.app.db import legacy_table_rows
    from services.api.app.db import models as M
    rid = str(rid).strip()
    with database().session() as s:
        if rid.isdigit():
            row = s.scalars(select(M.SimulationRun).filter_by(legacy_run_id=int(rid))
                            .order_by(M.SimulationRun.created_at.desc())).first()
        elif re.fullmatch(r"run-[\w-]+", rid):
            row = s.get(M.SimulationRun, rid)
        else:
            raise HTTPException(404, f"Run '{rid}' not found: use an integer run id or a v1 id (run-...)")
        if row is not None and row.payload:
            return {**row.payload, "run_id": row.legacy_run_id, "v1_run_id": row.id}
        if row is not None and row.legacy_run_id is not None:
            rid = str(row.legacy_run_id)  # a v1 run from before the single store: payload still in sqlite
        v1_id = row.id if row is not None else None
    if rid.isdigit():
        hit = next((r for r in legacy_table_rows() if r[0] == int(rid)), None)
        if hit:
            return {**json.loads(hit[3]), "run_id": hit[0], "v1_run_id": v1_id, "title": hit[2]}
    if v1_id is not None:
        raise HTTPException(409, f"Run '{v1_id}' has no stored engine result yet")
    raise HTTPException(404, f"Run '{rid}' not found")


@app.get("/api/runs")
def runs():
    """Legacy run picker: completed runs with an integer id, newest first (30). Rows of the v1 store, plus rows that
    exist only in the old sqlite table (read-only). run_id is the v1 id (null for sqlite-only rows)."""
    from sqlalchemy import select
    from services.api.app.api.v1.deps import database
    from services.api.app.db import legacy_table_rows, result_title
    from services.api.app.db import models as M
    with database().session() as s:
        rows = s.execute(select(M.SimulationRun.id, M.SimulationRun.legacy_run_id, M.SimulationRun.created_at,
                                M.SimulationRun.payload).where(M.SimulationRun.legacy_run_id.is_not(None),
                                                               M.SimulationRun.payload.is_not(None))).all()
    out, seen = [], set()
    for vid, lid, created, payload in sorted(rows, key=lambda r: (r[2], r[0]), reverse=True):
        if lid in seen:
            continue  # duplicate integers across processes: the newest run wins (same rule as load_payload)
        seen.add(lid)
        ts = created.timestamp() if created.tzinfo else created.replace(tzinfo=timezone.utc).timestamp()
        out.append({"id": lid, "created": ts, "title": result_title(payload), "run_id": vid})
    out += [{"id": i, "created": t, "title": ti, "run_id": None} for i, t, ti, _ in legacy_table_rows() if i not in seen]
    return sorted(out, key=lambda r: (r["created"], r["id"]), reverse=True)[:30]


@app.get("/api/runs/{rid}")
def run(rid: str):
    return load_payload(rid)


@app.get("/api/runs/{rid}/report", response_class=HTMLResponse)
def run_report(rid: str):
    p = load_payload(rid)
    return build_report({**p, "run_id": p.get("run_id") or p.get("v1_run_id")})


@app.get("/api/demo/report", response_class=HTMLResponse)
def demo_report():
    return build_report(demo())


@app.get("/api/demo")
def demo():
    if not DEMO.exists():
        raise HTTPException(404, "No cached demo run yet")
    return json.loads(DEMO.read_text(encoding="utf-8"))


def mount_ui(app: FastAPI, web=None):
    """Serve the web app after every API route. The Next.js export has a real page per route (/live/ ->
    live/index.html) and its own 404.html, so no catch-all route is needed. Without a build (cd apps/web &&
    npm ci && npm run build) the API runs alone."""
    web = web or WEB
    if web.exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")


mount_ui(app)  # last: API routes registered above take precedence
