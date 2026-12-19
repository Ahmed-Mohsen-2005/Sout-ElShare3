"""Store a run of the current engine (the POST /api/study payload) as v1 rows, and replay it.

Mapping rules: values are copied, never re-derived. A score the engine does not produce (interest,
awareness, sentiment) stays null; it is not computed from intent. Every object passes its schema before
it is written.
"""
import hashlib
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from services.api.app import schemas as S

from . import repository as repo
from .session import ROOT

PROCESSED = ROOT / "data" / "processed"
WTP_METHOD = {"rules": "bisection on the rules utility: highest price at which intent stays >= 4",
              "llm": "stated by the LLM consumer agent, uncalibrated"}
OFFER_FIELDS = set(S.Offer.model_fields)
OBJECTIONS = set(S.StructuredResponse.model_fields["objections"].annotation.__args__[0].__args__)


def dataset_version() -> str:
    """Checksum of every engine input file, so a replay can tell whether the data changed."""
    h = hashlib.sha256()
    for p in sorted(PROCESSED.glob("*.json")):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return f"processed@{h.hexdigest()[:12]}"


def _profile(p):
    """Legacy persona dict -> PersonaProfile."""
    return S.PersonaProfile(
        gender=p["gender"], age=p["age"], governorate=p["gov"], governorate_name=p["gov_name"], stratum=p["stratum"],
        urban=p["urban"], place=p["place"], household_size=p["hh_size"], children=p["children"],
        expenditure_quintile=p["quintile"], per_capita_exp_2122=p["pc_exp_2122"], household_exp_now=p["hh_exp_now"],
        category_budget_now=p["cat_budget"], food_share=p["food_share"], food_insecure=p["food_insecure"],
        internet=p["internet"], online_daily=p["online_daily"], news_source=p["news"], occupation=p["occupation"],
        employed=p["employed"])


def persona_from_legacy(p) -> S.Persona:
    return S.Persona(id=p["id"], synthetic_name=p["name"], profile=_profile(p), facts=p["facts"],
                     initial_state=S.PersonaState(social_links=p.get("friends", [])))


def _reaction(run_id, sid, rnd, r, engine, unit):
    used_llm = engine == "llm" and "engine_note" not in r
    flags = [r["engine_note"]] if "engine_note" in r else []
    uncertainty = ["willingness_to_pay_not_directly_observed"]
    if engine == "llm" and rnd > 0:
        uncertainty.append("round_engine_not_recorded: a round update may come from the rules model")
    sr = S.StructuredResponse(
        intent=r["intent"], stated_purchase_intent=r["decision"],
        willingness_to_pay=S.WillingnessToPay(value=max(0.0, float(r["wtp_egp"])), unit=unit,
                                              method=WTP_METHOD["llm" if used_llm else "rules"]),
        objections=[r["objection"]] if r["objection"] in OBJECTIONS else [],
        shares_with_friends=bool(r["shares_with_friends"]), influenced_by=list(r.get("influenced_by") or []),
        evidence_status="model_generated" if used_llm else "rules_generated", uncertainty_flags=uncertainty)
    return S.AgentReaction(id=f"{run_id}:{sid}:{rnd}:{r['agent_id']}", run_id=run_id, scenario_id=sid,
                           persona_id=r["agent_id"], round_number=rnd, structured_response=sr,
                           generated_explanation=r["reason"], explanation_engine="llm" if used_llm else "rules",
                           evidence_flags=flags)


def _results(run_id, sid, sm, unit):
    out = []
    n = sm["n"]

    def add(metric, value, method, segment="all", k=n, unit_="pct", status="derived", interval=None):
        out.append(S.AnalysisResult(id=f"{run_id}:{sid}:{metric}:{segment}", run_id=run_id, scenario_id=sid,
                                    metric_name=metric, segment_key=segment, metric_value=value, unit=unit_, n=k,
                                    uncertainty=interval, method=method, status=status))

    ci = sm.get("interested_ci")
    interval = S.Interval(lower=ci[0], upper=ci[1], method="bootstrap, 500 resamples") if ci else None
    for key, m in sm["measures"].items():
        add(key, m["value"], m["method"], unit_="count" if key == "actual_purchases" else "pct", status=m["status"],
            interval=interval if key == "stated_intent_pct" else None)
    for dim, segs in sm["segments"].items():
        for seg in segs:
            add("stated_intent_pct", seg["interested_pct"], "share of agents in the segment with intent >= 4 (final round)",
                segment=f"{dim}={seg['segment']}", k=seg["n"])
    for pt in sm["price_curve"]:
        add(f"accept_pct@{pt['price']:g}", pt["accept_pct"], "share of agents whose willingness to pay is >= this price")
    add("median_wtp_egp", sm["median_wtp"], f"median willingness to pay among agents who would pay anything ({unit})", unit_="egp")
    res = S.ScenarioResult(scenario_id=sid, n=n, measures=sm["measures"], stated_intent_interval=interval,
                           stability=sm.get("stability"), confidence=sm["confidence"])
    return out, res


