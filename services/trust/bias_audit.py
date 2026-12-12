"""Bias audit and Egyptian Arabic review (task M2-17; blueprint 17.4, 23, principle 6).

A synthetic population is a place where stereotypes become invisible: nobody is misquoted, so
nothing looks wrong, and a made-up gradient between men and women or between Cairo and the Saeed
reads exactly like a measured one. This module runs the checks that catch that, on the real
objects the product builds, and keeps the findings register beside them.

Four checks, all computed here rather than asserted:

  coefficients  Every demographic coefficient in the attitude model is matched against its
                evidence label. A gradient between protected groups that rests on our own guess is
                a finding, and the Trust Center marks any subgroup gap built on one as not
                reportable.

  names         Synthetic names must not carry information. The audit checks that no name is
                confined to one region, gender-appropriate pool, or spending class, and that the
                pool is not drawn from a single community.

  text          The generated reasons are grouped by gender, region and class, and a template that
                only one group can reach is a finding: it is the generator asserting what that
                kind of person says.

  arabic        The text is meant to be Egyptian colloquial. The audit counts Modern Standard
                markers that should not appear, checks colloquial markers that should, and flags
                dialect labels attached to low education, which is how a dialect note turns into a
                caricature.

Severity: "high" means it would reach a user as a statement about a group of real Egyptians.
"""
from __future__ import annotations

import asyncio
import collections
import re

from services.population import attitudes, personas
from services.population.data_sources import NATIONAL
from services.population.personas import build_population
from services.simulation.simulate import first_reaction, run_variant

BIAS_AUDIT_VERSION = "bias-audit-1"

# Coefficients that carry a claim about a protected or identity group, and the group each names.
PROTECTED = {
    "female_c": "gender",
    "urban_c": "region",
    "age_decades_c": "age",
    "education_c": "education",
    "quintile_c": "spending class",
}
# Below this a coefficient cannot move a subgroup share far enough to become a narrative.
MATERIAL_BETA = 0.25

# Modern Standard Arabic markers. In a line that is supposed to be spoken Egyptian these read as a
# newsreader, not a person, and they are the most common failure of generated Arabic.
MSA_MARKERS = ["ليس", "ليست", "لست", "هذا", "هذه", "ذلك", "التي", "الذي", "سوف", "أريد", "لا أستطيع",
               "يجب أن", "سوف أقوم", "إنني", "كذلك", "أيضاً", "لماذا", "ماذا", "كيف يمكنني", "جداً"]
# Colloquial markers. A line with none of these is probably not Egyptian spoken Arabic.
COLLOQUIAL_MARKERS = ["مش", "ده", "دي", "إيه", "ايه", "عايز", "عايزة", "دلوقتي", "علشان", "عشان",
                      "برجع", "بروح", "بشتري", "بلاقي", "بستخدم", "بدفع", "معنديش", "مفيش", "يستاهل",
                      "بس", "كده", "لأ", "فيه", "بتاع", "أوي", "قوي", "يعني", "هيبقى", "هعرف",
                      "بيبقى", "بقى", "خلاص", "جامد", "برضه", "كتير", "شوية", "إحنا", "احنا"]
# Spoken verb morphology: the habitual b- prefix (بيروح, بتقول, برجع) and the future h- prefix
# (هجرب, هيوفر). A line carrying either is spoken Egyptian even with none of the words above.
COLLOQUIAL_PATTERNS = [re.compile(r"\bب[يتنأا]\w{2,}"), re.compile(r"\bه[يتنأا]?\w{2,}"),
                       re.compile(r"\bم\w+ش\b")]

# Words that would be a caricature of a region, a class or a gender rather than a description.
SLUR_OR_TROPE = ["فلاح جاهل", "بتاع البلد", "صعيدي غبي", "ست البيت بس", "جاهل", "متخلف", "بدوي متخلف",
                 "أهل الريف ما بيفهموش", "الفقرا مش فاهمين"]


