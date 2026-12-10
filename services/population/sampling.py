"""Weighted sampling engine and audience filters (tasks M2-04, M2-05; blueprint 7.2, 8.5, 17.1).

Two sampling methods, and the engine always says which one it used:

  "microdata"            whole respondent or household records are drawn from a licensed survey
                         file with probability proportional to the survey weight. Joint
                         distributions come from the data, because a whole record is kept
                         together. Available only once data/registry.yaml approves a restricted
                         source and the ingestion pipeline has run.

  "calibrated_aggregate" the fallback in use today. Attributes are drawn from published marginal
                         distributions with modelled dependence between them, then whole candidate
                         samples are scored against the published targets and the closest is kept.
                         It is labelled a fallback everywhere it reaches a user, because the joint
                         structure is a model, not an observation.

Everything here is seeded and reproducible: the same AudienceDefinition and seed give the same
records, byte for byte.

Rules this module enforces:
  - no independently sampled attributes that produce an impossible household (checked in
    `_plausible`, and tested);
  - a filter that leaves too little of the source behind raises a coverage warning rather than
    quietly returning a thin sample;
  - the engine never implies governorate-level precision the survey cannot support (HIECS has six
    strata, not 27 governorates), and says so in the warnings when a single governorate is picked.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, asdict
from statistics import NormalDist

from services.population import registry
from services.population.data_sources import (AB, GOVS, HIECS, NATIONAL, PRIORS, SIGMA_WITHIN_REGION,
                                              stratum)
from services.population.ingestion import SPECS, load_processed

ND = NormalDist()

NAT_MEAN = HIECS["pc_exp_national"]
NAT_SIGMA = PRIORS["spending_spread"]["national_sigma"]
NAT_MU = math.log(NAT_MEAN) - NAT_SIGMA ** 2 / 2

EDUCATION = {lv["key"]: lv for lv in PRIORS["education"]["levels"]}
ASSET_BANDS = {b["key"]: b for b in PRIORS["asset_proxy"]["bands"]}
AGE_BAND_KEYS = ("20-29", "30-44", "45-59", "60+")

# A filtered frame thinner than this cannot carry a subgroup claim (blueprint 7.2, 8.5).
MIN_SOURCE_RECORDS = 30
MIN_ACCEPTANCE = 0.02           # below this, rejection sampling is telling us the audience is rare
MAX_DRAW_ATTEMPTS = 400         # per accepted record


def age_band(age: int) -> str:
    return "20-29" if age < 30 else "30-44" if age < 45 else "45-59" if age < 60 else "60+"


def asset_band(quintile: int) -> str:
    for b in PRIORS["asset_proxy"]["bands"]:
        if quintile in b["quintiles"]:
            return b["key"]
    return "middle"


@dataclass
class AudienceDefinition:
    """Everything the user can filter on (blueprint 7.2 "Audience filters", M2-05).

    A filter left at its default does not constrain the draw. Only filters the source can
    support are offered; `unsupported` records anything the caller asked for that we refuse to
    pretend we can do.
    """
    name: str = ""
    governorate: str = NATIONAL
    area: str = "mix"                               # mix | urban | rural
    age_bands: tuple = ()                           # subset of AGE_BAND_KEYS
    education: tuple = ()                           # subset of EDUCATION keys
    employment: tuple = ()                          # "employed" | "not_employed" | "student" | "retired"
    income_quintiles: tuple = ()                    # subset of 1..5 (expenditure quintiles)
    asset_proxy: tuple = ()                         # subset of ASSET_BANDS keys
    hh_size_min: int = 1
    hh_size_max: int = 30
    has_children: bool | None = None
    internet: bool | None = None
    category: str = "food"                          # shapes the budget field, not the filter
    unsupported: tuple = ()

    def __post_init__(self):
        if self.governorate != NATIONAL and self.governorate not in GOVS:
            raise ValueError(f"Unknown governorate {self.governorate!r}")
        if self.area not in ("mix", "urban", "rural"):
            raise ValueError(f"Unknown area {self.area!r}")
        for b in self.age_bands:
            if b not in AGE_BAND_KEYS:
                raise ValueError(f"Unknown age band {b!r}; use {AGE_BAND_KEYS}")
        for e in self.education:
            if e not in EDUCATION:
                raise ValueError(f"Unknown education level {e!r}; use {tuple(EDUCATION)}")
        for a in self.asset_proxy:
            if a not in ASSET_BANDS:
                raise ValueError(f"Unknown purchasing-power band {a!r}; use {tuple(ASSET_BANDS)}")
        for q in self.income_quintiles:
            if q not in (1, 2, 3, 4, 5):
                raise ValueError(f"Expenditure quintiles are 1 to 5, got {q!r}")
        if self.hh_size_min > self.hh_size_max:
            raise ValueError("hh_size_min is above hh_size_max")

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items()}

    @classmethod
    def from_dict(cls, d: dict) -> "AudienceDefinition":
        known = {f for f in cls.__dataclass_fields__}
        clean, unsupported = {}, []
        for k, v in (d or {}).items():
            if k in known:
                clean[k] = tuple(v) if isinstance(v, list) else v
            else:
                unsupported.append(k)
        if unsupported:
            clean["unsupported"] = tuple(unsupported)
        return cls(**clean)

    def active_filters(self) -> dict:
        base = AudienceDefinition()
        return {k: v for k, v in self.to_dict().items()
                if k not in ("name", "category", "unsupported") and v != base.to_dict()[k]}

    def matches(self, r: dict) -> bool:
        if self.age_bands and r["age_band"] not in self.age_bands:
            return False
        if self.education and r["education"] not in self.education:
            return False
        if self.employment and r["employment_status"] not in self.employment:
            return False
        if self.income_quintiles and r["quintile"] not in self.income_quintiles:
            return False
        if self.asset_proxy and r["asset_band"] not in self.asset_proxy:
            return False
        if not (self.hh_size_min <= r["hh_size"] <= self.hh_size_max):
            return False
        if self.has_children is not None and bool(r["children"]) != self.has_children:
            return False
        if self.internet is not None and r["internet"] != self.internet:
            return False
        return True


# --------------------------------------------------------------------------- method selection
def available_method() -> tuple[str, dict]:
    """Which sampling method the data currently supports, and why."""
    for spec_id in SPECS:
        entry = registry.by_id(SPECS[spec_id].registry_id)
        if entry["approval_status"] == "approved" and load_processed(spec_id) is not None:
            return "microdata", {"dataset": spec_id, "registry_id": entry["id"],
                                 "weights": entry["weight_variables"]}
    return "calibrated_aggregate", {
        "reason": "no licensed microdata is ingested yet (see docs/data-governance/data-access.md)",
        "status": "fallback",
        "limitation": "joint distributions between attributes are modelled, not observed; "
                      "weighted and unweighted counts are equal because no survey weights are available to us",
    }


# --------------------------------------------------------------------------- the draw
def _education(rng, urban: bool, age: int, quintile: int) -> str:
    """Education level from the prior shares, tilted by urban/rural, age and spending quintile."""
    p = PRIORS["education"]
    log_odds = {}
    for lv in p["levels"]:
        k = lv["key"]
        lo = math.log(max(lv["share"], 1e-6))
        lo += p["urban_log_odds"][k] * (1 if urban else -1) * 0.5
        lo += p["age_log_odds_per_decade_over_30"][k] * max(0, (age - 30)) / 10
        lo += p["quintile_log_odds_per_step"][k] * (quintile - 3)
        log_odds[k] = lo
    m = max(log_odds.values())
    w = {k: math.exp(v - m) for k, v in log_odds.items()}
    tot = sum(w.values())
    r, acc = rng.random(), 0.0
    for k, v in w.items():
        acc += v / tot
        if r <= acc:
            return k
    return "secondary"


def _occupation(rng, female: bool, age: int, urban: bool, education: str) -> tuple[str, str]:
    """(occupation label in Egyptian Arabic, employment_status)."""
    emp = PRIORS["employment"]
    if age >= emp["retirement_age"] and rng.random() < 0.75:
        return ("على المعاش" if not female else "على المعاش", "retired")
    if age <= emp["student_age_max"] and education == "tertiary" and rng.random() < 0.5:
        return ("طالب" if not female else "طالبة", "student")
    if female:
        r = rng.random()
        if r < AB["women_housewives_2022"]:
            return "ربة منزل", "not_employed"
        if r < AB["women_housewives_2022"] + AB["women_employed_2022"]:
            return ("موظفة" if education in ("secondary", "tertiary") else "شغالة بالقطعة"), "employed"
        return ("بتشتغل من البيت", "employed") if rng.random() < 0.5 else ("ربة منزل", "not_employed")
    mix = emp["male_urban"] if urban else emp["male_rural"]
    r, acc = rng.random(), 0.0
    for occ, p in mix.items():
        acc += p
        if r <= acc:
            return occ, "employed"
    return next(iter(mix)), "employed"


def _quintile(pc: float) -> int:
    z = (math.log(pc) - NAT_MU) / NAT_SIGMA
    return min(5, int(ND.cdf(z) * 5) + 1)


def _pick(rng, dist: dict):
    r, acc = rng.random(), 0.0
    for k, p in dist.items():
        acc += p
        if r <= acc:
            return k
    return list(dist)[-1]


def _plausible(r: dict) -> bool:
    """Reject households the source could not contain. Blueprint 7.2: never create an
    implausible household by sampling correlated attributes independently."""
    if r["hh_size"] < 1 or r["hh_size"] > 20:
        return False
    if r["children"] > max(0, r["hh_size"] - 1):
        return False
    if r["age"] < 20:
        return False
    if r["children"] > 0 and r["age"] < 20 + 1:
        return False
    if r["education"] == "tertiary" and r["age"] < 21:
        return False
    if r["employment_status"] == "retired" and r["age"] < PRIORS["employment"]["retirement_age"] - 5:
        return False
    if r["pc_exp_2122"] <= 0:
        return False
    return True


def _draw_record(rng, audience: AudienceDefinition) -> dict:
    """One synthetic household record, drawn as a whole so its attributes stay consistent."""
    keys = list(GOVS)
    weights = [GOVS[k]["population_2017"] for k in keys]
    gkey = rng.choices(keys, weights=weights)[0] if audience.governorate == NATIONAL else audience.governorate
    g = GOVS[gkey]
    urban = rng.random() < g["urban_share"] if audience.area == "mix" else audience.area == "urban"
    st = stratum(gkey, urban)

    size = int(_pick(rng, {int(k): v for k, v in PRIORS["hh_size_shape"]["urban" if urban else "rural"].items()}))
    mean_pc = HIECS["pc_exp_by_stratum"][st]
    mu = math.log(mean_pc) - SIGMA_WITHIN_REGION ** 2 / 2
    pc = math.exp(rng.gauss(mu, SIGMA_WITHIN_REGION))
    q = _quintile(pc)

    bands = PRIORS["age_bands"]["bands"]
    lo, hi, _ = _pick(rng, {tuple(b): b[2] for b in bands})
    age = rng.randint(lo, hi)
    if size == 1:
        age = rng.randint(55, 72) if rng.random() < 0.6 else rng.randint(22, 30)
    female = rng.random() < 0.5
    children = max(0, size - 2) if 25 <= age <= 55 else max(0, size - 3) if age > 55 else max(0, size - 2) // 2

    education = _education(rng, urban, age, q)
    occupation, employment_status = _occupation(rng, female, age, urban, education)

    fi = PRIORS["food_insecurity_by_quintile"]
    p_fi = fi["by_quintile"][str(q)] + (fi["female_offset"] if female else fi["male_offset"])
    food_insecure = rng.random() < p_fi

    net = PRIORS["internet_by_age_band"]
    band_i = AGE_BAND_KEYS.index(age_band(age))
    p_net = (net["p_by_band"][str(band_i)]
             + (net["urban_offset"] if urban else net["rural_offset"])
             + (q - 3) * net["quintile_step"]
             + (net["tertiary_offset"] if education == "tertiary" else 0.0)
             + (net["none_education_offset"] if education == "none" else 0.0))
    internet = rng.random() < max(0.03, min(0.98, p_net))
    online_daily = internet and rng.random() < net["online_daily_given_internet"]
    news = ("سوشيال ميديا" if rng.random() < (0.65 if age < 45 else 0.35) else "التليفزيون") if internet else "التليفزيون"

    return {
        "gov": gkey, "gov_name": g["name"], "stratum": st, "urban": urban,
        "hh_size": size, "children": children, "pc_exp_2122": pc, "quintile": q,
        "asset_band": asset_band(q), "age": age, "age_band": age_band(age),
        "gender": "female" if female else "male", "education": education,
        "occupation": occupation, "employment_status": employment_status,
        "employed": employment_status == "employed",
        "employed_woman": female and employment_status == "employed",
        "food_insecure": food_insecure, "internet": internet, "online_daily": online_daily,
        "news": news, "weight": 1.0, "source": "calibrated_aggregate",
    }


# --------------------------------------------------------------------------- microdata path
def _microdata_frame(dataset: str, audience: AudienceDefinition) -> list[dict]:
    data = load_processed(dataset)
    rows = []
    for raw in data["rows"]:
        r = {
            "gov": raw.get("governorate"), "gov_name": raw.get("governorate"),
            "urban": bool(raw.get("urban")), "hh_size": raw.get("hh_size") or 1,
            "children": max(0, (raw.get("hh_size") or 1) - 2),
            "pc_exp_2122": raw.get("pc_exp_month") or 0.0,
            "age": raw.get("head_age") or raw.get("age") or 30,
            "gender": "female" if raw.get("head_female") or raw.get("female") else "male",
            "education": raw.get("head_education") or raw.get("education") or "basic",
            "occupation": raw.get("head_employment") or "", "weight": raw["_weight"],
            "source": "microdata", "source_record": raw["_id"],
        }
        r["stratum"] = raw.get("stratum") or "metropolitan"
        r["quintile"] = _quintile(max(r["pc_exp_2122"], 1))
        r["asset_band"] = asset_band(r["quintile"])
        r["age_band"] = age_band(r["age"])
        r["employment_status"] = "employed" if r["occupation"] else "not_employed"
        r["employed"] = r["employment_status"] == "employed"
        r["employed_woman"] = r["gender"] == "female" and r["employed"]
        r["food_insecure"] = bool(raw.get("ran_out_of_food"))
        r["internet"] = bool(raw.get("internet_use", True))
        r["online_daily"] = r["internet"]
        r["news"] = "التليفزيون"
        rows.append(r)
    if audience.governorate != NATIONAL:
        rows = [r for r in rows if r["gov"] == audience.governorate]
    if audience.area != "mix":
        rows = [r for r in rows if r["urban"] == (audience.area == "urban")]
    return [r for r in rows if audience.matches(r)]


# --------------------------------------------------------------------------- public entry point
def draw(audience: AudienceDefinition, n: int, seed: int = 7, tries: int = 25) -> dict:
    """Draw `n` whole records for this audience. Returns records plus method and coverage metadata.

    `tries` candidate samples are drawn and the one closest to the published targets is kept
    (calibrated sample selection: small samples are noisy, and a user comparing scenarios on
    50 agents deserves a sample that sits on the published marginals). The selection is part of
    the method and is reported as such.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    method, meta = available_method()
    if method == "microdata":
        return _draw_microdata(audience, n, seed, meta)
    return _draw_calibrated(audience, n, seed, tries, meta)


