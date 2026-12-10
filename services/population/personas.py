"""Persona agent: builds synthetic Egyptian households for ANY governorate (or all Egypt),
any sample size, with every fact traceable to its source.

Each persona carries `facts`: [{key, label, value, status, source}] so the UI can show
where each attribute came from (published / derived / assumption).
"""
import math
import random
from statistics import NormalDist

from services.population.data_sources import (AB, CATS, GOVS, HIECS, NATIONAL, SIGMA_WITHIN_REGION,
                          inflator, stratum)

ND = NormalDist()

MALE = ["محمد", "أحمد", "محمود", "مصطفى", "إبراهيم", "علي", "حسن", "عمرو", "كريم", "يوسف", "خالد", "طارق", "سعيد", "عبد الرحمن", "شريف", "وليد", "رامي", "هاني", "إسلام", "السيد", "أيمن", "حمدي", "صلاح", "جمال"]
FEMALE = ["فاطمة", "منى", "هبة", "نادية", "سارة", "مروة", "أسماء", "دعاء", "إيمان", "رحاب", "شيماء", "نجلاء", "ياسمين", "هند", "سمر", "عبير", "آية", "نهى", "أمل", "زينب", "رشا", "سعاد", "عزة", "نورا"]
FAMILY = ["الشربيني", "عبد الحميد", "المنشاوي", "البدوي", "الشناوي", "السيد", "عبد العزيز", "الدسوقي", "النجار", "الجمال", "حسانين", "الحلواني", "عطية", "رزق", "شلبي", "عبد الله", "المصري", "الصعيدي", "إسماعيل", "فهمي", "منصور", "سليمان"]

HH_SIZE_DIST = {  # assumption: shape; blended mean close to HIECS 4.02
    "urban": {1: .05, 2: .14, 3: .20, 4: .27, 5: .20, 6: .09, 7: .05},
    "rural": {1: .04, 2: .12, 3: .18, 4: .27, 5: .21, 6: .11, 7: .05, 8: .02},
}
AGE_BANDS = [((20, 29), .22), ((30, 44), .38), ((45, 59), .27), ((60, 72), .13)]  # assumption
FOOD_INSECURE_BY_Q = {1: .86, 2: .78, 3: .69, 4: .58, 5: .49}  # assumption; mean = AB 0.68

NAT_MEAN = HIECS["pc_exp_national"]
NAT_SIGMA = 0.506  # derived from HIECS median/mean household spending
NAT_MU = math.log(NAT_MEAN) - NAT_SIGMA ** 2 / 2


def _pick(rng, dist):
    r, acc = rng.random(), 0.0
    for k, p in dist.items():
        acc += p
        if r <= acc:
            return k
    return list(dist)[-1]


def _quintile(pc):
    z = (math.log(pc) - NAT_MU) / NAT_SIGMA
    return min(5, int(ND.cdf(z) * 5) + 1)


def _fact(key, label, value, status, source):
    return {"key": key, "label": label, "value": value, "status": status, "source": source}


def build_population(n=50, governorate="dakahlia", area="mix", category="food", seed=7, tries=25):
    """Draw `tries` candidate samples and keep the one closest to the published targets
    (calibrated sample selection: small samples are noisy; this keeps n agents representative)."""
    if governorate != NATIONAL and governorate not in GOVS:
        raise ValueError(f"Unknown governorate {governorate}")
    tries = tries if n <= 300 else 3
    best = None
    for t in range(tries):
        cand = _draw(n, governorate, area, category, seed * 1000 + t)
        err = sum(abs(r["sample"] - r["target"]) / r["target"] for r in population_check(cand))
        if best is None or err < best[0]:
            best = (err, cand, t)
    return best[1]