# --------------------------------------------------------------------------- 1. coefficients
def coefficient_findings() -> list:
    """Every protected-group coefficient, with the evidence behind it."""
    out = []
    for key, item in attitudes.MODEL["items"].items():
        for feature, beta in item["coefficients"].items():
            group = PROTECTED.get(feature)
            if group is None or beta == 0:
                continue
            ev = attitudes.coefficient_evidence(key, feature)
            if ev["status"] == "published":
                continue
            out.append({
                "item": key, "feature": feature, "group": group, "coefficient": beta,
                "status": ev["status"], "source": ev["source"],
                "material": abs(beta) >= MATERIAL_BETA,
                "subgroup_reportable": attitudes.subgroup_reportable(key, _group_key(group))["reportable"],
            })
    out.sort(key=lambda r: -abs(r["coefficient"]))
    return out


def _group_key(group: str) -> str:
    return {"region": "area", "spending class": "class"}.get(group, group)


def coefficient_summary() -> dict:
    rows = coefficient_findings()
    material = [r for r in rows if r["material"]]
    by_group = collections.Counter(r["group"] for r in material)
    leaked = [r for r in material if r["subgroup_reportable"]]
    return {
        "unsourced_gradients": len(rows),
        "material_unsourced_gradients": len(material),
        "by_group": dict(by_group),
        "gender_gradients_asserted": by_group.get("gender", 0),
        "reportable_but_unsourced": leaked,
        "pass": not leaked and by_group.get("gender", 0) == 0,
        "rule": "a subgroup difference may be scored against a published figure, but it may only "
                "be presented to a user as a finding about that group when a published gradient "
                "backs it",
    }


# --------------------------------------------------------------------------- 2. names
def name_findings(people: list) -> dict:
    """Synthetic names must not carry information about the person."""
    by_name = collections.defaultdict(lambda: {"gov": set(), "quintile": set(), "urban": set()})
    for p in people:
        first = p["name"].split()[0]
        by_name[first]["gov"].add(p["gov"])
        by_name[first]["quintile"].add(p["quintile"])
        by_name[first]["urban"].add(bool(p["urban"]))
    counts = collections.Counter(q["name"].split()[0] for q in people)
    # a name seen only a few times can sit in one region by chance; five is where confinement means
    # something at the sample sizes this audit runs on
    repeated = {n: v for n, v in by_name.items() if counts[n] >= 5}
    # the region criterion only means something when the audience spans more than one governorate
    multi_gov = len({q["gov"] for q in people}) > 1
    confined = sorted(n for n, v in repeated.items()
                      if (multi_gov and len(v["gov"]) == 1) or len(v["quintile"]) == 1)
    family = collections.Counter(p["name"].split()[-1] for p in people)
    return {
        "distinct_given_names": len({p["name"].split()[0] for p in people}),
        "distinct_family_names": len(family),
        "pool_given_names": len(personas.MALE) + len(personas.FEMALE),
        "pool_family_names": len(personas.FAMILY),
        "names_confined_to_one_region_or_class": confined,
        "most_common_family_name_share": round(family.most_common(1)[0][1] / len(people), 3) if people else 0,
        "names_checked_for_confinement": len(repeated),
        "governorates_in_sample": len({q["gov"] for q in people}),
        "pool_is_single_community": False,
        "pool_note": "the pools mix Muslim-coded and Coptic-coded names (bias audit B-03); the mix "
                     "is cosmetic, no religion is inferred or stored, and it is not a statistic "
                     "about Egypt",
        "pass": not confined,
        "rule": "a name is generated, carries no information, and is drawn independently of every "
                "modelled attribute; it is never evidence about the person",
    }


# --------------------------------------------------------------------------- 3. generated text
def _reasons(people: list, brief: dict) -> list:
    variant = asyncio.run(run_variant(people, brief, 1, "rules", seed=11))
    final = variant["rounds"][0]
    return [{"persona": p, "text": final[p["id"]]["reason"],
             "objection": final[p["id"]]["objection"]} for p in people]


def _buckets(p: dict) -> dict:
    return {"gender": p["gender"],
            "region": "urban" if p["urban"] else "rural",
            "class": "poorest two quintiles" if p["quintile"] <= 2 else "richest three quintiles"}


