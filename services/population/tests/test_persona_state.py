"""Persona state and memory (task M2-07; blueprint 7.3)."""
import pytest

from services.population.persona_state import (ImmutableFactError, MUTABLE, PersonaState,
                                               build_states, consistency_report)
from services.population.personas import build_population

PEOPLE = build_population(n=12, seed=4)


def fresh():
    return PersonaState(PEOPLE[0], seed=4, study="grocery delivery")


def test_state_covers_everything_blueprint_73_lists():
    s = fresh()
    for key in ("category_familiarity", "brand_familiarity", "price_sensitivity", "trust_propensity",
                "convenience_preference", "quality_priority", "awareness", "sentiment", "interest",
                "intent"):
        assert key in s.state
    assert s.objections == [] and s.exposure == [] and s.memory == []
    assert s.links == PEOPLE[0]["friends"]


def test_every_state_variable_states_how_it_was_estimated():
    s = fresh()
    for key, v in s.state.items():
        assert v["method"], f"{key} must record its estimation method"
        assert v["status"] in ("assumption", "derived", "published", "modelled")


def test_stable_facts_cannot_be_changed_by_a_simulation():
    s = fresh()
    with pytest.raises(ImmutableFactError):
        s.update("age", 99, "a simulation tried to age the persona")
    with pytest.raises(ImmutableFactError):
        s.stable["hh_size"] = 1
    with pytest.raises(ImmutableFactError):
        del s.stable["quintile"]


def test_a_change_without_a_reason_is_refused():
    s = fresh()
    with pytest.raises(ValueError, match="record why"):
        s.update("interest", 0.5, "")


def test_an_unknown_state_variable_is_refused():
    s = fresh()
    with pytest.raises(KeyError):
        s.update("vibes", 0.5, "no such variable")


def test_every_change_records_why_and_who():
    s = fresh()
    s.update("interest", 0.7, "price is below the category budget share", round_index=0)
    s.update("sentiment", -0.3, "a friend reported a late delivery", round_index=1, source="agent:A-002")
    assert [c["key"] for c in s.change_log()] == ["interest", "sentiment"]
    assert s.change_log()[1]["reason"] and s.change_log()[1]["source"] == "agent:A-002"
    assert s.change_log()[0]["from"] == 0.0 and s.change_log()[0]["to"] == 0.7


def test_values_are_clamped_to_their_bounds():
    s = fresh()
    assert s.update("interest", 5.0, "over the top") == 1.0
    assert s.update("sentiment", -9.0, "way under") == -1.0
    assert s.update("intent", 9, "over the scale") == 5
    for key, (lo, hi) in MUTABLE.items():
        if key in s.state:
            assert lo <= s.state[key]["value"] <= hi


def test_exposure_history_is_kept_in_order():
    s = fresh()
    s.expose("offer: delivery at 10 EGP", 0, via="study")
    s.expose("friend A-003 said it arrives late", 1, via="social")
    assert [e["round"] for e in s.exposure] == [0, 1]
    assert s.exposure[1]["via"] == "social"


def test_a_persona_can_only_remember_this_simulation_or_its_own_evidence():
    s = fresh()
    s.remember("شاف عرض التوصيل", 0, origin="simulation")
    s.remember("بيصرف على الأكل أكتر من نص دخله", 0, origin="evidence")
    with pytest.raises(ValueError, match="simulation or from the persona"):
        s.remember("اشترى المنتج ده السنة اللي فاتت", 0, origin="real_life")


def test_memory_is_bounded_so_it_stays_study_relevant():
    s = fresh()
    for i in range(40):
        s.remember(f"event {i}", i // 4)
    assert len(s.memory) == 24
    assert s.memory[-1]["text"] == "event 39"


def test_allowed_claims_cover_evidence_and_memory_only():
    s = fresh()
    s.expose("offer: delivery at 10 EGP", 0)
    s.remember("جرب التطبيق في الجولة الأولى", 0)
    claims = s.allowed_claims()
    assert any("offer: delivery" in c for c in claims)
    assert any("جرب التطبيق" in c for c in claims)
    assert any(c.startswith("age=") for c in claims)


def test_replay_from_a_saved_initial_state_rebuilds_the_persona():
    """Blueprint 7.3 and principle 5: a stored run can be replayed exactly."""
    s = fresh()
    s.update("interest", 0.62, "first reaction", 0)
    s.influenced_by("A-004", 1, "neighbour recommended it")
    s.update("intent", 4, "neighbour's recommendation raised intent", 1, source="agent:A-004")
    snap, log = s.snapshot(), s.change_log()

    back = PersonaState.replay(snap, log)
    assert back.value("interest") == s.value("interest")
    assert back.value("intent") == s.value("intent")
    assert dict(back.stable) == dict(s.stable)
    assert back.attitudes.keys() == s.attitudes.keys()
    assert len(back.change_log()) == len(log)


def test_replaying_without_the_changes_gives_the_initial_state():
    s = fresh()
    start = s.value("interest")
    s.update("interest", 0.9, "first reaction", 0)
    assert PersonaState.replay(s.snapshot(), []).value("interest") == start


def test_a_snapshot_from_another_schema_version_is_refused():
    s = fresh()
    snap = dict(s.snapshot(), schema_version="persona-state-0")
    with pytest.raises(ValueError, match="cannot be replayed"):
        PersonaState.replay(snap, [])


def test_persona_consistency_across_rounds():
    """The consistency check the Trust Center reports (blueprint 7.8)."""
    states = build_states(PEOPLE, seed=4, study="s")
    for i, s in enumerate(states.values()):
        s.expose("offer", 0)
        s.update("interest", 0.4 + 0.01 * i, "first reaction", 0)
        s.update("sentiment", 0.1, "neutral word of mouth", 1, source="agent:A-002")
    report = consistency_report(states)
    assert report["personas"] == 12 and report["failed"] == 0 and report["pass_rate"] == 1.0
    assert report["schema_version"] == "persona-state-1"


def test_the_consistency_check_catches_a_change_with_no_reason():
    s = fresh()
    s.changes.append({"round": 1, "key": "interest", "from": 0.1, "to": 0.9, "reason": "", "source": "x"})
    c = s.consistency()
    assert c["ok"] is False and any("no reason" in p for p in c["problems"])


def test_state_serialises_for_storage():
    s = fresh()
    s.update("awareness", 0.5, "saw the ad", 0)
    d = s.to_dict()
    assert d["schema_version"] == "persona-state-1"
    assert d["state"]["awareness"]["value"] == 0.5
    assert d["changes"][0]["reason"] == "saw the ad"