def _draw(n, governorate, area, category, seed):
    rng = random.Random(seed)
    cat = CATS[category]
    infl_food, infl_all, infl_cat = inflator("food"), inflator("overall"), inflator(cat["cpi"])
    keys = list(GOVS)
    weights = [GOVS[k]["population_2017"] for k in keys]
    people = []
    for i in range(n):
        gkey = rng.choices(keys, weights=weights)[0] if governorate == NATIONAL else governorate
        g = GOVS[gkey]
        urban = rng.random() < g["urban_share"] if area == "mix" else area == "urban"
        st = stratum(gkey, urban)
        place = g["capital_ar"] if urban else f"قرية تابعة لمحافظة {g['name_ar']}"
        size = _pick(rng, HH_SIZE_DIST["urban" if urban else "rural"])

        mean_pc = HIECS["pc_exp_by_stratum"][st]
        mu = math.log(mean_pc) - SIGMA_WITHIN_REGION ** 2 / 2
        pc = math.exp(rng.gauss(mu, SIGMA_WITHIN_REGION))
        hh_2122 = pc * size
        q = _quintile(pc)
        food_share = max(.28, min(.52, HIECS["food_share_national"] - 0.05 * math.log(pc / NAT_MEAN)))
        food_now = hh_2122 * food_share * infl_food
        hh_now = hh_2122 * (1 - food_share) * infl_all + food_now
        cat_budget = food_now if category == "food" else hh_2122 * cat["share"] * infl_cat

        female = rng.random() < 0.5
        band = _pick(rng, {b: p for b, p in AGE_BANDS})
        age = rng.randint(*band)
        if size == 1:
            age = rng.randint(55, 72) if rng.random() < .6 else rng.randint(22, 30)
        children = max(0, size - 2) if 25 <= age <= 55 else max(0, size - 3) if age > 55 else max(0, size - 2) // 2

        if female:
            r = rng.random()
            occ = "ربة منزل" if r < AB["women_housewives_2022"] else ("موظفة" if r < AB["women_housewives_2022"] + AB["women_employed_2022"] else ("طالبة" if age < 25 else "بتشتغل من البيت"))
        else:
            if age >= 60:
                occ = "على المعاش"
            elif not urban and rng.random() < .35:
                occ = "مزارع"
            else:
                occ = rng.choice(["موظف حكومة", "موظف قطاع خاص", "صنايعي", "سواق", "عنده محل"]) if age >= 24 else "طالب"
        employed = occ in ("موظفة", "بتشتغل من البيت", "موظف حكومة", "موظف قطاع خاص", "صنايعي", "سواق", "عنده محل", "مزارع")
        employed_woman = female and employed

        food_insecure = rng.random() < FOOD_INSECURE_BY_Q[q] + (0.03 if female else -0.03)
        band_i = next((a for a, (b, _) in enumerate(AGE_BANDS) if b[0] <= age <= b[1]), 3)
        p_net = {0: .90, 1: .76, 2: .55, 3: .30}[band_i] + (.06 if urban else -.04) + (q - 3) * .03
        internet = rng.random() < max(.05, min(.97, p_net))
        online_daily = internet and rng.random() < .87
        news = ("سوشيال ميديا" if rng.random() < (.65 if age < 45 else .35) else "التليفزيون") if internet else "التليفزيون"

        name = f"{rng.choice(FEMALE if female else MALE)} {rng.choice(FAMILY)}"
        facts = [
            _fact("gov", "المحافظة / إقليم المسح", f"{g['name_ar']} - {st.replace('_', ' ')}", "published", f"Census 2017 governorate; HIECS stratum '{st}'"),
            _fact("area", "حضر / ريف", "حضر" if urban else "ريف", "derived" if area == "mix" else "assumption", f"Drawn with {g['name']} urban share {g['urban_share']*100:.1f}% (Census 2017)" if area == "mix" else "Your audience filter"),
            _fact("place", "المنطقة", place, "assumption", "Capital city for urban agents, generic village label for rural agents"),
            _fact("hh", "عدد أفراد الأسرة", size, "assumption", "Distribution shape ours; mean held near HIECS 4.02"),
            _fact("pc", "إنفاق الفرد الشهري (أسعار 2021/22)", f"{pc:,.0f} جنيه", "derived", f"Lognormal around HIECS {st} mean {mean_pc:,} EGP"),
            _fact("q", "شريحة الإنفاق (من 5)", q, "derived", "Position in national HIECS per-capita distribution"),
            _fact("exp", "إنفاق الأسرة الشهري (بأسعار النهارده)", f"{hh_now:,.0f} جنيه", "derived", f"HIECS x CAPMAS CPI (food x{infl_food:.2f}, other x{infl_all:.2f})"),
            _fact("food", "إنفاق الأكل الشهري", f"{food_now:,.0f} جنيه ({food_share*100:.0f}%)", "derived", "Engel curve held at HIECS 39.3% food share"),
            _fact("cat", f"ميزانية {cat['label_ar']} الشهرية", f"{cat_budget:,.0f} جنيه", "assumption" if cat["status"] == "assumption" else "derived", f"{cat['share']*100:.1f}% of spending ({cat['source']}), CPI x{infl_cat:.2f}"),
            _fact("fi", "الأكل خلص قبل ما يبقى فيه فلوس", "أيوه" if food_insecure else "لأ", "derived", "AB VII Egypt 68% (women 71%, men 65%); gradient by quintile assumed"),
            _fact("net", "بيستخدم الإنترنت", ("كل يوم" if online_daily else "أحياناً") if internet else "لأ", "derived", "AB 2025: 32% offline; age/urban gradient assumed"),
            _fact("news", "مصدر الأخبار الأساسي", news, "derived", "AB 2025: TV 45%, social 43%"),
            _fact("occ", "الشغل", occ, "derived" if female else "assumption", "AB VII women: 72% housewives, 15% employed" if female else "Assumed mix"),
            _fact("age", "السن", age, "assumption", "Adult household shopper age bands"),
            _fact("kids", "عدد الأطفال (تقديري)", children, "assumption", "Derived from household size and age"),
        ]
        people.append({
            "id": f"A-{i+1:03d}", "name": name, "gender": "female" if female else "male", "age": age,
            "gov": gkey, "gov_name": g["name"], "stratum": st, "urban": urban, "place": place,
            "hh_size": size, "children": children, "pc_exp_2122": round(pc), "hh_exp_now": round(hh_now),
            "food_now": round(food_now), "cat_budget": round(cat_budget), "food_share": round(food_share, 3),
            "quintile": q, "food_insecure": food_insecure, "internet": internet, "online_daily": online_daily,
            "news": news, "occupation": occ, "employed": employed, "employed_woman": employed_woman, "facts": facts,
        })
    _add_graph(people, rng)
    return people


