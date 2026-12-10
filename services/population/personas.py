"""Persona agent: builds synthetic Egyptian households for ANY governorate (or all Egypt),
any sample size, with every fact traceable to its source.

Each persona carries `facts`: [{key, label, value, status, source}] so the UI can show
where each attribute came from (published / derived / assumption).
"""
import math
import random
from statistics import NormalDist

from services.population import attitudes as attitudes_model
from services.population import sampling
from services.population.data_sources import (AB, CATS, GOVS, HIECS, NATIONAL, PRIORS,
                                              SIGMA_WITHIN_REGION, inflator, stratum)
from services.population.sampling import EDUCATION, AudienceDefinition, age_band, asset_band

ND = NormalDist()

# Synthetic name pools. A name is generated, carries no information and is drawn
# independently of every modelled attribute. The pools mix Muslim-coded and Coptic-coded
# names so the simulated population is not uniformly one community (bias audit B-03); the
# mix is cosmetic. No religion is inferred, stored or displayed for any agent, and the
# proportions here are not a statistic about Egypt and must never be read as one.
MALE = ["محمد", "أحمد", "محمود", "مصطفى", "إبراهيم", "علي", "حسن", "عمرو", "كريم", "يوسف", "خالد", "طارق", "سعيد", "عبد الرحمن", "شريف", "وليد", "رامي", "هاني", "إسلام", "السيد", "أيمن", "حمدي", "صلاح", "جمال", "مينا", "بيشوي", "كيرلس", "جرجس", "مرقس", "بولا"]
FEMALE = ["فاطمة", "منى", "هبة", "نادية", "سارة", "مروة", "أسماء", "دعاء", "إيمان", "رحاب", "شيماء", "نجلاء", "ياسمين", "هند", "سمر", "عبير", "آية", "نهى", "أمل", "زينب", "رشا", "سعاد", "عزة", "نورا", "مريم", "مارينا", "دميانة", "فيبي", "يوستينا", "إيريني"]
FAMILY = ["الشربيني", "عبد الحميد", "المنشاوي", "البدوي", "الشناوي", "السيد", "عبد العزيز", "الدسوقي", "النجار", "الجمال", "حسانين", "الحلواني", "عطية", "رزق", "شلبي", "عبد الله", "المصري", "الصعيدي", "إسماعيل", "فهمي", "منصور", "سليمان", "غطاس", "بشاي", "عبد المسيح", "فانوس", "تادرس", "زكري"]

NAT_MEAN = HIECS["pc_exp_national"]
NAT_SIGMA = PRIORS["spending_spread"]["national_sigma"]  # derived from HIECS median/mean household spending
NAT_MU = math.log(NAT_MEAN) - NAT_SIGMA ** 2 / 2


# How a field reached the persona (blueprint 7.2: observed, derived and generated must stay apart).
LAYER_BY_STATUS = {"published": "observed", "derived": "derived", "assumption": "modelled"}
CONFIDENCE_BY_STATUS = {"published": "high", "derived": "medium", "assumption": "low"}


def _fact(key, label, value, status, source, layer=None, confidence=None, missing=False):
    """One persona field with its provenance.

    status     published | derived | assumption   (where the number comes from)
    layer      observed | derived | modelled | generated   (how it reached the persona; `generated`
               means wording a model wrote, which may never be read as evidence)
    confidence high | medium | low
    missing    True when the source has no value for this field and we are saying so
    """
    return {"key": key, "label": label, "value": value, "status": status, "source": source,
            "layer": layer or LAYER_BY_STATUS[status],
            "confidence": confidence or CONFIDENCE_BY_STATUS[status],
            "missing": missing}


def assert_no_sensitive_attributes(persona):
    """Blueprint 7.2: never infer a sensitive personal attribute from a weak proxy.

    The engine does not produce these fields at all. This is the gate that keeps it that way.
    """
    bad = sorted(set(persona) & attitudes_model.SENSITIVE)
    bad += sorted({f["key"] for f in persona.get("facts", [])} & attitudes_model.SENSITIVE)
    if bad:
        raise ValueError(
            f"persona {persona.get('id')} carries sensitive attributes inferred from weak proxies: {bad}. "
            "See data/processed/priors.json -> sensitive_attributes_never_inferred.")
    return True


def provenance_summary(people):
    """Field-level provenance roll-up for the Population Explorer and the Trust Center."""
    counts, by_field = {}, {}
    for p in people:
        for f in p["facts"]:
            counts[f["layer"]] = counts.get(f["layer"], 0) + 1
            row = by_field.setdefault(f["key"], {"label": f["label"], "status": f["status"],
                                                 "layer": f["layer"], "confidence": f["confidence"],
                                                 "source": f["source"], "missing": 0, "n": 0})
            row["n"] += 1
            row["missing"] += bool(f["missing"])
    total = sum(counts.values()) or 1
    return {
        "fields": sorted(by_field.values(), key=lambda r: (r["layer"], r["label"])),
        "layer_counts": counts,
        "layer_shares": {k: round(v / total, 3) for k, v in counts.items()},
        "rule": "every persona field carries a status, a layer and a confidence; generated wording is "
                "never presented as evidence",
    }


