"""Issue #84 / F13: with the web export mounted at /, a miss under /api answers in JSON (404, or 405 with Allow),
never with the site's HTML 404 page; non-API paths keep the static site's behaviour."""
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from services.api.app.main import mount_ui


def _client(tmp_path):
    app = FastAPI()

    @app.get("/api/meta")
    def meta():
        return {"ok": True}

    @app.post("/api/v1/runs/{rid}/futures")
    def futures(rid: str):
        return {"rid": rid}

    @app.get("/api/runs/{rid}")
    def run(rid: int):
        return {"rid": rid}

    inner, outer = APIRouter(), APIRouter(prefix="/api/v2")  # nested include_router, like /api/v1

    @inner.put("/things/{tid}")
    def put_thing(tid: str):
        return {"tid": tid}

    outer.include_router(inner)
    app.include_router(outer)

    w = tmp_path / "out"
    (w / "live").mkdir(parents=True)
    (w / "index.html").write_text("<html>home</html>")
    (w / "live" / "index.html").write_text("<html>live</html>")
    (w / "404.html").write_text("<html>not found</html>")
    mount_ui(app, web=w)
    return TestClient(app)


def test_unknown_api_paths_are_json_404(tmp_path):
    c = _client(tmp_path)
    for path in ("/api/health", "/api", "/api/", "/api/v1/nothing/here"):
        r = c.get(path)
        assert r.status_code == 404, path
        assert r.headers["content-type"].startswith("application/json"), path
        assert r.json() == {"detail": "Not Found"}, path
    assert c.post("/api/health").json() == {"detail": "Not Found"}


def test_wrong_method_is_json_405_with_allow(tmp_path):
    c = _client(tmp_path)
    r = c.get("/api/v1/runs/x/futures")
    assert r.status_code == 405 and r.json() == {"detail": "Method Not Allowed"}
    assert r.headers["allow"] == "POST"
    r = c.get("/api/v2/things/7")  # a route inside nested routers
    assert r.status_code == 405 and r.headers["allow"] == "PUT"
    r = c.delete("/api/meta")
    assert r.status_code == 405 and set(r.headers["allow"].split(", ")) >= {"GET"}


def test_real_routes_and_site_are_unchanged(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/meta").json() == {"ok": True}
    assert c.post("/api/v1/runs/x/futures").json() == {"rid": "x"}
    assert c.put("/api/v2/things/7").json() == {"tid": "7"}
    assert c.get("/api/runs/abc").status_code == 422  # the route matched; FastAPI's validation error stands
    assert c.get("/live/").text == "<html>live</html>"
    r = c.get("/nope")
    assert r.status_code == 404 and "not found" in r.text and "text/html" in r.headers["content-type"]
    for path in ("/apis/x", "/api-docs"):  # not API paths: the static site answers
        assert "text/html" in c.get(path).headers["content-type"], path
