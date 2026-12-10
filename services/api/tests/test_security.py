"""M1-19 security baseline: body limit, rate limits on expensive endpoints, headers, checked image uploads."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app.main import app
from services.api.app.security import RateLimiter, is_expensive

c = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


@pytest.fixture(autouse=True)
def uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("SES_UPLOAD_DIR", str(tmp_path / "uploads"))
    yield
    app.state.rate_limiter = RateLimiter(0)


def test_security_headers_on_every_response():
    r = c.get("/api/meta")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"


def test_oversized_body_is_rejected_before_parsing():
    r = c.post("/api/v1/studies", content=b"{" + b" " * 2_100_000 + b"}", headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_rate_limit_applies_to_expensive_endpoints_only():
    app.state.rate_limiter = RateLimiter(2)
    body = {"text": "Grocery app in Cairo, 30 or 15 EGP"}
    assert [c.post("/api/v1/brief", json=body).status_code for _ in range(3)] == [200, 200, 429]
    r = c.post("/api/v1/brief", json=body)
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    assert all(c.get("/api/meta").status_code == 200 for _ in range(5))  # cheap reads are not limited


def test_expensive_endpoint_matching():
    assert is_expensive("POST", "/api/v1/studies/st-1/runs") and is_expensive("POST", "/api/study")
    assert is_expensive("POST", "/api/v1/runs/run-1/retry") and is_expensive("POST", "/api/v1/pipeline")
    assert not is_expensive("GET", "/api/v1/studies/st-1/runs") and not is_expensive("POST", "/api/v1/studies")


def test_limiter_window_slides():
    lim = RateLimiter(1)
    assert lim.check("k", now=0) == 0 and lim.check("k", now=30) > 0 and lim.check("k", now=61) == 0


def test_image_upload_checks_type_bytes_and_size(monkeypatch):
    r = c.post("/api/v1/uploads", content=PNG, headers={"content-type": "image/png"})
    assert r.status_code == 201 and r.json()["media_type"] == "image/png" and r.json()["bytes"] == len(PNG)
    got = c.get(f"/api/v1/uploads/{r.json()['id']}")
    assert got.status_code == 200 and got.content == PNG and got.headers["content-type"] == "image/png"
    assert c.post("/api/v1/uploads", content=JPEG, headers={"content-type": "image/png"}).status_code == 415  # lies about type
    assert c.post("/api/v1/uploads", content=b"<svg onload=alert(1)>", headers={"content-type": "image/svg+xml"}).status_code == 415
    assert c.post("/api/v1/uploads", content=b"MZ\x90\x00", headers={"content-type": "image/jpeg"}).status_code == 415
    monkeypatch.setenv("SES_MAX_UPLOAD_BYTES", "50")
    assert c.post("/api/v1/uploads", content=PNG, headers={"content-type": "image/png"}).status_code == 413
    for path in ("/api/v1/uploads/../../etc/passwd", "/api/v1/uploads/..%2F..%2Fetc%2Fpasswd"):
        assert "root:" not in c.get(path).text  # normalised before routing: never a file outside the upload dir
    from fastapi import HTTPException
    from services.api.app.api.v1.uploads import get_upload
    for bad in ("../../etc/passwd", "up-../../x", "up-" + "0" * 31 + "/"):
        with pytest.raises(HTTPException):
            get_upload(bad)  # only generated ids reach the filesystem
    assert c.get("/api/v1/uploads/up-" + "0" * 32).status_code == 404
