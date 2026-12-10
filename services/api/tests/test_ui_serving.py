"""Issue #28 / M4-11: the API serves the Next.js static export (apps/web/out), and API routes always win over pages."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.api.app.main import WEB, mount_ui


def _app(tmp_path, web=True):
    app = FastAPI()

    @app.get("/api/meta")
    def meta():
        return {"ok": True}

    w = tmp_path / "out"
    if web:
        (w / "live").mkdir(parents=True)
        (w / "_next" / "static").mkdir(parents=True)
        (w / "index.html").write_text("<html>home</html>")
        (w / "live" / "index.html").write_text("<html>live</html>")
        (w / "404.html").write_text("<html>not found</html>")
        (w / "_next" / "static" / "app.js").write_text("console.log(1)")
    mount_ui(app, web=w)
    return TestClient(app)


def test_next_export_pages_assets_and_404(tmp_path):
    c = _app(tmp_path)
    assert c.get("/").text == "<html>home</html>"
    assert c.get("/live/").text == "<html>live</html>"
    assert c.get("/live").status_code == 200  # redirected to /live/
    assert c.get("/_next/static/app.js").status_code == 200
    r = c.get("/nope/")
    assert r.status_code == 404 and "not found" in r.text
    assert c.get("/api/meta").json() == {"ok": True}  # API routes win


def test_api_alone_without_any_build(tmp_path):
    c = _app(tmp_path, web=False)
    assert c.get("/").status_code == 404 and c.get("/api/meta").status_code == 200


@pytest.mark.skipif(not WEB.exists(), reason="apps/web/out not built (cd apps/web && npm ci && npm run build)")
def test_real_app_serves_the_built_next_app():
    from services.api.app.main import app
    c = TestClient(app)
    for page in ("/", "/live/", "/scenarios/", "/trust/"):
        r = c.get(page)
        assert r.status_code == 200 and "text/html" in r.headers["content-type"], page
    js = next((WEB / "_next" / "static").rglob("*.js"))
    assert c.get("/" + js.relative_to(WEB).as_posix()).status_code == 200
    assert c.get("/api/meta").json()["governorates"]
    assert c.get("/api/v1/population/coverage").json()["datasets"]
    assert c.get("/nope/").status_code == 404
