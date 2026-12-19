"""Trust and validation, and decision reports (blueprint 7.8, 8.11, 8.12, 15.1)."""
import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from services.api.app import schemas as S
from services.api.app.db import list_, save
from services.api.app.db import models as M

from .deps import audit, must_get, new_id, now, session
from .population import coverage

log = logging.getLogger("ses")
router = APIRouter()

KNOWN_LIMITATIONS = [
    "Personas are built from published aggregates (HIECS 2021/22, Census 2017, Arab Barometer), not survey microdata.",
    "Sample selection is calibrated against national targets, also for single-governorate samples.",
    "Money values are 2021/22 survey values adjusted with CAPMAS CPI; inflation adjustment does not update behaviour.",
    "The social network is modelled; no measured Egyptian network is used.",
    "Willingness to pay is not calibrated against real purchases.",
    "Modelled conversion uses an assumed intent-to-purchase rate; actual purchases need real sales or field data.",
]


def m2_benchmark() -> dict | None:
    """The hold-out benchmark result from the Trust & Validation Center (M2-09/M2-10), or None if unavailable."""
    try:  # the same sources the Trust Center uses, without its repository checks (which need a git checkout)
        from services.population import sampling
        from services.trust import benchmarks, confidence, evaluation
        ev = evaluation.cached()
        if not ev:
            return None
        h, b = ev["headline"], benchmarks.split_card()
        return {"mae_pts": round(100 * h["mean_absolute_error"], 1), "within": h["within_tolerance"],
                "scored": b["questions_scorable"], "total": b["questions_total"],
                "ceiling": confidence.ceiling(ev, sampling.available_method()[0]), "rubric": confidence.RUBRIC_VERSION}
    except Exception:
        return None


def benchmark_sentence(bm: dict | None) -> str:
    if bm is None:
        return "no hold-out benchmark result is available"
    return (f"hold-out benchmark error {bm['mae_pts']:g} points, {bm['within']} of {bm['scored']} scored questions inside "
            f"the survey's margin of error (Arab Barometer IX Egypt, not used to build personas)")


# ------------------------------------------------------------------ trust
@router.get("/trust/overview", response_model=S.TrustOverview, tags=["trust"])
def trust_overview(s: Session = Depends(session)):
    """Summary for the platform; the full Trust & Validation Center is GET /api/v1/trust/center (M2-13)."""
    bm = m2_benchmark()
    ne = s.scalar(select(func.count()).select_from(M.ValidationResult))
    cap = (bm or {}).get("ceiling", {})
    return S.TrustOverview(
        data=coverage(), benchmarks=(bm or {}).get("total", 0), evaluations=ne,
        benchmark_status=benchmark_sentence(bm) + "; details at /api/v1/trust/center",
        confidence_rubric=(f"{(bm or {}).get('rubric', 'v2')}, docs/methodology/confidence.md; capped at "
                           f"{cap.get('cap', 'moderate')}: " + "; ".join(cap.get("reasons", []))),
        known_limitations=KNOWN_LIMITATIONS + [f"Accuracy against real answers is modest: {benchmark_sentence(bm)}."])


@router.get("/trust/benchmarks", response_model=list[S.Benchmark], tags=["trust"])
def benchmarks(s: Session = Depends(session)):
    return list_(s, S.Benchmark, order_by="question_id")


@router.get("/trust/benchmarks/{benchmark_id}", response_model=S.Benchmark, tags=["trust"])
def benchmark(benchmark_id: str, s: Session = Depends(session)):
    return must_get(s, S.Benchmark, benchmark_id)


@router.post("/trust/evaluations", tags=["trust"])
def run_evaluation():
    """Re-run the hold-out benchmark with default settings (same as POST /api/v1/trust/evaluations/run)."""
    from services.trust import evaluation
    return evaluation.run(n=400, seed=7, repeats=3, store=False)


# ------------------------------------------------------------------ reports
SECTION = re.compile(r"<section><h2>(\d+)\. (.*?)</h2>(.*?)</section>", re.S)


def _report_html(s, run_id) -> str:
    from services.api.app import main as legacy  # lazy: main imports this router
    from services.reporting.report import build_report
    row = s.get(M.SimulationRun, run_id)
    if row is None:
        raise HTTPException(404, f"Run '{run_id}' not found")
    if row.payload:  # stored with the run, so any server instance can build the report
        return build_report({**row.payload, "run_id": row.payload.get("run_id") or row.legacy_run_id})
    if row.legacy_run_id is None:
        raise HTTPException(409, "This run has no stored engine payload to build a report from")
    return build_report({**legacy.run(row.legacy_run_id), "run_id": row.legacy_run_id})


def snapshot_trust_status(s, run_id) -> dict | None:
    """Store the trust status with the run before its report is built (issue #77), so the report text and the Trust
    Agent read the same numbers and the report stays reproducible. Runs without a stored payload: None."""
    from services.orchestrator.trust import trust_status
    row = s.get(M.SimulationRun, run_id)
    if row is None or not row.payload:
        return None
    if not row.payload.get("trust_status"):
        row.payload = {**row.payload, "trust_status": trust_status()}  # reassign: JSON columns track assignment
        s.flush()
    return row.payload["trust_status"]