def build_population(n=50, governorate="dakahlia", area="mix", category="food", seed=7, tries=25,
                     audience=None):
    """Build `n` personas for an audience.

    The draw itself lives in `services.population.sampling` (task M2-04): whole records are drawn
    so their attributes stay jointly consistent, audience filters are applied there, and the
    method used (microdata or the labelled calibrated-aggregate fallback) is reported back.
    This function turns a drawn record into a persona: money in today's prices, a synthetic name,
    and a `facts` list carrying provenance for every field.
    """
    aud = audience if isinstance(audience, AudienceDefinition) else AudienceDefinition.from_dict(
        {**(audience or {}), "governorate": governorate, "area": area, "category": category})
    drawn = sampling.draw(aud, n, seed=seed, tries=tries)
    people = _personas_from(drawn["records"], category, seed)
    _add_graph(people, random.Random(seed))
    for p in people:
        p["sampling_method"] = drawn["method"]
    people_meta = {k: drawn[k] for k in ("method", "method_meta", "frame", "warnings", "sources", "seed") if k in drawn}
    people_meta["selection"] = drawn.get("selection")
    people_meta["audience"] = aud.to_dict()
    people_meta["counts"] = sampling.weighted_counts(drawn["records"])
    # personas stay JSON-light; the run-level sampling metadata is returned by build_audience()
    build_population.last_meta = people_meta
    return people


def build_audience(audience, n=50, seed=7, tries=25):
    """Same draw, but returns (personas, metadata) instead of stashing the metadata."""
    aud = audience if isinstance(audience, AudienceDefinition) else AudienceDefinition.from_dict(audience)
    people = build_population(n=n, governorate=aud.governorate, area=aud.area, category=aud.category,
                              seed=seed, tries=tries, audience=aud)
    return people, build_population.last_meta


