"""Trust adapter for the pipeline and reports (issue #77, audit F04; blueprint 2.3, 17.3).

One place that reads M2's trust status and runs M2's Trust Agent. When M2's newer entry points exist they are used
(`services.trust.status_summary`, `services.trust.benchmark_sentence`, `services.trust.agent.review_run`); until then
the same information comes from `claims.audit` and the measured benchmark (`trust_reports.m2_benchmark`), normalised
to the `review_run` shape. Deterministic, no LLM. Never loosens a check: a failing report is shown as not final.
"""
import importlib
from typing import Optional

NO_BENCHMARK = ("No hold-out benchmark result is available for this deployment, so nothing here is validated and no "
                "accuracy figure is claimed.")
CHECK_NAMES = {"provenance": "Every simulated number carries its provenance",
               "uncertainty": "Every headline number carries its uncertainty",
               "validation_status": "The report states the validation status of the model",
               "claims": "Every number in the report traces to a stored result"}


def _m2(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def _rubric() -> str:
    trust = _m2("services.trust")
    if trust is not None and getattr(trust, "RUBRIC_VERSION", None):
        return trust.RUBRIC_VERSION
    from services.trust.confidence import RUBRIC_VERSION
    return RUBRIC_VERSION


def trust_status() -> dict:
    """{"contract", "rubric_version", "benchmark": None | {...}, "ceiling"}: M2's status_summary() when available,
    else built from the measured benchmark the Trust Center shows."""
    trust = _m2("services.trust")
    if trust is not None and callable(getattr(trust, "status_summary", None)):
        return trust.status_summary()
    from services.api.app.api.v1.trust_reports import m2_benchmark
    bm = m2_benchmark()
    benchmark = None
    if bm is not None:
        n_agents = None
        try:
            from services.trust import evaluation
            n_agents = (evaluation.cached() or {}).get("n_agents")
        except Exception:
            pass
        benchmark = {"mae_pts": bm["mae_pts"], "questions": bm["scored"], "questions_total": bm["total"],
                     "within_moe": bm["within"], "n_agents": n_agents, "status": "derived",
                     "dataset": "Arab Barometer Wave IX Egypt (hold-out, not used to build personas)",
                     "source": "/api/v1/trust/center"}
    return {"contract": "trust-status-1", "rubric_version": _rubric(), "benchmark": benchmark,
            "ceiling": (bm or {}).get("ceiling") or {"cap": "low", "reasons": ["no hold-out benchmark result"]}}


def benchmark_text(status: Optional[dict], lang: str = "en") -> str:
    """Section 13 sentence. Every number in it is in the status snapshot stored with the run."""
    trust = _m2("services.trust")
    if trust is not None and callable(getattr(trust, "benchmark_sentence", None)) and status is not None:
        return trust.benchmark_sentence(lang, status)
    b = (status or {}).get("benchmark")
    if not b:
        return NO_BENCHMARK
    agents = f", {b['n_agents']} simulated agents" if b.get("n_agents") else ""
    return (f"Hold-out benchmark (simulated answers vs Arab Barometer Wave IX Egypt, not used to build personas): mean "
            f"absolute error {b['mae_pts']:g} points over {b['questions']} of {b['questions_total']} questions, "
            f"{b['within_moe']} inside the survey's margin of error{agents}. This measures attitude fidelity, not "
            f"purchase accuracy, and no accuracy figure is claimed.")


def _normalise(a: dict) -> dict:
    """claims.audit output -> the review_run shape (checks as a list, claims as a dict or None)."""
    checks = []
    for cid in ("provenance", "uncertainty", "validation_status", "claims"):
        c = a["checks"].get(cid)
        if c is None:
            continue
        problems = [str(p) for p in c.get("problems", [])]
        if cid == "claims":
            detail = (f"{c.get('unsupported_count', 0)} unsupported of {c.get('claims_checked', 0)} numbers checked "
                      f"(unsupported-claim rate {c.get('unsupported_claim_rate')})")
            problems += [f"{u.get('value')} {u.get('unit') or ''}: {u.get('context', '')}".strip()
                         for u in c.get("unsupported", [])[:10]]
        else:
            detail = "; ".join(problems) or c.get("status") or "passed"
        checks.append({"id": cid, "check": CHECK_NAMES[cid], "passed": bool(c["passed"]), "detail": detail,
                       "problems": problems})
    cl = a["checks"].get("claims")
    claims = None if cl is None else {
        "found": cl.get("claims_found"), "checked": cl.get("claims_checked"), "ignored": cl.get("claims_ignored"),
        "supported": cl.get("supported"), "unsupported_count": cl.get("unsupported_count", 0),
        "unsupported": list(cl.get("unsupported", []))[:25], "forbidden_phrases": cl.get("forbidden_phrases", []),
        "missing_required": cl.get("missing_required", [])}
    return {"version": a["version"], "passed": a["passed"], "status": "passed" if a["passed"] else "failed",
            "failed_checks": a["failed_checks"], "unsupported_claim_rate": a.get("unsupported_claim_rate"),
            "checks": checks, "claims": claims, "summary": a.get("summary", "")}


def review(result: dict, html: Optional[str], evaluation: Optional[dict]) -> dict:
    """The Trust Agent over a stored run and its report text, in the review_run shape."""
    agent = _m2("services.trust.agent")
    if agent is not None and callable(getattr(agent, "review_run", None)):
        return agent.review_run(result, report_html=html, evaluation=evaluation)
    from services.trust import claims
    return _normalise(claims.audit(result, html or "", evaluation))


def evaluation_or_none() -> Optional[dict]:
    try:
        from services.trust import evaluation
        return evaluation.cached() or {}
    except Exception:
        return {}
