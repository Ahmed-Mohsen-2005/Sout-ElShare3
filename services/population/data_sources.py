"""Loads every number the engine uses from data/processed/*.json and reports, per run,
exactly which facts were used and where they came from.

status:
  "published"  - copied from a published table (source given)
  "derived"    - computed by us from published numbers (method given)
  "assumption" - our modelling choice, NOT from data; to be replaced by microdata
To update the data (new HIECS wave, new CPI month), edit the JSON files; no code change needed.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "processed"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


GOV = _load("governorates.json")
GOVS = GOV["governorates"]
HIECS = _load("hiecs.json")
CPI = _load("cpi.json")
AB = _load("arab_barometer.json")
CATS = _load("categories.json")["categories"]
PRIORS = _load("priors.json")  # modelling choices, not data; every block carries _status and _method

# derived: HIECS median/mean household spending 5733/6517 -> sigma 0.506 including between-region spread
SIGMA_WITHIN_REGION = PRIORS["spending_spread"]["within_stratum_sigma"]
NATIONAL = "egypt"


def inflator(cpi_group="overall"):
    """FY2021/22 -> latest FY index, carried forward with the latest annual inflation. derived."""
    base, latest = CPI["index"][cpi_group]
    drift = (1 + CPI["latest_yoy"]) ** (CPI["months_after_latest_fy_mid"] / 12)
    return latest / base * drift


def stratum(gov_key, urban):
    region = GOVS[gov_key]["hiecs_region"]
    if region in ("metropolitan", "frontier"):
        return region
    return f"{region}_{'urban' if urban else 'rural'}"


def governorate_options():
    opts = [{"key": NATIONAL, "name": "All Egypt (population-weighted)", "name_ar": "كل مصر"}]
    opts += [{"key": k, "name": v["name"], "name_ar": v["name_ar"]} for k, v in sorted(GOVS.items(), key=lambda kv: kv[1]["name"])]
    return opts


def category_options():
    return [{"key": k, "label": v["label"], "label_ar": v["label_ar"]} for k, v in CATS.items()]


def run_data(governorate, area, category, people):
    """The data actually used for THIS run, with provenance (shown on the Data tab)."""
    h, gsrc, hsrc, csrc, asrc = HIECS, GOV["_source"], HIECS["_source"], CPI["_source"], AB["_source"]
    rows = []

    def add(fact, value, status, src):
        rows.append({"fact": fact, "value": value, "status": status, "source": src["name"], "url": src.get("url", "")})

    govs = sorted({p["gov"] for p in people})
    if governorate == NATIONAL:
        add("Governorates sampled", f"{len(govs)} of 27, weighted by Census 2017 population", "published", gsrc)
    else:
        g = GOVS[governorate]
        add(f"{g['name']} population (Census 2017)", f"{g['population_2017']:,}", "published", gsrc)
        add(f"{g['name']} urban share (Census 2017)", f"{g['urban_share']*100:.1f}%", "published", gsrc)
        add(f"{g['name']} HIECS region", g["hiecs_region"], "published", gsrc)
    add("Audience filter", {"mix": "urban + rural in census proportions", "urban": "urban only", "rural": "rural only"}[area], "assumption", {"name": "Your audience choice"})
    for s in sorted({p["stratum"] for p in people}):
        add(f"Per-capita monthly spending, {s.replace('_', ' ')} (2021/22)", f"{h['pc_exp_by_stratum'][s]:,} EGP", "published", hsrc)
    add("Mean household size", h["mean_hh_size"], "published", hsrc)
    add("Food share of household spending", "39.3% national (37.9% metro to 42.2% frontier)", "published", hsrc)
    add("Spending spread inside a region (lognormal sigma)", SIGMA_WITHIN_REGION, "derived", hsrc)
    c = CATS[category]
    add(f"Share of household budget: {c['label']}", f"{c['share']*100:.1f}%", c["status"], {"name": c["source"]})
    add(f"Price inflator 2021/22 to now: {c['label']}", f"x{inflator(c['cpi']):.2f}", "derived", csrc)
    add("Price inflator 2021/22 to now: overall", f"x{inflator('overall'):.2f}", "derived", csrc)
    add("Ran out of food before having money for more (2022)", "68% (women 71%, men 65%)", "published", asrc)
    add("Women who are housewives / employed (2022)", "72% / 15%", "published", asrc)
    add("Do not use the internet", "43% in 2022, 32% in 2025", "published", asrc)
    add("Main news source TV / social media (2025)", "45% / 43%", "published", asrc)
    add("Household size shape, age bands, food-insecurity and internet gradients", "means held to the published targets above", "assumption", {"name": "Our modelling choices until microdata is loaded"})
    return rows
