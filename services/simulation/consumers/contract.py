"""Structured reaction contract (task M3-01; blueprint 7.4, 9.4, 14.1).

The engine stores a compact reaction per agent per round (legacy keys plus `scores`, `objections`, ...).
These functions turn it into the shared v1 shapes (services/api/app/schemas: StructuredResponse,
AgentReaction, OpinionState) without re-deriving anything: numbers are copied from the behaviour model
and the explanation is a separate field.
"""
from services.simulation.behavior.model import MODEL_VERSION, OBJECTION_KEYS

WTP_METHOD = f"bisection on behaviour model {MODEL_VERSION}: highest price at which stated intent stays >= 4 (uncalibrated)"
BASE_FLAGS = ["willingness_to_pay_not_directly_observed", "behavioural_coefficients_uncalibrated"]


def _wtp(r, unit):
    return {"value": max(0.0, float(r["wtp_egp"])), "currency": "EGP", "unit": unit, "confidence": "low",
            "method": WTP_METHOD,
            "evidence": ["persona category budget and price sensitivity (persona facts)", "offer price, unit and reference price"],
            "calibration_status": "uncalibrated"}


def structured_response(r, unit):
    """Compact reaction -> StructuredResponse dict. Fields the engine did not model stay null."""
    s = r.get("scores") or {}
    objections = r.get("objections")
    if objections is None:  # reaction from behavioural model 1 (single objection key)
        objections = [r["objection"]] if r.get("objection") not in (None, "none") else []
    return {
        "interest_score": s.get("interest"),
        "intent": r["intent"],
        "stated_purchase_intent": r["decision"],
        "perceived_value_score": s.get("value"),
        "willingness_to_pay": _wtp(r, unit),
        "perceived_quality": s.get("quality"),
        "trust": s.get("trust"),
        "comprehension": s.get("comprehension"),
        "brand_preference": s.get("brand_pref"),
        "switching_likelihood": s.get("switching"),
        "retention_intention": s.get("retention"),
        "objections": [o for o in objections if o in OBJECTION_KEYS],
        "motivations": list(r.get("motivations") or []),
        "information_needs": list(r.get("info_needs") or []),
        "shares_with_friends": bool(r.get("shares_with_friends")),
        "influenced_by": list(r.get("influenced_by") or []),
        "evidence_status": "rules_generated",  # every number comes from the behaviour model, never from an LLM
        "uncertainty_flags": BASE_FLAGS + [f for f in r.get("flags") or [] if f not in BASE_FLAGS],
    }


def agent_reaction(run_id, scenario_id, round_number, r, unit, repeat=0):
    """Compact reaction -> AgentReaction dict."""
    text_engine = r.get("text_engine", "rules")
    flags = list(r.get("text_flags") or [])
    if r.get("engine_note"):
        flags.append(r["engine_note"])
    return {
        "id": f"{run_id}:{scenario_id}:{repeat}:{round_number}:{r['agent_id']}" if repeat else f"{run_id}:{scenario_id}:{round_number}:{r['agent_id']}",
        "run_id": run_id, "scenario_id": scenario_id, "persona_id": r["agent_id"], "round_number": round_number,
        "repeat": repeat, "structured_response": structured_response(r, unit),
        "generated_explanation": r["reason"], "explanation_engine": text_engine, "evidence_flags": flags,
    }


def opinion_state(run_id, scenario_id, round_number, r, prev=None):
    """Compact reaction -> OpinionState dict. `prev` is the same agent's reaction in the previous round."""
    st = r.get("state") or {}
    changed = prev is not None and r["intent"] != prev["intent"]
    return {
        "id": f"{run_id}:{scenario_id}:{round_number}:{r['agent_id']}", "run_id": run_id, "scenario_id": scenario_id,
        "persona_id": r["agent_id"], "round_number": round_number,
        "awareness": st.get("awareness"), "sentiment": st.get("sentiment"),
        "interest": (r.get("scores") or {}).get("interest"),
        "stated_intent": r["intent"], "raw_intent": r.get("raw_intent"), "changed": changed,
        "change_reason": (st.get("change_reason") or r["reason"]) if changed else None,
        "influenced_by": list(r.get("influenced_by") or []) if changed else [],
    }