def _draw_microdata(audience: AudienceDefinition, n: int, seed: int, meta: dict) -> dict:
    frame = _microdata_frame(meta["dataset"], audience)
    warnings = coverage_warnings(audience, source_records=len(frame), acceptance=None)
    if not frame:
        raise ValueError("No source records match this audience; widen the filters.")
    rng = random.Random(seed)
    weights = [r["weight"] for r in frame]
    records = [dict(frame[i]) for i in
               (rng.choices(range(len(frame)), weights=weights, k=n))]
    for i, r in enumerate(records):
        r["draw_index"] = i
    return {
        "records": records, "method": "microdata", "method_meta": meta, "seed": seed,
        "frame": {"source_records": len(frame), "effective_n": _effective_n(weights),
                  "weighted": True},
        "warnings": warnings,
        "sources": ["census_2017_governorates", meta["registry_id"]],
    }


def _draw_calibrated(audience: AudienceDefinition, n: int, seed: int, tries: int, meta: dict) -> dict:
    # Calibrated sample selection may only score a sample on targets the audience's own filters
    # leave valid. A rural, poorest-quintile audience is not meant to sit on the national mean,
    # and nudging it there would manufacture evidence.
    applicable = applicable_targets(audience)
    tries = (tries if n <= 300 else 3) if applicable else 1
    best = None
    for t in range(tries):
        cand, acceptance = _draw_once(audience, n, seed * 1000 + t)
        rows = [r for r in marginal_check(cand, audience) if r["applies"]]
        err = sum(abs(r["sample"] - r["target"]) / r["target"] for r in rows) if rows else 0.0
        if best is None or err < best[0]:
            best = (err, cand, acceptance)
    _, records, acceptance = best
    for i, r in enumerate(records):
        r["draw_index"] = i
    modelled_share = acceptance
    return {
        "records": records, "method": "calibrated_aggregate", "method_meta": meta, "seed": seed,
        "frame": {"source_records": None, "modelled_population_share": round(modelled_share, 4),
                  "weighted": False,
                  "note": "no survey weights are available to us, so weighted and unweighted counts are equal"},
        "selection": {"candidate_samples": tries,
                      "kept": "closest to the published marginals that this audience leaves valid"
                              if applicable else "first draw (the filters leave no national target valid)",
                      "calibrated_on": sorted(applicable), "target_error": round(best[0], 4)},
        "warnings": coverage_warnings(audience, source_records=None, acceptance=acceptance),
        "sources": ["census_2017_governorates", "hiecs_2021_22_published",
                    "arab_barometer_vii_egypt_published", "persona_attribute_priors"],
    }


