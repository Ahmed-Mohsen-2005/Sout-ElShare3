"""Population preview, saved audiences and audience comparison (task M2-08; blueprint 7.2, 8.5, 15.1).

This is what the Population Explorer reads: who is in the sample, how the attributes are
distributed, weighted against unweighted counts, which sources and vintages the numbers rest on,
a few example personas with their provenance, and the warnings that apply.

Nothing here invents a number. Every distribution is counted off the drawn sample, and every
sample says which method drew it.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from services.population import cpi, registry, sampling
from services.population.data_sources import CATS, GOVS, NATIONAL
from services.population.personas import build_audience, provenance_summary
from services.population.sampling import EDUCATION, AudienceDefinition

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.environ.get("SES_DB", ROOT / "runs.sqlite"))

PREVIEW_PERSONAS = 6
DEFAULT_PREVIEW_N = 200


def _db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists audiences (
                   id integer primary key, created real, name text, definition text, notes text)""")
    return c


# --------------------------------------------------------------------------- distributions
def _dist(people, key, labeller=None, order=None):
    """One distribution: unweighted count, weighted count and share per bucket."""
    buckets = {}
    for p in people:
        k = key(p)
        b = buckets.setdefault(k, {"key": k, "n": 0, "weighted_n": 0.0})
        b["n"] += 1
        b["weighted_n"] += p.get("weight", 1.0)
    n = len(people) or 1
    wn = sum(p.get("weight", 1.0) for p in people) or 1
    rows = list(buckets.values())
    for b in rows:
        b["label"] = labeller(b["key"]) if labeller else str(b["key"])
        b["share"] = round(b["n"] / n, 4)
        b["weighted_share"] = round(b["weighted_n"] / wn, 4)
        b["weighted_n"] = round(b["weighted_n"], 1)
    if order:
        rows.sort(key=lambda b: order.index(b["key"]) if b["key"] in order else len(order))
    else:
        rows.sort(key=lambda b: -b["n"])
    return rows


def _hh_bucket(size):
    return "1-2" if size <= 2 else "3-4" if size <= 4 else "5-6" if size <= 6 else "7+"


def distributions(people) -> dict:
    """Every breakdown the Population Explorer shows (blueprint 8.5)."""
    return {
        "Governorate": _dist(people, lambda p: p["gov_name"]),
        "Area": _dist(people, lambda p: "Urban" if p["urban"] else "Rural", order=["Urban", "Rural"]),
        "HIECS stratum": _dist(people, lambda p: p["stratum"].replace("_", " ")),
        "Age band": _dist(people, lambda p: p["age_band"], order=["20-29", "30-44", "45-59", "60+"]),
        "Gender": _dist(people, lambda p: "Women" if p["gender"] == "female" else "Men"),
        "Education": _dist(people, lambda p: p["education"], labeller=lambda k: EDUCATION[k]["label"],
                           order=["none", "basic", "secondary", "tertiary"]),
        "Employment": _dist(people, lambda p: p["employment_status"]),
        "Expenditure quintile": _dist(people, lambda p: p["quintile"],
                                      labeller=lambda q: f"Q{q}" + (" (poorest)" if q == 1 else " (richest)" if q == 5 else ""),
                                      order=[1, 2, 3, 4, 5]),
        "Purchasing power": _dist(people, lambda p: p["asset_band"], order=["low", "middle", "high"]),
        "Household size": _dist(people, lambda p: _hh_bucket(p["hh_size"]), order=["1-2", "3-4", "5-6", "7+"]),
        "Children at home": _dist(people, lambda p: "With children" if p["children"] else "No children"),
        "Internet": _dist(people, lambda p: "Uses internet" if p["internet"] else "Offline"),
        "Food insecurity": _dist(people, lambda p: "Ran out of food" if p["food_insecure"] else "Did not"),
    }


