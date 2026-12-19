"""Issue #82 / F09: round statistics, round events and the report keep stated intent (intent >= 4) and interest
(interest score >= 0.5, or intent >= 3 without a score) separate; interested_pct is a deprecated alias."""
import json
import os

os.environ["SES_ENGINE"] = "rules"
os.environ.setdefault("SES_DB", "/tmp/ses_test.sqlite")

import pytest
from fastapi.testclient import TestClient

from services.api.app import schemas as S
from services.api.app.api.v1.deps import database, set_database
from services.api.app.api.v1.runner import round_shares
from services.api.app.db import Database, list_
from services.api.app.main import app
from services.api.tests.test_api_v1 import V1, ok, ready_study
from services.reporting.report import build_report

c = TestClient(app)


@pytest.fixture(autouse=True)
def db(tmp_path):
    set_database(Database(f"sqlite:///{tmp_path / 'rs.sqlite'}").migrate())
    yield
    set_database(None)


@pytest.fixture()
def run():
    sid = ready_study(n=20)
    return ok(c.get(f"{V1}/runs/{ok(c.post(f'{V1}/studies/{sid}/runs', json={'engine': 'rules'}), 202)['id']}"))


def test_round_shares_all_none_and_mixed_scores():
    scored = round_shares([5, 4, 3, 1], [0.9, 0.2, 0.6, 0.1])
    assert scored == {"stated_intent_pct": 50.0, "interest_pct": 50.0, "interest_method": "interest_score>=0.5",
                      "interested_pct": 50.0}
    unscored = round_shares([5, 4, 3, 1], [None] * 4)
    assert unscored["interest_pct"] == 75.0 and unscored["interest_method"] == "intent>=3"
    mixed = round_shares([5, 4, 3, 1], [0.9, None, 0.6, 0.1])  # mixed: fallback for the whole group
    assert mixed["interest_method"] == "intent>=3" and mixed["interest_pct"] == 75.0
    assert round_shares([], [])["stated_intent_pct"] == 0  # guarded


def test_social_rounds_match_stored_states_and_final_measures(run):
    rid = run["id"]
    rounds = ok(c.get(f"{V1}/runs/{rid}/social"))["rounds"]
    with database().session() as s:
        states = list_(s, S.OpinionState, run_id=rid)
    assert states and all(o.interest is not None for o in states)  # rules engine stores the score
    for r in rounds:
        xs = [o for o in states if o.scenario_id == r["scenario_id"] and o.round_number == r["round_number"]]
        assert r["stated_intent_pct"] == r["interested_pct"] == round(100 * sum(o.stated_intent >= 4 for o in xs) / len(xs), 1)
        assert r["interest_method"] == "interest_score>=0.5"
        assert r["interest_pct"] == round(100 * sum(o.interest >= 0.5 for o in xs) / len(xs), 1)
    results = {x["scenario_id"]: x for x in ok(c.get(f"{V1}/runs/{rid}/summary"))["scenario_results"]}
    for sid, res in results.items():
        final = max((r for r in rounds if r["scenario_id"] == sid), key=lambda r: r["round_number"])
        xs = [o for o in states if o.scenario_id == sid and o.round_number == final["round_number"]]
        # measures round to whole points (analysis._pct); same definitions on the same agents
        assert res["measures"]["stated_intent_pct"]["value"] == round(100 * sum(o.stated_intent >= 4 for o in xs) / len(xs))
        assert res["measures"]["interest_pct"]["value"] == round(100 * sum(o.interest >= 0.5 for o in xs) / len(xs))
        assert abs(final["stated_intent_pct"] - res["measures"]["stated_intent_pct"]["value"]) <= 0.5
        assert abs(final["interest_pct"] - res["measures"]["interest_pct"]["value"]) <= 0.5


def test_snapshot_and_round_events_carry_both_measures(run):
    rid, sid = run["id"], run["scenario_ids"][0]
    stats = ok(c.get(f"{V1}/runs/{rid}/snapshot", params={"scenario_id": sid, "round_number": 0}))["stats"]
    assert {"stated_intent_pct", "interest_pct", "interest_method", "interested_pct"} <= set(stats)
    text = c.get(f"{V1}/runs/{rid}/events").text
    events = [json.loads(line[6:]) for line in text.splitlines() if line.startswith("data: ")]
    done = [e for e in events if e["type"] == "round_completed"]
    assert done and all({"stated_intent_pct", "interest_pct", "interest_method"} <= set(e["payload"]) for e in done)
    assert all(e["payload"]["interested_pct"] == e["payload"]["stated_intent_pct"] for e in done)


def test_report_labels_stated_intent_not_interest():
    from pathlib import Path
    demo = json.loads((Path(__file__).resolve().parents[1] / "demo_run.json").read_text(encoding="utf-8"))
    html = build_report(demo)
    assert "Interested by round" not in html
    assert "Stated intent (would buy, intent &gt;= 4) by round" in html and "Interest by round" in html
    assert "Stated intent (intent &gt;= 4) by segment" in html
    per_round = demo["variants"][0]["summary"]["herding"]["per_round"]
    if not all(r.get("interest_pct") is not None for r in per_round):  # engine keys arrive with #97
        assert "not recorded" in html


def test_engine_rows_with_only_the_old_name_still_validate():
    """services/simulation/social/metrics.round_stats sends interested_pct only until #97."""
    r = S.RoundStat.model_validate({"scenario_id": "S0", "round_number": 0, "mean_intent": 3.1, "intent_sd": 1.0,
                                    "interested_pct": 40.0, "changed": 0})
    assert r.stated_intent_pct == 40.0 and r.interest_pct is None and r.interest_method is None