def _draw_once(audience: AudienceDefinition, n: int, seed: int) -> tuple[list, float]:
    rng = random.Random(seed)
    out, attempts = [], 0
    while len(out) < n:
        attempts += 1
        if attempts > n * MAX_DRAW_ATTEMPTS:
            raise ValueError(
                "This audience is too narrow for the population evidence we have: "
                f"{len(out)} of {n} agents after {attempts} draws. Widen the filters.")
        r = _draw_record(rng, audience)
        if _plausible(r) and audience.matches(r):
            out.append(r)
    return out, len(out) / attempts


def _effective_n(weights) -> float:
    tot = sum(weights)
    return round((tot ** 2) / sum(w * w for w in weights), 1) if tot else 0.0


# --------------------------------------------------------------------------- coverage (M2-05)
def coverage_warnings(audience: AudienceDefinition, source_records: int | None,
                      acceptance: float | None) -> list[dict]:
    """Warn before a thin or over-precise audience is used. Each warning is shown in the UI."""
    out = []
    if audience.unsupported:
        out.append({"level": "error", "code": "unsupported_filter",
                    "message": f"These filters are not supported by the source data and were ignored: "
                               f"{', '.join(audience.unsupported)}."})
    if source_records is not None and source_records < MIN_SOURCE_RECORDS:
        out.append({"level": "error", "code": "thin_frame",
                    "message": f"Only {source_records} source records match this audience "
                               f"(minimum {MIN_SOURCE_RECORDS}). Results for it would be noise; widen the filters."})
    if acceptance is not None and acceptance < MIN_ACCEPTANCE:
        out.append({"level": "warning", "code": "rare_audience",
                    "message": f"This audience is about {acceptance * 100:.1f}% of the modelled population. "
                               "The sample is drawn by rejection, so it is small and uncertain."})
    if audience.governorate != NATIONAL:
        g = GOVS[audience.governorate]
        out.append({"level": "info", "code": "governorate_precision",
                    "message": f"HIECS publishes six strata, not 27 governorates. {g['name']} uses the "
                               f"'{g['hiecs_region']}' stratum means, so this is a stratum-level estimate "
                               f"shown for {g['name']}, not a governorate-level survey estimate."})
    if len(audience.active_filters()) >= 4:
        out.append({"level": "warning", "code": "many_filters",
                    "message": f"{len(audience.active_filters())} filters are active. Each one narrows the "
                               "evidence behind the result; check the confidence label before quoting it."})
    for key, label in (("education", "education"), ("employment", "employment status"),
                       ("asset_proxy", "purchasing-power band")):
        if getattr(audience, key):
            out.append({"level": "warning", "code": f"modelled_{key}",
                        "message": f"Filtering on {label} uses modelled attributes "
                                   "(data/processed/priors.json), not survey variables, until microdata access is granted."})
    return out


