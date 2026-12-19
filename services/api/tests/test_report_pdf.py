"""Issue #86: GET /reports/{id}/download?format=pdf renders the report on the server (WeasyPrint), audited, with
the simulated notice on every page; 501 with the reason where WeasyPrint or Pango is missing. Nothing is fetched."""
import io
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1.deps import database, set_database
from services.api.app.db import Database, list_
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study
from services.reporting import pdf

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'pdf.sqlite'}").migrate())
    yield
    set_database(None)


def _report():
    sid = ready_study(n=20)
    rid = ok(c.post(f"{V1}/studies/{sid}/runs", json={"engine": "rules"}), 202)["id"]
    return ok(c.post(f"{V1}/runs/{rid}/reports"), 201)["id"]


def _pdf_events():
    with database().session() as s:
        return [e for e in list_(s, S.AuditEvent) if e.action == "report.download" and e.metadata.get("format") == "pdf"]


def test_unavailable_is_501_with_the_reason(monkeypatch):
    rep = _report()

    def nope(*a, **k):
        raise pdf.PdfUnavailable("Pango not found (OSError)")
    monkeypatch.setattr(pdf, "html_to_pdf", nope)
    r = c.get(f"{V1}/reports/{rep}/download", params={"format": "pdf"})
    assert r.status_code == 501 and "Pango not found" in r.json()["detail"] and "Print to PDF" in r.json()["detail"]


def test_success_headers_and_audit(monkeypatch):
    rep = _report()
    seen = {}

    def fake(html, *, title, run_id):
        seen.update(html=html, title=title)
        return b"%PDF-1.7 fake"
    monkeypatch.setattr(pdf, "html_to_pdf", fake)
    r = c.get(f"{V1}/reports/{rep}/download", params={"format": "pdf"})
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == f'attachment; filename="{rep}.pdf"' and r.content.startswith(b"%PDF")
    assert seen["title"].startswith("Decision report (simulated): ") and "<section>" in seen["html"]
    assert "trust-review" in seen["html"]  # the same Trust Agent notice as the HTML download
    assert len(_pdf_events()) == 1


def test_available_reports_a_missing_library(monkeypatch):
    import builtins
    real = builtins.__import__

    def no_weasy(name, *a, **k):
        if name == "weasyprint":
            raise ImportError("no")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", no_weasy)
    assert pdf.available() == (False, "WeasyPrint not installed")


def test_fetcher_refuses_every_url_but_data():
    for url in ("file:///etc/passwd", "http://169.254.169.254/latest", "https://example.com/x.png", "img.png"):
        with pytest.raises(ValueError):
            pdf.refuse_urls(url)


@pytest.mark.skipif(not pdf.available()[0], reason="WeasyPrint or Pango not installed")
def test_local_files_are_never_read(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET-12345")
    data = pdf.html_to_pdf(f'<p>x</p><img src="file://{secret}"><link rel="stylesheet" href="file://{secret}">',
                           title="t", run_id="r")
    assert data.startswith(b"%PDF-") and b"TOPSECRET" not in data


@pytest.mark.skipif(not pdf.available()[0], reason="WeasyPrint or Pango not installed")
def test_real_pdf_has_every_section_and_the_notice_on_every_page():
    rep = _report()
    r = c.get(f"{V1}/reports/{rep}/download", params={"format": "pdf"})
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    pypdf = pytest.importorskip("pypdf")
    reader = pypdf.PdfReader(io.BytesIO(r.content))
    assert len(reader.pages) >= 3
    pages = [p.extract_text() or "" for p in reader.pages]
    text = " ".join(" ".join(p.split()) for p in pages)
    for title in S.REPORT_SECTIONS:
        assert title in text, title
    assert all("Simulated reactions for screening" in " ".join(p.split()) for p in pages)
    assert reader.metadata.title.startswith("Decision report (simulated)") and not reader.metadata.author
