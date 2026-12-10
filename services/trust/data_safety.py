"""Data-safety checks and the signed checklist (task M2-19; blueprint 11.3, 16.2, 25).

The checklist in docs/data-governance/data-safety-checklist.md is the thing a human signs. This
module is the part a human should not have to take on trust: every item that can be checked by
running code is checked by running code, against this repository as it stands, so the signature is
over a verified state rather than an intention.

Each check returns a row with an id, what it asserts, what it found and a pass flag. Nothing here
reads restricted data: the point is to prove that restricted data is not where it should not be.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from services.population import registry
from services.population.ingestion import SPECS
from services.population.personas import build_population

ROOT = Path(__file__).resolve().parents[2]
CHECKLIST_VERSION = "data-safety-1"
CHECKLIST_DOC = "docs/data-governance/data-safety-checklist.md"

# Anything that looks like a respondent identifier. Checked against the keys of every processed
# file and of every persona that leaves this service.
ID_PATTERNS = [re.compile(p) for p in (
    r"^hhid$", r"^pid$", r"^respondent", r".*_id$", r"^id$", r"^serial", r"^cluster",
    r"^psu$", r"^ea_?code", r"^phone", r"^name_of", r"^address", r"^gps", r"^lat$", r"^lon",
)]
# Keys a persona is allowed to carry that end in _id or look like one.
PERSONA_ID_ALLOWED = {"id"}


NOT_RUN_REASON = ("needs the git repository, and this copy (a deployed server or container) has "
                  "none; CI runs it on the repository for every pull request")


def _row(check_id, what, ok, found, severity="high"):
    return {"id": check_id, "check": what, "pass": bool(ok), "status": "pass" if ok else "fail",
            "found": found, "severity": severity}


def _not_run(check_id, what, found, severity="high"):
    """A check that cannot run in this copy. Neither a pass nor a failure, and never a clearance."""
    return {"id": check_id, "check": what, "pass": False, "status": "not_run",
            "found": {**found, "reason": NOT_RUN_REASON}, "severity": severity}


def _git(*args) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                              timeout=30).stdout
    except Exception as e:                                    # pragma: no cover - git missing
        return f"__error__ {type(e).__name__}: {e}"


def in_repository() -> bool:
    """True only in a git checkout of this project with a working git: the place where the
    repository checks mean something. A deployed image ships the code without .git, .gitignore
    or docs/, so those checks would report a failure that is not one."""
    if not (ROOT / ".git").exists():
        return False
    top = _git("rev-parse", "--show-toplevel").strip()
    return bool(top) and not top.startswith("__error__")


# --------------------------------------------------------------------------- the checks
def raw_data_is_not_committed() -> dict:
    what = "restricted microdata is never committed and data/raw/ is git-ignored"
    if not in_repository():
        return _not_run("DS-01", what, {})
    tracked = [l for l in _git("ls-files", "data/raw").splitlines() if l.strip()]
    ignored = "data/raw/" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    return _row("DS-01", what,
                not tracked and ignored,
                {"tracked_files_under_data_raw": tracked, "gitignored": ignored})


def access_is_recorded_for_every_restricted_source() -> dict:
    missing = []
    for s in registry.load()["sources"]:
        if s.get("access_level") in (None, "public"):
            continue
        if not s.get("licence") or not s.get("terms") or not s.get("approval_status"):
            missing.append(s["id"])
    return _row("DS-02", "every restricted source records its licence, terms and approval status",
                not missing, {"sources_missing_access_terms": missing})


def unapproved_sources_cannot_be_used() -> dict:
    """The gate, exercised rather than described."""
    pending = [s["id"] for s in registry.pending()]
    refused = []
    for sid in pending:
        try:
            registry.assert_source_registered(sid)
        except Exception:
            refused.append(sid)
    return _row("DS-03", "a source that is not approved cannot be used by the engine",
                set(refused) == set(pending), {"pending": pending, "refused_by_the_gate": refused})


def no_identifier_reaches_a_persona(n: int = 60) -> dict:
    people = build_population(n=n, seed=11)
    bad = set()
    for p in people:
        for key in p:
            if key in PERSONA_ID_ALLOWED:
                continue
            if any(pat.match(key) for pat in ID_PATTERNS):
                bad.add(key)
    synthetic = all(re.fullmatch(r"A-\d{3,}", p["id"]) for p in people)
    return _row("DS-04", "no respondent identifier or pointer to a source record reaches a persona; "
                         "agent ids are synthetic and unrelated to any source id",
                not bad and synthetic,
                {"identifier_like_keys_on_personas": sorted(bad), "agent_ids_synthetic": synthetic,
                 "example_agent_id": people[0]["id"]})


def processed_files_carry_no_identifiers() -> dict:
    bad = {}
    for spec in SPECS.values():
        path = ROOT / "data" / "processed" / f"{spec.id}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        keys = set()
        for row in payload.get("rows", [])[:50]:
            keys |= set(row)
        keys |= set(payload.get("missingness", {}))
        hits = sorted(k for k in keys if any(pat.match(k) for pat in ID_PATTERNS)
                      and k not in {"_id"})
        if hits:
            bad[spec.id] = hits
    return _row("DS-05", "no processed file carries a source identifier column", not bad,
                {"files_with_identifier_columns": bad, "files_present": [
                    s.id for s in SPECS.values()
                    if (ROOT / "data" / "processed" / f"{s.id}.json").exists()]})


def exports_are_labelled_simulated(n: int = 20) -> dict:
    from services.population import audiences
    preview = audiences.persona_preview(build_population(n=n, seed=5), k=3)
    labelled = all("simulated" in p["label"] for p in preview)
    return _row("DS-06", "every persona that leaves the service is labelled simulated", labelled,
                {"labels": sorted({p["label"] for p in preview})})


def sensitive_attributes_are_never_inferred() -> dict:
    from services.population import attitudes
    people = build_population(n=20, seed=9)
    leaked = sorted({k for p in people for k in p if k in attitudes.SENSITIVE})
    return _row("DS-07", "the engine never infers or stores a sensitive attribute "
                         "(religion, political party, health, sexuality and the rest of "
                         "attitudes.SENSITIVE)",
                not leaked, {"sensitive_keys_found_on_personas": leaked,
                             "forbidden_count": len(attitudes.SENSITIVE)})


def checksums_match() -> dict:
    rows = registry.verify_checksums()
    mismatched = sorted(r["id"] for r in rows if r["status"] == "mismatch")
    return _row("DS-08", "every data file in the registry matches its recorded checksum",
                not mismatched, {"mismatched": mismatched,
                                 "statuses": {r["id"]: r["status"] for r in rows}},
                severity="medium")


def commercial_use_is_gated() -> dict:
    """HIECS is licensed for research. Nothing in the repo may imply a commercial clearance."""
    blocking = [s["id"] for s in registry.load()["sources"]
                if "research" in (s.get("terms") or "").lower()
                or "non-commercial" in (s.get("licence") or "").lower()]
    doc = (ROOT / "docs" / "data-governance" / "licences.md")
    what = ("sources whose licence restricts use to research are listed, and commercial use needs "
            "a legal review that has not happened")
    found = {"research_only_sources": blocking,
             "legal_review_status": "not done; required before any commercial use (blueprint 25)"}
    # The registry half runs everywhere: an empty list is a real failure in any copy. The licence
    # document lives in docs/, which only a repository checkout has.
    if blocking and not in_repository():
        return _not_run("DS-09", what, {**found, "licence_doc_present": "not checked here"},
                        severity="medium")
    return _row("DS-09", what, bool(blocking) and doc.exists(),
                {**found, "licence_doc_present": doc.exists()}, severity="medium")


CHECKS = (raw_data_is_not_committed, access_is_recorded_for_every_restricted_source,
          unapproved_sources_cannot_be_used, no_identifier_reaches_a_persona,
          processed_files_carry_no_identifiers, exports_are_labelled_simulated,
          sensitive_attributes_are_never_inferred, checksums_match, commercial_use_is_gated)

# Items nobody can automate. They are in the result so that a green run never reads as a clearance.
MANUAL_ITEMS = [
    {"id": "DS-10", "check": "the ERF/CAPMAS microdata agreement is signed and the named user is "
                             "the one holding the file", "owner": "M2", "status": "not started",
     "blocks": "the microdata sampling path (M2-02)"},
    {"id": "DS-11", "check": "restricted files live on an access-controlled machine, not in this "
                             "repository or any shared drive", "owner": "M2",
     "status": "no restricted file held yet"},
    {"id": "DS-12", "check": "a re-identification review of any output built from microdata, "
                             "before it is shown to a client", "owner": "M2",
     "status": "not applicable until microdata is ingested"},
    {"id": "DS-13", "check": "legal review of licence terms before any commercial use of a study "
                             "built on HIECS or Arab Barometer data", "owner": "M1",
     "status": "not done", "blocks": "selling a study built on these sources"},
    {"id": "DS-14", "check": "an export audit: every study export recorded with who exported it, "
                             "when, and which sources it used", "owner": "M1",
     "status": "run records exist; per-export attribution is M1-17"},
]


def run() -> dict:
    rows = [c() for c in CHECKS]
    failed = [r["id"] for r in rows if r["status"] == "fail"]
    not_run = [r["id"] for r in rows if r["status"] == "not_run"]
    return {
        "version": CHECKLIST_VERSION,
        "automated": rows,
        # Passed means every check ran here and passed. A check that could not run is not a pass.
        "automated_passed": not failed and not not_run,
        "failed": failed,
        "not_run": not_run,
        "repository_present": in_repository(),
        "manual": MANUAL_ITEMS,
        "manual_outstanding": [m["id"] for m in MANUAL_ITEMS if m["status"] != "done"],
        "document": CHECKLIST_DOC,
        "label": "A passing automated run means the repository is clean of the things code can "
                 "see. It is not a sign-off: the manual items below are what a person signs, and "
                 "they are outstanding.",
    }


if __name__ == "__main__":  # pragma: no cover - operator tool
    out = run()
    verdict = ("all automated checks passed" if out["automated_passed"]
               else f"FAILURES: {out['failed']}" if out["failed"]
               else f"no failures; not run here (no repository): {out['not_run']}")
    print(f"{out['version']}: {verdict}")
    for r in out["automated"]:
        print(f"  {r['id']} {r['status'].upper():7} {r['check'][:80]}")
    for m in out["manual"]:
        print(f"  {m['id']} manual ({m['status']})  {m['check'][:70]}")