def coverage(audience: AudienceDefinition, n: int = 200, seed: int = 7) -> dict:
    """What share of the modelled population this audience is, and whether it can carry a claim."""
    method, meta = available_method()
    if method == "microdata":
        frame = _microdata_frame(meta["dataset"], audience)
        total = len(load_processed(meta["dataset"])["rows"])
        share = len(frame) / total if total else 0.0
        return {"method": method, "source_records": len(frame), "population_share": round(share, 4),
                "sufficient": len(frame) >= MIN_SOURCE_RECORDS,
                "warnings": coverage_warnings(audience, len(frame), None)}
    rng_seed = seed * 1000
    hits = 0
    probe = max(n, 500)
    rng = random.Random(rng_seed)
    for _ in range(probe):
        r = _draw_record(rng, audience)
        hits += _plausible(r) and audience.matches(r)
    share = hits / probe
    return {"method": method, "source_records": None, "population_share": round(share, 4),
            "probe_draws": probe, "sufficient": share >= MIN_ACCEPTANCE,
            "warnings": coverage_warnings(audience, None, share)}


# --------------------------------------------------------------------------- calibration check
def applicable_targets(audience: AudienceDefinition) -> set:
    """Which published national targets a filtered audience may still be scored against.

    A filter on a variable the target is conditioned on invalidates that target. Scoring a
    filtered sample against a national mean would push the sample off the thing the user asked
    for, so those targets are dropped rather than quietly applied.
    """
    national_geography = audience.governorate == NATIONAL and audience.area == "mix"
    size_free = audience.hh_size_min == 1 and audience.hh_size_max == 30 and audience.has_children is None
    money_free = not audience.income_quintiles and not audience.asset_proxy
    people_free = not audience.age_bands and not audience.education and not audience.employment
    # internet use correlates with income, age, education and urban residence, so filtering on it
    # selects a non-representative slice and invalidates every national target, not only its own.
    net_free = audience.internet is None
    ok = set()
    if national_geography and size_free and money_free and net_free:
        ok.add("mean_hh_size")
        ok.add("mean_pc_exp")
    if national_geography and money_free and people_free:
        ok.add("food_insecure")
        ok.add("housewives")
        if net_free:
            ok.add("internet")
    return ok