def _add_graph(people, rng, k=6):
    """Small social network: ties weighted toward same governorate/area, similar age and income."""
    for p in people:
        p["friends"] = set()
    for p in people:
        others = [o for o in people if o is not p]
        w = [1 + 2.0 * (o["gov"] == p["gov"]) + 2.0 * (o["urban"] == p["urban"]) + 1.5 * (abs(o["age"] - p["age"]) < 10) + 1.0 * (abs(o["quintile"] - p["quintile"]) <= 1) for o in others]
        while len(p["friends"]) < k // 2 and others:
            o = rng.choices(others, weights=w)[0]
            p["friends"].add(o["id"])
            o["friends"].add(p["id"])
    for p in people:
        p["friends"] = sorted(p["friends"])


def population_check(people):
    """Sample marginals vs the published (national) targets they were built to match."""
    n = len(people)
    mean = lambda xs: sum(xs) / len(xs)
    women = [p for p in people if p["gender"] == "female"]
    return [
        {"metric": "Mean household size", "sample": round(mean([p["hh_size"] for p in people]), 2), "target": HIECS["mean_hh_size"], "source": "HIECS 2021/22 (national)"},
        {"metric": "Ran out of food before money (%)", "sample": round(100 * sum(p["food_insecure"] for p in people) / n), "target": 68, "source": "Arab Barometer VII (national)"},
        {"metric": "Uses internet (%)", "sample": round(100 * sum(p["internet"] for p in people) / n), "target": 68, "source": "Arab Barometer IX 2025 (national)"},
        {"metric": "Food share of spending (%)", "sample": round(100 * mean([p["food_share"] for p in people]), 1), "target": 39.3, "source": "HIECS 2021/22 (national)"},
        {"metric": "Women who are housewives (%)", "sample": round(100 * sum(p["occupation"] == "ربة منزل" for p in women) / max(1, len(women))), "target": 72, "source": "Arab Barometer VII (national)"},
    ]
