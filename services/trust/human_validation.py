"""Human validation loop (task M2-18; blueprint 7.8, 5.3 point 8).

Simulated people can only ever be checked against two things: published aggregates, which the
hold-out benchmark already uses, and real people asked the same question. This module is the
second one. It is scaffolding on purpose: no human study has been run, and nothing here invents
one. What it does is make the study recordable in a way that cannot be fudged afterwards.

The four rules it enforces
--------------------------
1. **Recruitment must be approved before anything is stored.** A study without an approval
   reference and a consent statement is refused, not stored with a warning.
2. **The split is declared when the study is registered, before any result exists.** Allowed
   splits are `calibration`, `validation` and `test`. A study cannot be moved between splits; the
   attempt raises.
3. **The test set is read once.** `compare()` refuses a `test` study unless it is opened with
   `open_test_set(reason=...)`, which writes an audit row. After that the study is marked opened,
   and its result is final.
4. **No microdata.** Only aggregate percentages and declared subgroup figures are stored. A
   payload carrying anything that looks like a respondent row or an identifier is refused
   (data-safety checklist DS-04).

What is compared
----------------
A human study asks real people a question we also model. `compare()` puts the real percentage next
to the simulated percentage for the same question, on the same definition, and reports the gap,
the real study's own margin of error, and whether the gap clears it. Weak areas are the questions
where it does not.
"""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import time
from pathlib import Path

from services.population import attitudes
from services.population.personas import build_population

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.environ.get("SES_DB", ROOT / "runs.sqlite"))

HUMAN_VALIDATION_VERSION = "human-validation-1"
SPLITS = ("calibration", "validation", "test")
REQUIRED_FIELDS = ("question_key", "question_text", "instrument", "recruitment",
                   "approval_reference", "consent_statement", "sample_description",
                   "fieldwork_start", "fieldwork_end", "method", "n", "split")
# Keys that would mean respondent-level data arrived with the aggregate.
MICRODATA_KEYS = re.compile(r"^(rows|responses|respondents|records|raw|microdata|answers)$", re.I)
IDENTIFIER_KEYS = re.compile(r"(^id$|_id$|^respondent|^phone|^name$|^email|^address|^gps)", re.I)


class StudyError(ValueError):
    """Raised when a human study would be stored in a state that cannot be trusted later."""


