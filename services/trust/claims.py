"""Trust Agent: claim checking (task M2-12; blueprint 9.1, 17.3, 25).

The rule this enforces: **a report may not state a number that is not in the stored result.**

An LLM writes the language in this product; the models compute the numbers. That separation is
worth nothing unless something checks it, so this module reads the finished text, pulls out every
number and every claim phrase, and looks for each one in the structured run. A number that is not
there is an unsupported claim and the report fails the check.

It also looks for the things a research product must never say: that the panel is real, that the
output is a forecast, or an accuracy figure nobody has measured.
"""
from __future__ import annotations

import re

from services.trust import confidence

TRUST_AGENT_VERSION = "trust-agent-1"

# A number in the text, with the unit the writer attached to it.
NUMBER = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?)\s*(%|percent|pts?|points?|EGP|جنيه)?",
                    re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")
# Stylesheet and script bodies are not prose: their numbers are layout, not claims.
NON_PROSE = re.compile(r"<(style|script)\b[^>]*>.*?</\1>", re.I | re.S)


def _prose(text: str) -> str:
    return TAG.sub(" ", NON_PROSE.sub(" ", text))

# Phrases a simulated research product must never use. Each one says what to write instead.
FORBIDDEN = [
    (re.compile(r"\breal (consumers?|people|respondents?|egyptians?)\b", re.I),
     "the panel is simulated; say 'simulated consumers'"),
    (re.compile(r"\bwe (surveyed|interviewed|asked) \b", re.I),
     "nobody was surveyed or interviewed; say 'we simulated'"),
    (re.compile(r"\b(survey|interview) (results?|findings?)\b", re.I),
     "these are simulation results, not survey results"),
    (re.compile(r"\b(\d{2,3})\s*%\s*(accurate|accuracy)\b", re.I),
     "no accuracy figure may be promised before it is measured"),
    (re.compile(r"\b(guarantee[ds]?|certain(ly)?|proven|proves)\b", re.I),
     "a simulation does not guarantee or prove an outcome"),
    (re.compile(r"\b(will|shall) (sell|generate|earn|produce)\b", re.I),
     "this is not a forecast; write what the model estimates, with its uncertainty"),
    (re.compile(r"\bmarket (forecast|projection)\b", re.I),
     "the business calculations are scenarios, not market forecasts"),
]

# A forbidden phrase inside a disclaimer is not a forbidden claim: "not a survey of real people"
# is the product doing exactly what it should. Only an unnegated assertion is flagged.
NEGATION = re.compile(r"\b(not|never|no|aren'?t|isn'?t|without|rather than|instead of|لا|ليس|مش)\b", re.I)
NEGATION_WINDOW = 45


def _negated(plain: str, start: int) -> bool:
    return bool(NEGATION.search(plain[max(0, start - NEGATION_WINDOW):start]))


# Phrases a report must contain.
REQUIRED = [
    (re.compile(r"simulat", re.I), "the report must say its results are simulated"),
]

# Numbers that need no source: ordinals, section numbers, years, small counts in prose.
IGNORE_EXACT = {0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0,
                100.0, 95.0, 2021.0, 2022.0, 2025.0, 2026.0}


# Model internals a report never quotes as a finding. A run carries one attitude probability and
# one state score per persona, so leaving them in the index would let almost any percentage find a
# "source" by coincidence and the check would stop catching anything.
# Model internals are not quotable sources. A report sentence must trace to a result a reader
# could see - a summary, a measure, a benchmark row - not to one agent's internal utility score or
# one edge weight in the social graph. Without this the index holds tens of thousands of numbers
# and almost any percentage finds a coincidental match, which would make the Trust Agent useless.
PATH_EXCLUDED = re.compile(
    r"^personas\[\d+\]\.(attitudes|state|tone|facts|money|weight)\b"
    r"|^variants\[\d+\]\.rounds\[\d+\]\.[^.]+\.(scores|objections|motivations|info_needs|drivers"
    r"|traits|state|raw_intent|wtp_egp|intent)\b"
    r"|\bsocial_graph\.(edges|nodes)\b"
    r"|^run_data\.sources\b")


