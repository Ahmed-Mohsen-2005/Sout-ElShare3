"""M1-13 exports: Excel and PowerPoint from stored results, labelled simulated, numbers equal to the stored ones."""
import io
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation

from services.api.app.api.v1.deps import set_database
from services.api.app.db import Database
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'x.sqlite'}").migrate())
    yield
    set_database(None)


@pytest.fixture()
def report():
    sid = ready_study(n=30)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    rep = ok(c.post(f"{V1}/runs/{rid}/reports"), 201)
    return rep["id"], ok(c.get(f"{V1}/runs/{rid}/summary"))


def test_xlsx_matches_stored_results(report):
    rep_id, summary = report
    r = c.get(f"{V1}/reports/{rep_id}/download", params={"format": "xlsx"})
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"] and "attachment" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["About", "Scenarios", "Segments", "Pricing", "Objections", "Persona facts", "Data sources", "Recommendations"]
    assert all("Simulated" in wb[name]["A1"].value for name in wb.sheetnames)
    ws = wb["Scenarios"]
    header = [c.value for c in ws[2]]
    stated = [row[header.index("Stated intent %")] for row in ws.iter_rows(min_row=3, values_only=True)]
    assert stated == [x["measures"]["stated_intent_pct"]["value"] for x in summary["scenario_results"]]
    statuses = [row[header.index("Purchases status")] for row in ws.iter_rows(min_row=3, values_only=True)]
    assert statuses == ["missing"] * 3
    facts = list(wb["Persona facts"].iter_rows(min_row=3, values_only=True))
    assert facts and all(f[4] in ("published", "derived", "assumption") and f[5] for f in facts)


def test_pptx_has_the_slides_and_simulated_footer(report):
    rep_id, summary = report
    r = c.get(f"{V1}/reports/{rep_id}/download", params={"format": "pptx"})
    assert r.status_code == 200 and "presentationml" in r.headers["content-type"]
    prs = Presentation(io.BytesIO(r.content))
    assert len(prs.slides) == 7
    texts = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
    assert all("Simulated consumer reactions" in t for t in texts)
    table = next(sh.table for sh in prs.slides[1].shapes if sh.has_table)
    assert table.cell(1, 2).text == str(summary["scenario_results"][0]["measures"]["stated_intent_pct"]["value"])


def test_other_formats(report):
    rep_id, _ = report
    from services.reporting import pdf  # 200 PDF where WeasyPrint and Pango exist, else 501 naming the reason (#86)
    got = c.get(f"{V1}/reports/{rep_id}/download", params={"format": "pdf"})
    assert (got.status_code, got.headers["content-type"]) == (200, "application/pdf") if pdf.available()[0] else \
        got.status_code == 501 and "Print to PDF" in got.json()["detail"]
    assert c.get(f"{V1}/reports/{rep_id}/download", params={"format": "docx"}).status_code == 422
    assert c.get(f"{V1}/reports/{rep_id}/download").headers["content-type"].startswith("text/html")