def marginal_check(records, audience: AudienceDefinition | None = None) -> list[dict]:
    """Sample marginals against the published targets the sample was built to match (M2-04).

    `applies` says whether the audience's filters leave the national target meaningful. A row
    with applies=False is shown for context only and is never used to judge the sample.
    """
    n = len(records)
    mean = lambda xs: sum(xs) / len(xs) if xs else 0.0
    women = [r for r in records if r["gender"] == "female"]
    ok = applicable_targets(audience) if audience is not None else {
        "mean_hh_size", "mean_pc_exp", "food_insecure", "internet", "housewives"}
    rows = [
        ("mean_hh_size", "Mean household size", round(mean([r["hh_size"] for r in records]), 2),
         HIECS["mean_hh_size"], "HIECS 2021/22 (national)", "hiecs_2021_22_published"),
        ("food_insecure", "Ran out of food before money (%)",
         round(100 * mean([r["food_insecure"] for r in records])),
         round(AB["ran_out_of_food_2022"] * 100), "Arab Barometer VII (national)", "arab_barometer_vii_egypt_published"),
        ("internet", "Uses internet (%)", round(100 * mean([r["internet"] for r in records])),
         round((1 - AB["no_internet_2025"]) * 100), "Arab Barometer IX 2025 (national)", "arab_barometer_vii_egypt_published"),
        ("mean_pc_exp", "Mean per-capita spending (EGP, 2021/22)",
         round(mean([r["pc_exp_2122"] for r in records])), HIECS["pc_exp_national"],
         "HIECS 2021/22 (national)", "hiecs_2021_22_published"),
        ("housewives", "Women who are housewives (%)",
         round(100 * mean([r["occupation"] == "\u0631\u0628\u0629 \u0645\u0646\u0632\u0644" for r in women])) if women else 0,
         round(AB["women_housewives_2022"] * 100), "Arab Barometer VII (national)", "arab_barometer_vii_egypt_published"),
    ]
    return [{"key": k, "metric": m, "sample": s, "target": t, "source": src, "source_id": sid,
             "applies": k in ok,
             "note": "" if k in ok else "this audience's filters make the national target inapplicable"}
            for k, m, s, t, src, sid in rows]


def weighted_counts(records) -> dict:
    """Weighted vs unweighted counts for the Population Explorer (blueprint 8.5)."""
    w = [r.get("weight", 1.0) for r in records]
    return {"unweighted_n": len(records), "weighted_n": round(sum(w), 1),
            "effective_n": _effective_n(w) if w else 0.0,
            "weights_available": any(abs(x - 1.0) > 1e-9 for x in w),
            "note": "weights come from the survey when microdata is licensed; until then every record counts once"}