def _numbers_in(value, path: str = "", out: dict | None = None) -> dict:
    """Every number a report could legitimately be quoting, with every path it came from.

    One value usually sits at several paths. Keeping only the first would let an unrelated path
    (an agent's age, say) stand in for the real one and then fail the percentage filter in
    `_quotable`, so every path is kept and a claim is supported if any of them could hold it.
    """
    out = {} if out is None else out
    if path and PATH_EXCLUDED.match(path):
        return out
    if isinstance(value, bool):
        return out
    if isinstance(value, (int, float)):
        out.setdefault(round(float(value), 4), []).append(path)
        return out
    if isinstance(value, dict):
        for k, v in value.items():
            _numbers_in(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _numbers_in(v, f"{path}[{i}]", out)
    elif isinstance(value, str):
        for m in NUMBER.finditer(value):
            try:
                out.setdefault(round(float(m.group(1).replace(",", "")), 4), []).append(path)
            except ValueError:
                pass
    return out


PERCENT_UNITS = {"%", "percent", "pt", "pts", "point", "points"}
# Paths whose value could be read as a percentage or a share. A claim written as "88.7%" may only
# be matched against one of these. Without that filter a run holds hundreds of unrelated numbers -
# ages, prices, seeds, household sizes - and a fabricated percentage finds a coincidental match
# almost every time, which is how a Trust Agent quietly stops working.
PERCENTISH = re.compile(
    r"(_pct|_rate|_share|percent|probability|interested|stated|conversion|ci\[|upper|lower"
    r"|target|sample|observed|predicted|error|accuracy|within|sd|mean|median|gap|spread"
    r"|confidence|score|value)\b|\bci\b", re.I)


def _quotable(path: str, unit: str) -> bool:
    """May a claim with this unit be matched against a number stored at this path?"""
    if unit in PERCENT_UNITS:
        return bool(PERCENTISH.search(path))
    return True


def _match(value: float, known: dict, tolerance: float, unit: str = "") -> str | None:
    """Find a stored number this claim could be reporting, allowing for rounding.

    A claim written as "45%" may be stored as 45 or as 0.45, so both scales are tried. The
    tolerance is scaled with the candidate: without that, dividing by 100 would make every small
    number in the run a match for every claim. A percentage claim is only matched against a path
    that could hold a percentage (see `_quotable`).
    """
    for base, tol in ((value, tolerance), (value / 100, tolerance / 100), (value * 100, tolerance * 100)):
        # a stored magnitude may legitimately be rendered with a sign, e.g. a drop of 0.30
        # written as "-30%", so both signs of the same magnitude count as the same claim
        for candidate in (base, -base):
            for k, paths in known.items():
                if abs(k - candidate) > tol:
                    continue
                for path in paths:
                    if _quotable(path, unit):
                        return path
    return None


def extract_claims(text: str) -> list:
    """Every number a reader would take as a finding, with the sentence around it."""
    plain = _prose(text)
    claims = []
    for m in NUMBER.finditer(plain):
        try:
            value = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (m.group(2) or "").lower()
        start, end = max(0, m.start() - 70), min(len(plain), m.end() + 70)
        context = " ".join(plain[start:end].split())
        claims.append({"value": value, "unit": unit, "context": context, "position": m.start()})
    return claims


def check_text(text: str, result: dict, label: str = "report") -> dict:
    """Check one piece of generated text against the structured result it claims to describe."""
    known = _numbers_in(result)
    plain = _prose(text)
    claims, unsupported, supported, ignored = extract_claims(text), [], [], 0
    for c in claims:
        if c["value"] in IGNORE_EXACT and not c["unit"]:
            ignored += 1
            continue
        tol = 0.5 if c["unit"] in ("%", "percent", "pt", "pts", "point", "points") else max(1.0, abs(c["value"]) * 0.01)
        path = _match(c["value"], known, tol, c["unit"])
        (supported if path else unsupported).append({**c, "source_path": path})
    checked = len(supported) + len(unsupported)

    forbidden = [{"phrase": m.group(0), "why": why,
                  "context": " ".join(plain[max(0, m.start() - 60):m.end() + 60].split())}
                 for pattern, why in FORBIDDEN for m in pattern.finditer(plain)
                 if not _negated(plain, m.start())]
    missing = [why for pattern, why in REQUIRED if not pattern.search(text)]

    rate = round(len(unsupported) / checked, 4) if checked else 0.0
    return {
        "what": label,
        "claims_found": len(claims),
        "claims_checked": checked,
        "claims_ignored": ignored,
        "supported": len(supported),
        "unsupported": unsupported[:25],
        "unsupported_count": len(unsupported),
        "unsupported_claim_rate": rate,
        "forbidden_phrases": forbidden,
        "missing_required": missing,
        "passed": not unsupported and not forbidden and not missing,
        "method": "every number in the text is matched against a number stored in the run; a number "
                  "with no stored source is an unsupported claim",
        "version": TRUST_AGENT_VERSION,
    }


def check_provenance(result: dict) -> dict:
    """Does every number shown to a user carry provenance? (blueprint principle 1)"""
    problems, checked = [], 0
    for row in result.get("run_data", []) or []:
        checked += 1
        if row.get("status") not in ("published", "derived", "assumption"):
            problems.append(f"run_data row {row.get('fact')!r} has no provenance status")
        if not row.get("source"):
            problems.append(f"run_data row {row.get('fact')!r} has no source")
    for p in (result.get("personas") or [])[:50]:
        for f in p.get("facts", []):
            checked += 1
            if f.get("status") not in ("published", "derived", "assumption"):
                problems.append(f"persona field {f.get('key')!r} has no provenance status")
    for v in result.get("variants", []) or []:
        for name, m in (v.get("summary", {}).get("measures") or {}).items():
            checked += 1
            if m.get("status") not in ("derived", "assumption", "missing", "published"):
                problems.append(f"measure {name!r} has no provenance status")
            if not m.get("method"):
                problems.append(f"measure {name!r} does not say how it was computed")
    return {"checked": checked, "problems": problems[:25], "problem_count": len(problems),
            "passed": not problems,
            "rule": "every number shown to a user carries published, derived or assumption, plus its source"}


def check_uncertainty(result: dict) -> dict:
    """Is uncertainty shown wherever a headline is? (blueprint principle 4)"""
    problems = []
    for v in result.get("variants", []) or []:
        s = v.get("summary", {})
        name = v.get("brief", {}).get("scenario_name", "?")
        if not s.get("interested_ci"):
            problems.append(f"{name}: headline has no interval")
        if not s.get("stability"):
            problems.append(f"{name}: no repeat-run stability")
        conf = s.get("confidence") or {}
        if conf.get("label") not in ("higher", "moderate", "low"):
            problems.append(f"{name}: no confidence label")
        elif conf.get("rubric") != confidence.RUBRIC_VERSION:
            problems.append(f"{name}: confidence label came from rubric {conf.get('rubric')!r}, "
                            f"not the current {confidence.RUBRIC_VERSION}")
        if not conf.get("reasons"):
            problems.append(f"{name}: confidence label has no reasons")
    return {"problems": problems[:25], "problem_count": len(problems), "passed": not problems,
            "rule": "a headline is shown with an interval, repeat-run stability and a confidence "
                    "label whose reasons are visible"}


def check_validation_status(evaluation: dict | None) -> dict:
    """Has the model been validated at all, and does the result say so honestly?"""
    if not evaluation or not evaluation.get("questions_scored"):
        return {"passed": False, "status": "unvalidated",
                "problems": ["no hold-out benchmark result is available"],
                "rule": "a report must state the validation status of the model behind it"}
    h = evaluation["headline"]
    return {
        "passed": True, "status": "validated_on_holdout",
        "benchmark_id": evaluation["versions"]["benchmark_id"],
        "questions_scored": evaluation["questions_scored"],
        "questions_not_scored": evaluation["questions_not_scored"],
        "mean_absolute_error": h["mean_absolute_error"],
        "within_tolerance": h["within_tolerance"],
        "worst_question": h["worst_question"],
        "problems": [],
        "rule": "a report must state the validation status of the model behind it",
    }


def audit(result: dict, text: str = "", evaluation: dict | None = None) -> dict:
    """The full Trust Agent pass over a run and, optionally, its report text.

    `passed` is False if any check failed. A report that fails is not shown as final: the
    acceptance criterion of M2-12 is that a claim without a stored source fails the report.
    """
    checks = {
        "provenance": check_provenance(result),
        "uncertainty": check_uncertainty(result),
        "validation_status": check_validation_status(evaluation),
    }
    if text:
        checks["claims"] = check_text(text, result, label="decision report")
    failed = [name for name, c in checks.items() if not c["passed"]]
    return {
        "version": TRUST_AGENT_VERSION,
        "passed": not failed,
        "failed_checks": failed,
        "checks": checks,
        "unsupported_claim_rate": checks.get("claims", {}).get("unsupported_claim_rate"),
        "summary": ("every claim in this report traces to a stored result"
                    if not failed else
                    f"the report failed {len(failed)} trust check(s): {', '.join(failed)}"),
    }