def import_legacy_run(s: Session, result: dict, run_id: str | None = None, study_id: str | None = None,
                      scenario_ids: list[str] | None = None) -> str:
    """Write one /api/study result as v1 rows. Returns the run id.
    With `scenario_ids` (one per variant, in order) the run attaches to a study's existing scenarios;
    without them, scenario rows are created from the run's briefs."""
    from services.api.app.versions import run_versions  # lazy: versions imports main
    run_id = run_id or f"run-{uuid.uuid4().hex[:12]}"
    engine, variants, people = result["engine"], result["variants"], result["personas"]
    if scenario_ids is not None and len(scenario_ids) != len(variants):
        raise ValueError("one scenario id per variant")
    sids = scenario_ids or [f"{run_id}:{v['brief']['scenario_id']}" for v in variants]
    now = datetime.now(timezone.utc)

    scenarios = [S.Scenario(id=sid, name=v["brief"]["scenario_name"], is_baseline=i == 0,
                            baseline_id=None if i == 0 else sids[0],
                            offer={k: x for k, x in v["brief"].items() if k in OFFER_FIELDS},
                            changed_variables=v["brief"].get("changed_variables", {}))
                 for i, (sid, v) in enumerate(zip(sids, variants))]
    lv = result["versions"]
    run = S.SimulationRun(
        id=run_id, study_id=study_id, scenario_ids=sids, status="completed", engine=engine, sample_size=len(people),
        rounds=len(variants[0]["rounds"]) - 1, seed=lv["seed"], repeats=lv.get("repeats", 1),
        versions=run_versions(engine, lv["seed"], lv.get("repeats", 1), result.get("engine_versions"), result.get("model"),
                              (result.get("sampling") or {}).get("sampling_meta"),
                              creative=engine == "llm" and bool(result.get("creative"))),  # issue #78
        cost=S.CostMetadata(llm_calls=result.get("llm_calls", 0), llm_fallbacks=result.get("llm_fallbacks", 0),
                            first_error=result.get("llm_first_error")),
        completed_at=now)
    with s.no_autoflush:
        repo.save(s, run, request={**result["study"], "engine": engine}, data_provenance=result.get("run_data", []),
                  population_check=result.get("population_check", []),
                  recommendations=result.get("recommendations", []), legacy_run_id=result.get("run_id"),
                  payload=result,
                  created_at=now)
        if scenario_ids is None:
            repo.save_all(s, scenarios)
        repo.save_all(s, [persona_from_legacy(p).model_copy(update={"study_id": study_id}) for p in people], run_id=run_id)
        pairs = sorted({tuple(sorted((p["id"], f))) for p in people for f in p.get("friends", [])})
        repo.save_all(s, [S.SocialEdge(id=f"{run_id}:{a}~{b}", run_id=run_id, source_persona_id=a, target_persona_id=b,
                                       influence_weight=1.0) for a, b in pairs])
        for sid, v in zip(sids, variants):
            unit = v["brief"]["unit"]
            prev = {}
            reactions, opinions = [], []
            for rnd, rr in enumerate(v["rounds"]):
                for pid, r in rr.items():
                    reactions.append(_reaction(run_id, sid, rnd, r, engine, unit))
                    changed = rnd > 0 and r["intent"] != prev.get(pid)
                    opinions.append(S.OpinionState(
                        id=f"{run_id}:{sid}:{rnd}:{pid}", run_id=run_id, scenario_id=sid, persona_id=pid,
                        round_number=rnd, stated_intent=r["intent"], raw_intent=r.get("raw_intent"), changed=changed,
                        change_reason=r["reason"] if changed else None,
                        influenced_by=list(r.get("influenced_by") or []) if changed else []))
                    prev[pid] = r["intent"]
            results, scenario_result = _results(run_id, sid, v["summary"], unit)
            repo.save_all(s, reactions)
            repo.save_all(s, opinions)
            repo.save_all(s, results)
            repo.save(s, scenario_result, run_id=run_id)
    return run_id


def replay_request(s: Session, run_id: str) -> dict:
    """The exact request that produced the run (seed and engine included): POST it to /api/study to replay."""
    from . import models as M
    row = s.get(M.SimulationRun, run_id)
    if row is None:
        raise KeyError(run_id)
    return dict(row.request)


def version_drift(s: Session, run_id: str, current: dict) -> dict:
    """Versions that differ between the stored run and the current code/data: {field: (stored, current)}."""
    stored = repo.get(s, S.SimulationRun, run_id).versions.model_dump()
    return {k: (stored.get(k), v) for k, v in current.items() if k in stored and stored.get(k) != v}