def _personas_from(records, category, seed):
    rng = random.Random(seed * 31 + 11)
    cat = CATS[category]
    infl_food, infl_all, infl_cat = inflator("food"), inflator("overall"), inflator(cat["cpi"])
    people = []
    for i, r in enumerate(records):
        g = GOVS[r["gov"]] if r["gov"] in GOVS else {"name": r["gov"], "name_ar": r["gov"], "capital_ar": r["gov"], "urban_share": 0.5}
        place = g["capital_ar"] if r["urban"] else f"قرية تابعة لمحافظة {g['name_ar']}"
        pc, size, q = r["pc_exp_2122"], r["hh_size"], r["quintile"]
        hh_2122 = pc * size
        food_share = max(.28, min(.52, HIECS["food_share_national"] - 0.05 * math.log(pc / NAT_MEAN)))
        food_now = hh_2122 * food_share * infl_food
        hh_now = hh_2122 * (1 - food_share) * infl_all + food_now
        cat_budget = food_now if category == "food" else hh_2122 * cat["share"] * infl_cat
        female = r["gender"] == "female"
        name = f"{rng.choice(FEMALE if female else MALE)} {rng.choice(FAMILY)}"
        edu = EDUCATION[r["education"]]

        facts = [
            _fact("gov", "المحافظة / إقليم المسح", f"{g['name_ar']} - {r['stratum'].replace('_', ' ')}", "published",
                  f"Census 2017 governorate; HIECS stratum '{r['stratum']}'"),
            _fact("area", "حضر / ريف", "حضر" if r["urban"] else "ريف", "derived",
                  f"Drawn with {g['name']} urban share {g['urban_share']*100:.1f}% (Census 2017)"),
            _fact("place", "المنطقة", place, "assumption", "Capital city for urban agents, generic village label for rural agents"),
            _fact("hh", "عدد أفراد الأسرة", size, "assumption", "Distribution shape ours (priors.json); mean held near HIECS 4.02"),
            _fact("pc", "إنفاق الفرد الشهري (أسعار 2021/22)", f"{pc:,.0f} جنيه", "derived",
                  f"Lognormal around HIECS {r['stratum']} mean {HIECS['pc_exp_by_stratum'][r['stratum']]:,} EGP"),
            _fact("q", "شريحة الإنفاق (من 5)", q, "derived", "Position in national HIECS per-capita distribution"),
            _fact("exp", "إنفاق الأسرة الشهري (بأسعار النهارده)", f"{hh_now:,.0f} جنيه", "derived",
                  f"HIECS x CAPMAS CPI (food x{infl_food:.2f}, other x{infl_all:.2f})"),
            _fact("exp_2122", "إنفاق الأسرة الشهري (أسعار 2021/22)", f"{hh_2122:,.0f} جنيه", "derived",
                  "HIECS 2021/22 prices, kept next to the adjusted value (blueprint 11.4)"),
            _fact("food", "إنفاق الأكل الشهري", f"{food_now:,.0f} جنيه ({food_share*100:.0f}%)", "derived",
                  "Engel curve held at HIECS 39.3% food share"),
            _fact("cat", f"ميزانية {cat['label_ar']} الشهرية", f"{cat_budget:,.0f} جنيه",
                  "assumption" if cat["status"] == "assumption" else "derived",
                  f"{cat['share']*100:.1f}% of spending ({cat['source']}), CPI x{infl_cat:.2f}"),
            _fact("fi", "الأكل خلص قبل ما يبقى فيه فلوس", "أيوه" if r["food_insecure"] else "لأ", "derived",
                  "AB VII Egypt 68% (women 71%, men 65%); gradient by quintile assumed"),
            _fact("net", "بيستخدم الإنترنت", ("كل يوم" if r["online_daily"] else "أحياناً") if r["internet"] else "لأ", "derived",
                  "AB 2025: 32% offline; age/urban/education gradient assumed"),
            _fact("news", "مصدر الأخبار الأساسي", r["news"], "derived", "AB 2025: TV 45%, social 43%"),
            _fact("occ", "الشغل", r["occupation"], "derived" if female else "assumption",
                  "AB VII women: 72% housewives, 15% employed" if female else "Assumed occupation mix (priors.json)"),
            _fact("edu", "التعليم", edu["label_ar"], "assumption",
                  "Modelled from priors.json; replace with the HIECS/AB education variable once microdata is licensed"),
            _fact("age", "السن", r["age"], "assumption", "Adult household shopper age bands (priors.json)"),
            _fact("kids", "عدد الأطفال (تقديري)", r["children"], "assumption", "Derived from household size and age"),
        ]
        pid = f"A-{i+1:03d}"
        facts += [
            _fact("name", "الاسم", name, "assumption", "Synthetic name drawn from a fixed list; never a real respondent",
                  layer="generated", confidence="low"),
            _fact("tone", "اللهجة والأسلوب", "", "assumption", "Set from age, education and stratum; shapes wording only",
                  layer="generated", confidence="low"),
            _fact("brand_history", "تجربة سابقة مع البراند", "", "assumption",
                  "Not available: no source tells us this household's brand history", layer="modelled",
                  confidence="low", missing=True),
        ]
        people.append({
            "id": pid, "name": name, "gender": r["gender"], "age": r["age"], "age_band": r["age_band"],
            "gov": r["gov"], "gov_name": r["gov_name"], "stratum": r["stratum"], "urban": r["urban"], "place": place,
            "hh_size": size, "children": r["children"], "pc_exp_2122": round(pc), "hh_exp_2122": round(hh_2122),
            "hh_exp_now": round(hh_now), "food_now": round(food_now), "cat_budget": round(cat_budget),
            "food_share": round(food_share, 3), "quintile": q, "asset_band": r["asset_band"],
            "education": r["education"], "education_label": edu["label"], "education_label_ar": edu["label_ar"],
            "food_insecure": r["food_insecure"], "internet": r["internet"], "online_daily": r["online_daily"],
            "news": r["news"], "occupation": r["occupation"], "employment_status": r["employment_status"],
            "employed": r["employed"], "employed_woman": r["employed_woman"],
            "weight": r.get("weight", 1.0),
            # No pointer back to the source file ever reaches a persona. The positional row id the
            # ingestion pipeline assigns is synthetic, but it is still an index into a licensed
            # microdata file: anyone holding that file could link a persona to a household
            # (data-safety checklist DS-04). Only the fact that a record was drawn survives.
            "from_microdata": r.get("source") == "microdata", "facts": facts,
        })
        person = people[-1]
        person["attitudes"] = {k: {"p": v["probability"], "answer": v["answer"], "status": v["status"]}
                               for k, v in attitudes_model.attitudes(person, seed=seed).items()}
        person["state"] = {k: v["value"] for k, v in attitudes_model.consumer_state(person, seed=seed).items()}
        person["tone"] = attitudes_model.tone(person)
        for f in person["facts"]:
            if f["key"] == "tone":
                f["value"] = f"{person['tone']['dialect_note']} / {person['tone']['formality']}"
        assert_no_sensitive_attributes(person)
    return people


def _add_graph(people, rng, k=6):
    """Small social network: ties weighted toward same governorate/area, similar age and income."""
    for p in people:
        p["friends"] = set()
    for p in people:
        others = [o for o in people if o is not p]
        w = [1 + 2.0 * (o["gov"] == p["gov"]) + 2.0 * (o["urban"] == p["urban"]) + 1.5 * (abs(o["age"] - p["age"]) < 10) + 1.0 * (abs(o["quintile"] - p["quintile"]) <= 1) for o in others]
        # A population smaller than k//2 + 1 cannot give everyone that many distinct ties, and
        # asking for more spins forever (build_population(n=3) used to hang here).
        want = min(k // 2, len(others))
        while len(p["friends"]) < want:
            o = rng.choices(others, weights=w)[0]
            p["friends"].add(o["id"])
            o["friends"].add(p["id"])
    for p in people:
        p["friends"] = sorted(p["friends"])


def population_check(people, audience=None):
    """Sample marginals vs the published targets they were built to match (see sampling.marginal_check)."""
    return sampling.marginal_check(people, audience)