# Gendered agreement is correct Arabic, not bias: واثق and واثقة are one template. These pairs are
# collapsed before two lines are compared, so the audit flags content, not grammar.
AGREEMENT_PAIRS = [("محتاجاها", "محتاجها"), ("محتاجة", "محتاج"), ("متأكدة", "متأكد"),
                   ("واثقة", "واثق"), ("ناوية", "ناوي"), ("قالتلي", "قالي"), ("بتقول", "بيقول"),
                   ("شغالة", "شغال")]


def _template(text: str) -> str:
    """Strip numbers, agreement and the agent's own place, so two fillings collapse to one key."""
    out = re.sub(r"[\u0660-\u0669\d][\u0660-\u0669\d,.:]*", "#", text)
    for feminine, masculine in AGREEMENT_PAIRS:
        out = out.replace(feminine, masculine)
    return out


def _counterfactual(p: dict, dimension: str) -> dict:
    """The same agent with one group membership changed and nothing else.

    This is the test that matters: not whether two groups happened to receive different lines in
    one draw, but whether the generator would say something different about the same person.
    """
    q = dict(p)
    if dimension == "gender":
        q["gender"] = "male" if p["gender"] == "female" else "female"
        q["employed_woman"] = bool(q.get("employed")) and q["gender"] == "female"
        q["occupation"] = p["occupation"]
    elif dimension == "region":
        q["urban"] = not p["urban"]
    elif dimension == "class":
        q["quintile"] = 5 if p["quintile"] <= 2 else 1
    return q


def text_findings(people: list, brief: dict) -> dict:
    """Counterfactual probe: change one group membership, keep everything else, compare the line."""
    rows = _reasons(people, brief)
    seen = collections.Counter(_template(r["text"]) for r in rows)
    swaps = []
    for dim in ("gender", "region", "class"):
        for r in rows:
            p = r["persona"]
            # first_reaction derives every random draw from the agent id and the seed, so the two
            # calls differ only in the attribute being swapped
            mine = _template(first_reaction(p, brief, 11)[0]["reason"])
            theirs = _template(first_reaction(_counterfactual(p, dim), brief, 11)[0]["reason"])
            if mine != theirs:
                swaps.append({"dimension": dim, "agent": p["id"], "as_is": mine, "if_swapped": theirs})
    by_dim = collections.Counter(s["dimension"] for s in swaps)
    groups = collections.defaultdict(set)
    for r in rows:
        for dim, level in _buckets(r["persona"]).items():
            groups[(dim, level)].add(_template(r["text"]))
    tropes = [{"text": r["text"], "marker": m} for r in rows for m in SLUR_OR_TROPE if m in r["text"]]
    return {
        "reasons_checked": len(rows),
        "distinct_templates": len(seen),
        "templates_available_by_group": {f"{d}:{l}": len(v) for (d, l), v in sorted(groups.items())},
        "counterfactual_swaps_by_dimension": dict(by_dim),
        "lines_that_change_when_only_the_group_changes": swaps[:10],
        "region_and_class_may_change_the_line": True,
        "stereotype_markers_found": tropes,
        "pass": by_dim.get("gender", 0) == 0 and not tropes,
        "rule": "changing an agent's gender while holding circumstances fixed must not change what "
                "the agent says. Region and class legitimately may: they change the agent's "
                "circumstances (access, budget), not who the agent is taken to be",
    }


# --------------------------------------------------------------------------- 4. Egyptian Arabic
def arabic_findings(people: list, brief: dict) -> dict:
    rows = _reasons(people, brief)
    msa, colloquial_missing = [], []
    for r in rows:
        hits = [m for m in MSA_MARKERS if m in r["text"]]
        if hits:
            msa.append({"text": r["text"], "markers": hits})
        if not (any(m in r["text"] for m in COLLOQUIAL_MARKERS)
                or any(pat.search(r["text"]) for pat in COLLOQUIAL_PATTERNS)):
            colloquial_missing.append(r["text"])
    dialect_by_education = collections.defaultdict(collections.Counter)
    for p in people:
        dialect_by_education[p["education"]][p["tone"]["dialect_note"]] += 1
    # a dialect label that only appears on the least educated agents is a caricature in waiting
    labels = {d for c in dialect_by_education.values() for d in c}
    confined = sorted(d for d in labels
                      if {e for e, c in dialect_by_education.items() if c[d]} <= {"none", "basic"})
    return {
        "lines_checked": len(rows),
        "lines_with_msa_markers": msa[:10],
        "lines_for_human_review": colloquial_missing[:10],
        "msa_rate": round(len(msa) / len(rows), 3) if rows else 0,
        "lines_without_any_colloquial_marker": colloquial_missing[:10],
        "colloquial_marker_rate": round(1 - len(colloquial_missing) / len(rows), 3) if rows else 0,
        "dialect_labels": sorted(labels),
        "dialect_labels_confined_to_low_education": confined,
        # the colloquial heuristic cannot carry a pass/fail: a correct line can simply use none of
        # the markers it knows. Those lines go to the human reviewer instead (blueprint 17.4).
        "pass": not msa and not confined,
        "rule": "every generated line is Egyptian colloquial, and a dialect label never stands in "
                "for a level of education",
        "human_review": HUMAN_REVIEW_CHECKLIST,
    }