def composition(people) -> dict:
    """Headline numbers, each one counted off the sample."""
    n = len(people) or 1
    mean = lambda f: round(sum(f(p) for p in people) / n, 2)
    return {
        "n": len(people),
        "mean_household_size": mean(lambda p: p["hh_size"]),
        "mean_age": mean(lambda p: p["age"]),
        "urban_share": round(sum(p["urban"] for p in people) / n, 3),
        "women_share": round(sum(p["gender"] == "female" for p in people) / n, 3),
        "mean_pc_exp_2122": round(sum(p["pc_exp_2122"] for p in people) / n),
        "median_pc_exp_2122": sorted(p["pc_exp_2122"] for p in people)[len(people) // 2] if people else 0,
        "mean_hh_exp_now": round(sum(p["hh_exp_now"] for p in people) / n),
        "mean_category_budget_now": round(sum(p["cat_budget"] for p in people) / n),
        "food_insecure_share": round(sum(p["food_insecure"] for p in people) / n, 3),
        "internet_share": round(sum(p["internet"] for p in people) / n, 3),
        "governorates_covered": len({p["gov"] for p in people}),
        "status": "derived",
        "method": "counted off the drawn sample; money fields in the stated price vintage",
    }


def vintage(sources_used) -> list:
    """Source and vintage line the Explorer prints under every chart (blueprint 8.5)."""
    return [{"id": s["id"], "name": s["name"], "wave": s["wave"], "publisher": s["publisher"],
             "url": s["url"], "limitations": s["limitations"]}
            for s in registry.sources_used(sources_used)]


def persona_preview(people, k=PREVIEW_PERSONAS) -> list:
    """A few personas with their provenance badges, for the preview panel."""
    step = max(1, len(people) // k)
    out = []
    for p in people[::step][:k]:
        out.append({
            "id": p["id"], "name": p["name"], "age": p["age"], "gender": p["gender"],
            "place": p["place"], "gov_name": p["gov_name"], "hh_size": p["hh_size"],
            "children": p["children"], "education": p["education_label"], "occupation": p["occupation"],
            "quintile": p["quintile"], "hh_exp_now": p["hh_exp_now"], "cat_budget": p["cat_budget"],
            "internet": p["internet"], "food_insecure": p["food_insecure"],
            "money": cpi.persona_money(p),
            "tone": p["tone"], "state": p["state"],
            "facts": p["facts"],
            "label": "simulated persona, not a real person",
        })
    return out


# --------------------------------------------------------------------------- preview
def preview(audience, n: int = DEFAULT_PREVIEW_N, seed: int = 7, personas: int = PREVIEW_PERSONAS) -> dict:
    """Everything the Population Explorer needs for one audience definition."""
    aud = audience if isinstance(audience, AudienceDefinition) else AudienceDefinition.from_dict(audience)
    people, meta = build_audience(aud, n=n, seed=seed)
    cov = sampling.coverage(aud, seed=seed)
    return {
        "audience": aud.to_dict(),
        "active_filters": aud.active_filters(),
        "n": len(people),
        "seed": seed,
        "method": meta["method"],
        "method_meta": meta["method_meta"],
        "selection": meta.get("selection"),
        "counts": meta["counts"],
        "coverage": {k: cov[k] for k in ("method", "source_records", "population_share", "sufficient")},
        "composition": composition(people),
        "distributions": distributions(people),
        "marginal_check": sampling.marginal_check(people, aud),
        "provenance": provenance_summary(people),
        "personas": persona_preview(people, personas),
        "sources": vintage(meta["sources"]),
        "warnings": meta["warnings"] + ([] if cov["sufficient"] else [
            {"level": "warning", "code": "low_coverage",
             "message": "This audience is a small share of the modelled population; treat its numbers as indicative."}]),
        "labels": {
            "simulated": "Every persona here is simulated. None of them is a real person, and none of "
                         "these answers is a survey response.",
            "method": "calibrated aggregate fallback: joint distributions are modelled, not observed"
                      if meta["method"] == "calibrated_aggregate" else
                      "whole records drawn from licensed microdata with survey weights",
        },
    }


def compare(audience_a, audience_b, n: int = DEFAULT_PREVIEW_N, seed: int = 7) -> dict:
    """Two audience definitions side by side (blueprint 7.2 'compare two audience definitions')."""
    a, b = preview(audience_a, n=n, seed=seed), preview(audience_b, n=n, seed=seed)
    diffs = []
    for key, av in a["composition"].items():
        bv = b["composition"].get(key)
        if isinstance(av, (int, float)) and isinstance(bv, (int, float)):
            diffs.append({"metric": key, "a": av, "b": bv, "difference": round(bv - av, 3)})
    dist_diffs = {}
    for name, rows_a in a["distributions"].items():
        rows_b = {r["key"]: r for r in b["distributions"][name]}
        dist_diffs[name] = [{
            "label": r["label"], "a_share": r["share"],
            "b_share": rows_b.get(r["key"], {}).get("share", 0.0),
            "difference": round(rows_b.get(r["key"], {}).get("share", 0.0) - r["share"], 4),
        } for r in rows_a]
    return {
        "a": a, "b": b, "composition_differences": diffs, "distribution_differences": dist_diffs,
        "note": "Both samples use the same seed and the same method, so a difference comes from the "
                "audience definition, not from sampling noise (blueprint 10.3).",
    }


# --------------------------------------------------------------------------- saved audiences
def save(name: str, audience, notes: str = "") -> dict:
    aud = audience if isinstance(audience, AudienceDefinition) else AudienceDefinition.from_dict(audience)
    if not name.strip():
        raise ValueError("a saved audience needs a name")
    d = aud.to_dict()
    d["name"] = name.strip()
    with _db() as c:
        cur = c.execute("insert into audiences (created, name, definition, notes) values (?,?,?,?)",
                        (time.time(), d["name"], json.dumps(d, ensure_ascii=False), notes))
        return {"id": cur.lastrowid, "name": d["name"], "definition": d, "notes": notes}


def saved() -> list:
    with _db() as c:
        return [{"id": i, "created": t, "name": nm, "definition": json.loads(df), "notes": nt}
                for i, t, nm, df, nt in
                c.execute("select id, created, name, definition, notes from audiences order by id desc limit 50")]


def get(audience_id: int) -> dict | None:
    with _db() as c:
        row = c.execute("select id, created, name, definition, notes from audiences where id=?",
                        (audience_id,)).fetchone()
    if not row:
        return None
    return {"id": row[0], "created": row[1], "name": row[2], "definition": json.loads(row[3]), "notes": row[4]}


def delete(audience_id: int) -> bool:
    with _db() as c:
        return c.execute("delete from audiences where id=?", (audience_id,)).rowcount > 0


# --------------------------------------------------------------------------- options for the UI
def filter_options() -> dict:
    """Which filters the UI may offer, and which of them rest on modelled attributes."""
    return {
        "governorates": [{"key": NATIONAL, "name": "All Egypt (population-weighted)", "name_ar": "كل مصر",
                          "source": "published"}]
                        + [{"key": k, "name": v["name"], "name_ar": v["name_ar"], "source": "published"}
                           for k, v in sorted(GOVS.items(), key=lambda kv: kv[1]["name"])],
        "areas": [{"key": "mix", "label": "Urban and rural (census proportions)"},
                  {"key": "urban", "label": "Urban only"}, {"key": "rural", "label": "Rural only"}],
        "age_bands": [{"key": b, "label": b, "source": "assumption"} for b in sampling.AGE_BAND_KEYS],
        "education": [{"key": k, "label": v["label"], "label_ar": v["label_ar"], "source": "assumption"}
                      for k, v in EDUCATION.items()],
        "employment": [{"key": k, "label": lbl, "source": "assumption"} for k, lbl in
                       (("employed", "Employed"), ("not_employed", "Not employed"),
                        ("student", "Student"), ("retired", "Retired"))],
        "income_quintiles": [{"key": q, "label": f"Q{q}" + (" (poorest)" if q == 1 else " (richest)" if q == 5 else ""),
                              "source": "derived"} for q in range(1, 6)],
        "asset_proxy": [{"key": b["key"], "label": b["label"], "label_ar": b["label_ar"], "source": "assumption"}
                        for b in sampling.PRIORS["asset_proxy"]["bands"]],
        "categories": [{"key": k, "label": v["label"], "label_ar": v["label_ar"], "source": v["status"]}
                       for k, v in CATS.items()],
        "note": "Filters marked source=assumption use modelled attributes until microdata access is "
                "granted (docs/data-governance/data-access.md).",
    }
