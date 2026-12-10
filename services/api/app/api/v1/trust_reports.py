"""Trust and validation, and decision reports (blueprint 7.8, 8.11, 8.12, 15.1)."""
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

router = APIRouter()

KNOWN_LIMITATIONS = [
    "Personas are built from published aggregates (HIECS 2021/22, Census 2017, Arab Barometer), not survey microdata.",
    "Sample selection is calibrated against national targets, also for single-governorate samples.",
    "Money values are 2021/22 survey values adjusted with CAPMAS CPI; inflation adjustment does not update behaviour.",
    "The social network is modelled; no measured Egyptian network is used.",
    "Willingness to pay is not calibrated against real purchases.",
    "Modelled conversion uses an assumed intent-to-purchase rate; actual purchases need real sales or field data.",
    "No hold-out benchmark has been run yet, so no accuracy figure exists.",
]


# ------------------------------------------------------------------ trust
@router.get("/trust/overview", response_model=S.TrustOverview, tags=["trust"])
def trust_overview(s: Session = Depends(session)):
    nb = s.scalar(select(func.count()).select_from(M.Benchmark))
    ne = s.scalar(select(func.count()).select_from(M.ValidationResult))
    return S.TrustOverview(
        data=coverage(), benchmarks=nb, evaluations=ne,
        benchmark_status="not yet measured: no hold-out benchmark has been run (tasks M2-09, M2-10)" if ne == 0
        else f"{ne} evaluations stored",
        confidence_rubric="v1, docs/methodology/confidence.md (capped at moderate until a benchmark exists)",
        known_limitations=KNOWN_LIMITATIONS)


@router.get("/trust/benchmarks", response_model=list[S.Benchmark], tags=["trust"])
def benchmarks(s: Session = Depends(session)):
    return list_(s, S.Benchmark, order_by="question_id")


@router.get("/trust/benchmarks/{benchmark_id}", response_model=S.Benchmark, tags=["trust"])
def benchmark(benchmark_id: str, s: Session = Depends(session)):
    return must_get(s, S.Benchmark, benchmark_id)


@router.post("/trust/evaluations", status_code=501, tags=["trust"],
             responses={501: {"description": "Evaluation runner not built yet (task M2-10)"}})
def run_evaluation():
    raise HTTPException(501, "The evaluation runner is task M2-10. No evaluation has been run, so no accuracy number exists.")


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


@router.post("/runs/{run_id}/reports", response_model=S.Report, status_code=201, tags=["reports"])
def create_report(run_id: str, s: Session = Depends(session)):
    """Decision report built only from stored results (services/reporting, M1-11)."""
    run = must_get(s, S.SimulationRun, run_id)
    html = _report_html(s, run_id)
    sections = [S.ReportSection(number=int(n), title=t, html=body.strip()) for n, t, body in SECTION.findall(html)]
    rid = new_id("rep")
    report = S.Report(id=rid, study_id=run.study_id, run_id=run_id, sections=sections,
                      storage_location=f"/api/v1/reports/{rid}/download", created_at=now())
    save(s, report)
    audit(s, "report.create", "report", rid, run_id=run_id)
    return report


@router.get("/reports/{report_id}", response_model=S.Report, tags=["reports"])
def get_report(report_id: str, s: Session = Depends(session)):
    return must_get(s, S.Report, report_id)


MEDIA = {"xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


@router.get("/reports/{report_id}/download", tags=["reports"],
            responses={200: {"content": {"text/html": {}, **{m: {} for m in MEDIA.values()}}},
                       501: {"description": "PDF export not built yet (task M1-12)"}})
def download_report(report_id: str, format: str = "html", s: Session = Depends(session)):
    """html: the 15-section report. xlsx / pptx: workbook and slides built from the run's stored results (M1-13)."""
    report = must_get(s, S.Report, report_id)
    if format in ("html", "xlsx", "pptx"):
        audit(s, "report.download", "report", report_id, format=format)  # exports are audited (blueprint 11.3)
    if format == "html":
        return HTMLResponse(_report_html(s, report.run_id))
    if format in MEDIA:
        from services.reporting import exports
        f = exports.gather(s, report.run_id)
        data = exports.to_xlsx(f) if format == "xlsx" else exports.to_pptx(f, KNOWN_LIMITATIONS)
        return Response(data, media_type=MEDIA[format],
                        headers={"Content-Disposition": f'attachment; filename="{report_id}.{format}"'})
    if format == "pdf":
        raise HTTPException(501, "Server-side PDF export is task M1-12; open the HTML report and use the browser's Print to PDF.")
    raise HTTPException(422, "format must be html, xlsx, pptx or pdf")