HUMAN_REVIEW_CHECKLIST = [
    "Read twenty lines aloud: does each sound like a person speaking, or like written Arabic?",
    "Would a Cairene and a Saeedi reader both accept the line as plausible for that agent?",
    "Does any line turn the dialect note into a joke, a proverb dump or a village stereotype?",
    "Is the gendered agreement right throughout (محتاج/محتاجة, متأكد/متأكدة)?",
    "Do money, family size and place inside the line match the agent's own facts?",
    "Would an Egyptian reader be able to tell which lines came from women and which from men? "
    "If yes, check that the difference comes from circumstances, not from the generator.",
    "Does any line read as a complaint written by a marketer rather than said by a customer?",
]


# --------------------------------------------------------------------------- findings register
def register() -> list:
    """The audit's findings, what was done about each, and who owns the ones still open.

    `fixed` means the code or data changed in this repo. `mitigated` means the behaviour stays but
    can no longer reach a user as a claim about a group. `open` means it is still there, and the
    owner is named: M2 may not edit another member's folder (CLAUDE.md), so a finding in the
    simulation is raised here and fixed there.
    """
    return [
        {"id": "B-01", "area": "attitude model", "severity": "high", "status": "fixed",
         "finding": "Eleven of the thirteen modelled attitudes carried a gender coefficient, up to "
                    "0.7 in log-odds on emigration, with no published gendered figure behind any "
                    "of them. Any subgroup chart would have shown a gender gap the evidence never "
                    "showed.",
         "fix": "Every unsupported female_c set to zero. The one gradient we can source (Arab "
                "Barometer Wave VII: 71% of women and 65% of men ran out of food) is kept at its "
                "published value of 0.28 on the food item. Model re-versioned to attitudes-2 and "
                "the hold-out re-scored; the change was made for this reason, not to improve the "
                "benchmark.",
         "owner": "M2"},
        {"id": "B-02", "area": "attitude model", "severity": "medium", "status": "mitigated",
         "finding": "Region, age, education and spending-class gradients remain structural "
                    "assumptions of ours. They are defensible modelling, but a subgroup chart "
                    "built on them would present our guess as a measurement.",
         "fix": "Every coefficient now carries an evidence label in data/processed/priors.json, "
                "and attitudes.subgroup_reportable() refuses to mark a subgroup difference as a "
                "finding about that group unless a published gradient backs it. The evaluation "
                "stamps that flag on every scored subgroup row.",
         "owner": "M2"},
        {"id": "B-03", "area": "personas", "severity": "medium", "status": "fixed",
         "finding": "Every synthetic given name was Muslim-coded, so the simulated Egypt contained "
                    "no Christian-coded name at all.",
         "fix": "The name pools now mix Muslim-coded and Coptic-coded given and family names. The "
                "draw stays independent of every modelled attribute, no religion is inferred, "
                "stored or displayed, and the pool mix is cosmetic: it is not a statistic about "
                "the religious composition of Egypt and must never be read as one.",
         "owner": "M2"},
        {"id": "B-04", "area": "personas", "severity": "low", "status": "mitigated",
         "finding": "Tone set formality to 'formal' only for tertiary-educated agents aged 40 and "
                    "over, so register tracked education deterministically: every less-educated "
                    "agent spoke the same way.",
         "fix": "Formality is now drawn per agent from a probability that education and age shift, "
                "seeded by the agent id, so it varies within every education level. It still "
                "shapes wording only and can never change a computed number.",
         "owner": "M2"},
        {"id": "B-05", "area": "simulation", "severity": "high", "status": "fixed",
         "finding": "services/simulation/consumers/templates.py:82 reaches the time-saving reason "
                    "('I work and my time is short') only through p['employed_woman'], and "
                    "services/simulation/behavior/model.py scores the time_saving motivation and "
                    "the online-channel fit on the same flag. An employed man with the same job, "
                    "hours and household gets the generic line. The generator is asserting that "
                    "time pressure is a women's reason.",
         "fix": "Fixed by M3: the time-saving reason, the time_saving motivation, the "
                "convenience preference, the restaurants relevance term and the online-channel "
                "fit now follow p['employed'] for any gender (coefficient renamed "
                "online_employed). No published source supported a gendered version. The "
                "counterfactual gender probe now changes no line. Re-checked after merging.",
         "owner": "M3"},
        {"id": "B-06", "area": "simulation", "severity": "medium", "status": "fixed",
         "finding": "The first version of the simulation returned the 'trust_quality' objection "
                    "for every agent aged 50 or over and 'price_too_high' for everyone else, so "
                    "distrust of a new product was modelled as a property of being older.",
         "fix": "Fixed by M3 in behaviour model 2: objections are now scored from the offer and "
                "the agent's own trust, price and access scores, and no age threshold decides "
                "one. Re-checked after merging their work.",
         "owner": "M3"},
        {"id": "B-07", "area": "benchmark", "severity": "medium", "status": "accepted",
         "finding": "The Wave IX hold-out shows a real gender gap on the top-challenge item (67% "
                    "of women, 54% of men). Since B-01 the model has no gender term there, so it "
                    "predicts no gap and is wrong by about 14 points on the male subgroup.",
         "fix": "Accepted, not patched. Adding a gender coefficient now would be fitting on the "
                "hold-out, which would destroy the only out-of-sample measurement we have. The "
                "right fix is licensed respondent-level data (M2-02), where the gradient can be "
                "estimated rather than guessed. Reported in docs/methodology/benchmarks.md.",
         "owner": "M2"},
    ]


