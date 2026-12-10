"""Run the reference study and cache it as the video fallback (from the repo root):
    python -m scripts.make_demo [--engine llm|rules]"""
import json
import shutil
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from services.api.app import main as A

ROOT = Path(__file__).resolve().parents[1]
engine = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else "auto"
c = TestClient(A.app)
r = c.post("/api/study", json={
    "engine": engine,
    "business_question": "Which delivery offer should we launch with in Dakahlia?",
    "scenarios": [
        {"name": "Baseline: 10 EGP fee", "price": 10},
        {"name": "Lower fee: 5 EGP", "price": 5},
        {"name": "Launch promo: 30% off the fee", "price": 10, "discount_pct": 30,
         "message": "أول شهر خصم 30% على التوصيل"},
        {"name": "Phone/WhatsApp ordering, 10 EGP", "price": 10, "channel": "delivery"},
    ]})
r.raise_for_status()
run = r.json()
run["meta"] = c.get("/api/meta").json()
run.pop("run_id", None)
out = ROOT / "services" / "api" / "demo_run.json"
out.write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
shutil.copy(out, ROOT / "packages" / "api-client" / "fixtures" / "demo_run.json")  # offline fallback of the web app
v = run["variants"]
print(run["engine"], [x["summary"]["final"] for x in v], [len(x["summary"]["switched"]) for x in v])