def review_report(s, run_id, html: str) -> dict | None:
    """The Trust Agent over the stored result and the report text (review_run shape); None if it raised."""
    from services.orchestrator.trust import evaluation_or_none, review
    from .runs import _run_payload
    try:
        return review(_run_payload(s, run_id), html, evaluation_or_none())
    except Exception:
        log.exception("Trust Agent review failed")
        return None


def to_trust_review(r: dict | None) -> S.TrustReview | None:
    if r is None:
        return None
    unsupported = [{k: u.get(k) for k in ("value", "unit", "context")} for u in ((r.get("claims") or {}).get("unsupported") or [])][:25]
    return S.TrustReview(passed=bool(r["passed"]), unsupported_claim_rate=r.get("unsupported_claim_rate"),
                         failed_checks=list(r.get("failed_checks") or []), unsupported_claims=unsupported,
                         version=str(r.get("version") or "unknown"), reviewed_at=now())


_UNSET = object()


@router.post("/runs/{run_id}/reports", response_model=S.Report, status_code=201, tags=["reports"])
def create_report(run_id: str, s: Session = Depends(session)):
    """Decision report built only from stored results (services/reporting, M1-11), reviewed by the Trust Agent
    (issue #77): a report that fails the review is stored with trust_review.passed = false and shown as not final."""
    return make_report(run_id, s)


def make_report(run_id: str, s, review=_UNSET) -> S.Report:
    """create_report as a function; the pipeline passes the review it already ran (None = the agent raised)."""
    run = must_get(s, S.SimulationRun, run_id)
    snapshot_trust_status(s, run_id)
    html = _report_html(s, run_id)
    if review is _UNSET:
        review = review_report(s, run_id, html)
    sections = [S.ReportSection(number=int(n), title=t, html=body.strip()) for n, t, body in SECTION.findall(html)]
    rid = new_id("rep")
    report = S.Report(id=rid, study_id=run.study_id, run_id=run_id, sections=sections,
                      storage_location=f"/api/v1/reports/{rid}/download", trust_review=to_trust_review(review),
                      created_at=now())
    save(s, report)
    audit(s, "report.create", "report", rid, run_id=run_id)
    return report


@router.get("/reports/{report_id}", response_model=S.Report, tags=["reports"])
def get_report(report_id: str, s: Session = Depends(session)):
    return must_get(s, S.Report, report_id)


def with_trust_notice(html: str, tr: S.TrustReview | None) -> str:
    """A banner before the 15 sections when the report is not final, or a footer after them when it passed."""
    if tr is not None and tr.passed:
        foot = (f"<p class='note' id='trust-review'>Trust Agent review passed (version {_esc(tr.version)}): every "
                f"number traces to a stored result. Simulated results for screening.</p>")
        return html.replace("</body>", foot + "</body>", 1)
    if tr is None:
        msg = "Not reviewed: the Trust Agent has not reviewed this report. Simulated results for screening."
    else:
        n = len(tr.unsupported_claims)
        msg = (f"Not final: this report failed the Trust Agent review ({n} unsupported claim{'s' if n != 1 else ''}; "
               f"failed: {', '.join(tr.failed_checks) or 'none listed'}). Simulated results for screening.")
    banner = (f"<div role='alert' id='trust-review' style='border:2px solid #b42318;background:#fef3f2;padding:10px;"
              f"margin:12px 0'><b>{_esc(msg)}</b></div>")
    return html.replace("<body>", "<body>" + banner, 1) if "<body>" in html else banner + html


def _esc(x) -> str:
    import html as _h
    return _h.escape(str(x))


MEDIA = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


@router.get("/reports/{report_id}/download", tags=["reports"],
            responses={200: {"content": {"text/html": {}, "application/pdf": {}, **{m: {} for m in MEDIA.values()}}},
                       501: {"description": "PDF export is not available on this server (WeasyPrint or Pango missing)"}})
async def download_report(report_id: str, format: str = "html", s: Session = Depends(session)):
    """html: the 15-section report. pdf: the same report rendered on the server (issue #86). xlsx / pptx: workbook
    and slides built from the run's stored results (M1-13)."""
    report = must_get(s, S.Report, report_id)
    if format in ("html", "xlsx", "pptx", "pdf"):
        audit(s, "report.download", "report", report_id, format=format)  # exports are audited (blueprint 11.3)
    if format == "html":
        return HTMLResponse(with_trust_notice(_report_html(s, report.run_id), report.trust_review))
    if format in MEDIA:
        from services.reporting import exports
        f = exports.gather(s, report.run_id)
        data = exports.to_xlsx(f) if format == "xlsx" else exports.to_pptx(f, KNOWN_LIMITATIONS)
        return Response(data, media_type=MEDIA[format],
                        headers={"Content-Disposition": f'attachment; filename="{report_id}.{format}"'})
    if format == "pdf":
        from starlette.concurrency import run_in_threadpool
        from services.reporting import pdf
        html = with_trust_notice(_report_html(s, report.run_id), report.trust_review)  # same banner as the HTML
        product = (s.get(M.SimulationRun, report.run_id).request or {}).get("product") or "report"
        try:
            data = await run_in_threadpool(pdf.html_to_pdf, html, title=f"Decision report (simulated): {product}",
                                           run_id=report.run_id)
        except pdf.PdfUnavailable as e:
            raise HTTPException(501, f"PDF export is not available on this server ({e}). Open the HTML report and "
                                     "use the browser's Print to PDF.")
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{report_id}.pdf"'})
    raise HTTPException(422, "format must be html, xlsx, pptx or pdf")