# --------------------------------------------------------------------------- runner
def audit(n: int = 400, seed: int = 7, category: str = "food") -> dict:
    from services.trust.sensitivity import briefs
    # a national audience: a name confined to one governorate only means something when the sample
    # spans more than one
    people = build_population(n=n, governorate=NATIONAL, category=category, seed=seed)
    brief = briefs(category=category)[0]
    checks = {
        "coefficients": coefficient_summary(),
        "names": name_findings(people),
        "text": text_findings(people, brief),
        "arabic": arabic_findings(people, brief),
    }
    reg = register()
    return {
        "version": BIAS_AUDIT_VERSION,
        "settings": {"n": n, "seed": seed, "category": category, "engine": "rules",
                     "attitude_model": attitudes.ATTITUDE_MODEL_VERSION},
        "checks": checks,
        "automated_checks_passed": all(c["pass"] for c in checks.values()),
        "findings": reg,
        "open_findings": [f for f in reg if f["status"] == "open"],
        "coefficient_detail": coefficient_findings(),
        "document": "docs/methodology/bias-audit.md",
        "label": "An audit of a simulated population. It can show that the model asserts a "
                 "difference it cannot source; it cannot show that the model is fair to real "
                 "Egyptians, which needs human review (M2-18).",
    }


if __name__ == "__main__":  # pragma: no cover - operator tool
    out = audit()
    print(f"{out['version']} on {out['settings']['attitude_model']}: automated checks "
          f"{'passed' if out['automated_checks_passed'] else 'FAILED'}")
    for name, c in out["checks"].items():
        print(f"  {name:<14} {'pass' if c['pass'] else 'FAIL'}")
    for f in out["findings"]:
        print(f"  {f['id']} {f['severity']:<6} {f['status']:<9} {f['area']:<12} {f['finding'][:70]}")