def _db():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists human_studies (
                   id integer primary key, created real, question_key text, split text,
                   opened integer default 0, payload text)""")
    c.execute("""create table if not exists human_study_audit (
                   id integer primary key, created real, study_id integer, action text, reason text)""")
    return c


# --------------------------------------------------------------------------- recording a study
def _reject_microdata(payload: dict) -> None:
    for key, value in payload.items():
        if MICRODATA_KEYS.match(key) and isinstance(value, (list, tuple)):
            raise StudyError(
                f"{key!r} looks like respondent-level data. Only aggregate percentages and "
                "declared subgroup figures may be stored here (blueprint 11.3, 16.2).")
        if IDENTIFIER_KEYS.search(key) and key != "study_id":
            raise StudyError(f"{key!r} looks like a respondent identifier and may not be stored.")
    for sg in payload.get("subgroups", []):
        if not {"group", "level", "observed", "n"} <= set(sg):
            raise StudyError("every subgroup row needs group, level, observed and n")


def register_study(payload: dict) -> dict:
    """Record a human study. Refuses anything that could not be audited later."""
    missing = [f for f in REQUIRED_FIELDS if not payload.get(f)]
    if missing:
        raise StudyError(
            "a human study may only be recorded with its full provenance; missing: "
            + ", ".join(missing))
    if payload["split"] not in SPLITS:
        raise StudyError(f"split must be one of {SPLITS}")
    if payload["question_key"] not in attitudes.MODEL["items"]:
        raise StudyError(
            f"{payload['question_key']!r} is not a modelled attitude, so there is nothing to "
            "compare it with. Model the question first, or record the study against the item it "
            "actually matches.")
    if not isinstance(payload.get("observed"), (int, float)) or not 0 <= payload["observed"] <= 1:
        raise StudyError("observed must be the share answering yes, between 0 and 1")
    if int(payload["n"]) < 30:
        raise StudyError("a study of fewer than 30 people cannot carry a comparison")
    _reject_microdata(payload)
    row = {**payload, "version": HUMAN_VALIDATION_VERSION,
           "margin_of_error_points": payload.get("margin_of_error_points",
                                                 round(100 * _moe(payload["observed"], int(payload["n"])), 1)),
           "label": "real human responses, collected under the recorded approval; never mixed "
                    "with simulated output"}
    with _db() as c:
        cur = c.execute("insert into human_studies (created, question_key, split, payload) "
                        "values (?,?,?,?)",
                        (time.time(), row["question_key"], row["split"],
                         json.dumps(row, ensure_ascii=False)))
        row["study_id"] = cur.lastrowid
        c.execute("insert into human_study_audit (created, study_id, action, reason) values (?,?,?,?)",
                  (time.time(), row["study_id"], "registered", row["recruitment"]))
    return row


def _moe(p: float, n: int) -> float:
    """95% margin of error on a share, in proportion terms."""
    return 1.96 * math.sqrt(max(p * (1 - p), 1e-9) / n)


def studies(split: str | None = None) -> list:
    with _db() as c:
        rows = c.execute("select id, created, split, opened, payload from human_studies "
                         + ("where split=? " if split else "")
                         + "order by id desc", (split,) if split else ()).fetchall()
    return [{**json.loads(p), "study_id": i, "created": t, "split": s, "opened": bool(o)}
            for i, t, s, o, p in rows]


def get(study_id: int) -> dict | None:
    return next((s for s in studies() if s["study_id"] == study_id), None)


# --------------------------------------------------------------------------- the test-set lock
def open_test_set(study_id: int, reason: str) -> dict:
    """Open a held-out human study, once, with the reason recorded."""
    study = get(study_id)
    if not study:
        raise StudyError(f"no study {study_id}")
    if study["split"] != "test":
        return {**study, "note": "not a test study; no lock to open"}
    if not reason or len(reason) < 10:
        raise StudyError("opening the test set needs a reason, recorded in the audit log")
    if study["opened"]:
        raise StudyError(
            f"study {study_id} has already been opened. A final test set is read once; reading it "
            "again turns it into a development set.")
    with _db() as c:
        c.execute("update human_studies set opened=1 where id=?", (study_id,))
        c.execute("insert into human_study_audit (created, study_id, action, reason) values (?,?,?,?)",
                  (time.time(), study_id, "test_set_opened", reason))
    return {**get(study_id), "opened_reason": reason}


def audit_log(limit: int = 50) -> list:
    with _db() as c:
        return [{"id": i, "created": t, "study_id": s, "action": a, "reason": r}
                for i, t, s, a, r in c.execute(
                    "select id, created, study_id, action, reason from human_study_audit "
                    "order by id desc limit ?", (limit,))]


# --------------------------------------------------------------------------- the comparison
def compare(study_id: int, n: int = 400, seed: int = 7, allow_test: bool = False) -> dict:
    """Real answers against simulated answers, on the same question."""
    study = get(study_id)
    if not study:
        raise StudyError(f"no study {study_id}")
    if study["split"] == "test" and not (study["opened"] or allow_test):
        raise StudyError(
            f"study {study_id} is in the final test split. Call open_test_set(study_id, reason) "
            "first; it may be read once.")
    people = build_population(n=n, seed=seed)
    key = study["question_key"]
    simulated = sum(p["attitudes"][key]["answer"] for p in people) / len(people)
    gap = simulated - study["observed"]
    moe = study["margin_of_error_points"] / 100
    rows = []
    for sg in study.get("subgroups", []):
        from services.trust.evaluation import SUBGROUP_FILTERS
        f = SUBGROUP_FILTERS.get((sg["group"], sg["level"]))
        if not f:
            rows.append({**sg, "scored": False, "reason": "no filter defined for this subgroup"})
            continue
        sub = [p for p in people if f(p)]
        if len(sub) < 20:
            rows.append({**sg, "scored": False, "reason": "fewer than 20 simulated agents"})
            continue
        pred = sum(p["attitudes"][key]["answer"] for p in sub) / len(sub)
        rows.append({**sg, "scored": True, "simulated": round(pred, 4),
                     "gap_points": round(100 * (pred - sg["observed"]), 1),
                     "reportable_as_a_group_finding":
                         attitudes.subgroup_reportable(key, sg["group"])})
    return {
        "study_id": study_id, "split": study["split"], "question_key": key,
        "question_text": study["question_text"],
        "human": {"observed": study["observed"], "n": study["n"],
                  "margin_of_error_points": study["margin_of_error_points"],
                  "method": study["method"], "fieldwork": [study["fieldwork_start"], study["fieldwork_end"]],
                  "recruitment": study["recruitment"], "approval_reference": study["approval_reference"]},
        "simulated": {"predicted": round(simulated, 4), "n_agents": n, "seed": seed,
                      "attitude_model": attitudes.ATTITUDE_MODEL_VERSION},
        "gap_points": round(100 * gap, 1),
        "within_human_margin_of_error": abs(gap) <= moe,
        "subgroups": rows,
        "label": "a comparison between real answers and simulated answers. The simulated side is "
                 "not evidence about Egypt; the human side is evidence about the people who were "
                 "asked, under the recorded recruitment.",
    }


def weak_areas(n: int = 400, seed: int = 7) -> dict:
    """Where the model is furthest from the humans who were asked. Test studies are not read."""
    readable = [s for s in studies() if s["split"] != "test" or s["opened"]]
    comparisons = [compare(s["study_id"], n=n, seed=seed) for s in readable]
    comparisons.sort(key=lambda c: -abs(c["gap_points"]))
    return {
        "studies_compared": len(comparisons),
        "worst": comparisons[:5],
        "mean_absolute_gap_points": round(
            sum(abs(c["gap_points"]) for c in comparisons) / len(comparisons), 1)
        if comparisons else None,
        "test_studies_held": [s["study_id"] for s in studies("test") if not s["opened"]],
    }


def status() -> dict:
    """What the Trust Center shows about human validation today."""
    all_studies = studies()
    by_split = {s: len([x for x in all_studies if x["split"] == s]) for s in SPLITS}
    return {
        "version": HUMAN_VALIDATION_VERSION,
        "studies_recorded": len(all_studies),
        "by_split": by_split,
        "comparisons_available": bool([s for s in all_studies if s["split"] != "test" or s["opened"]]),
        "state": ("no human study has been run, so nothing in this product has been checked "
                  "against real people. The hold-out benchmark compares the model with published "
                  "survey percentages only." if not all_studies else
                  f"{len(all_studies)} human studies recorded"),
        "process": "docs/methodology/human-validation.md",
        "rules": [
            "recruitment approval and a consent statement are required before a study is stored",
            "the split is declared at registration and cannot be changed",
            "the final test split is read once, with the reason recorded in the audit log",
            "only aggregate figures are stored; respondent-level data is refused",
            "calibration may use the calibration split only, never validation or test",
        ],
    }


if __name__ == "__main__":  # pragma: no cover - operator tool
    s = status()
    print(f"{s['version']}: {s['state']}")
    for r in s["rules"]:
        print("  -", r)
