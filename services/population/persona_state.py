"""Persona state and memory (task M2-07; blueprint 7.3).

A persona has three layers, and the point of this module is that they can never be confused:

  stable      demographic, household and economic facts drawn from the population evidence. They
              are frozen: an attempt to write one raises. A simulation event may change what a
              persona *thinks*, never how old they are or how many people live in their house.

  state       model variables that a simulation may move: awareness, sentiment, interest, intent,
              objections, and the dispositions (price sensitivity, trust propensity, convenience
              preference, quality priority, category and brand familiarity). Every one carries the
              method that produced it, and **every change records why**.

  memory      what this persona has been exposed to inside this simulation. A persona may only
              refer to something in its memory or its stable facts; it can never claim to have
              lived through a real event that was not part of its evidence or its simulation.

Replay: `snapshot()` returns the initial state, `replay(snapshot, changes)` rebuilds the end state
from it. Same snapshot plus same change log gives the same persona, which is what makes a stored
run reproducible (blueprint principle 5, task M1-06).
"""
from __future__ import annotations

import json
from collections.abc import Mapping

from services.population import attitudes

STATE_SCHEMA_VERSION = "persona-state-1"

# Model variables a simulation is allowed to move, with their bounds.
MUTABLE = {
    "awareness": (0.0, 1.0),
    "sentiment": (-1.0, 1.0),
    "interest": (0.0, 1.0),
    "intent": (1, 5),
    "price_sensitivity": (0.0, 1.0),
    "trust_propensity": (0.0, 1.0),
    "convenience_preference": (0.0, 1.0),
    "quality_priority": (0.0, 1.0),
    "category_familiarity": (0.0, 1.0),
    "brand_familiarity": (0.0, 1.0),
}
# Facts a simulation may never move.
STABLE_FIELDS = (
    "id", "name", "gender", "age", "age_band", "gov", "gov_name", "stratum", "urban", "place",
    "hh_size", "children", "pc_exp_2122", "hh_exp_2122", "hh_exp_now", "food_now", "cat_budget",
    "food_share", "quintile", "asset_band", "education", "education_label", "occupation",
    "employment_status", "employed", "employed_woman", "food_insecure", "internet", "online_daily",
    "news", "weight", "sampling_method",
)
MEMORY_LIMIT = 24          # study-relevant memories only; the oldest fall off


class ImmutableFactError(RuntimeError):
    """Raised when something tries to rewrite a persona's stable facts."""


class _Frozen(Mapping):
    def __init__(self, data: dict):
        object.__setattr__(self, "_d", dict(data))

    def __getitem__(self, k):
        return self._d[k]

    def __iter__(self):
        return iter(self._d)

    def __len__(self):
        return len(self._d)

    def __setitem__(self, k, v):
        raise ImmutableFactError(
            f"{k!r} is a stable persona fact and cannot be changed by a simulation (blueprint 7.3)")

    def __delitem__(self, k):
        raise ImmutableFactError(f"{k!r} is a stable persona fact and cannot be deleted")

    def __repr__(self):
        return f"StableFacts({self._d})"


class PersonaState:
    """One persona's state through one run."""

    def __init__(self, persona: dict, seed: int = 7, study: str = ""):
        self.persona_id = persona["id"]
        self.seed = seed
        self.study = study
        self.schema_version = STATE_SCHEMA_VERSION
        self.stable = _Frozen({k: persona[k] for k in STABLE_FIELDS if k in persona})
        self.provenance = {f["key"]: {"status": f["status"], "source": f["source"]}
                           for f in persona.get("facts", [])}
        base = attitudes.consumer_state(persona, seed=seed)
        self.state = {k: dict(v) for k, v in base.items()}
        self.state["awareness"] = dict(base["awareness"])
        self.state["sentiment"] = {"value": 0.0, "status": "assumption",
                                   "method": "starts neutral; only a simulation event moves it"}
        self.state["interest"] = {"value": 0.0, "status": "assumption",
                                  "method": "starts at zero; set by the first reaction"}
        self.state["intent"] = {"value": 3, "status": "assumption",
                                "method": "starts at the neutral point of the 1-5 scale"}
        self.objections = []
        self.exposure = []          # what the persona has seen, in order
        self.memory = []            # study-relevant memories only
        self.changes = []           # every state change, with its reason
        self.attitudes = attitudes.attitudes(persona, seed=seed)
        self.tone = attitudes.tone(persona)
        self.links = list(persona.get("friends", []))
        self._initial = self._state_values()

    # ------------------------------------------------------------------ reads
    def _state_values(self) -> dict:
        return {k: v["value"] for k, v in self.state.items()}

    def value(self, key: str):
        if key in self.state:
            return self.state[key]["value"]
        if key in self.stable:
            return self.stable[key]
        raise KeyError(key)

    def method(self, key: str) -> str:
        if key in self.state:
            return self.state[key]["method"]
        p = self.provenance.get(key)
        return f"{p['status']}: {p['source']}" if p else "stable persona fact"

    # ------------------------------------------------------------------ writes
    def update(self, key: str, value, reason: str, round_index: int = 0, source: str = "simulation"):
        """Move a model variable. A reason is required, and it is stored."""
        if key in self.stable:
            raise ImmutableFactError(
                f"{key!r} is a stable persona fact; a simulation may change what a persona thinks, "
                "not who they are (blueprint 7.3)")
        if key not in MUTABLE:
            raise KeyError(f"{key!r} is not a persona state variable; add it to MUTABLE with its bounds")
        if not reason:
            raise ValueError(f"a change to {key!r} must record why (blueprint 7.3)")
        lo, hi = MUTABLE[key]
        value = min(hi, max(lo, value))
        before = self.state.get(key, {}).get("value")
        self.state.setdefault(key, {"status": "assumption", "method": ""})
        self.state[key]["value"] = value
        self.changes.append({"round": round_index, "key": key, "from": before, "to": value,
                             "reason": reason, "source": source})
        return value

    def add_objection(self, key: str, label: str, round_index: int = 0, reason: str = ""):
        if key not in {o["key"] for o in self.objections}:
            self.objections.append({"key": key, "label": label, "round": round_index, "reason": reason})

    def expose(self, what: str, round_index: int = 0, via: str = "study", detail: str = ""):
        """Record an exposure: the offer, an ad, or a friend's opinion."""
        self.exposure.append({"round": round_index, "what": what, "via": via, "detail": detail})
        return self.exposure[-1]

    def remember(self, text: str, round_index: int = 0, kind: str = "simulated",
                 origin: str = "simulation"):
        """Store a study-relevant memory.

        `origin` must be "simulation" (it happened in this run) or "evidence" (it comes from the
        persona's survey-grounded facts). Nothing else may be remembered, so a persona can never
        claim to have lived through a real event that was not part of its evidence (blueprint 7.3).
        """
        if origin not in ("simulation", "evidence"):
            raise ValueError("a memory must come from this simulation or from the persona's evidence")
        self.memory.append({"round": round_index, "text": text, "kind": kind, "origin": origin})
        if len(self.memory) > MEMORY_LIMIT:
            self.memory = self.memory[-MEMORY_LIMIT:]
        return self.memory[-1]

    def influenced_by(self, other_id: str, round_index: int, effect: str):
        self.changes.append({"round": round_index, "key": "social", "from": None, "to": None,
                             "reason": effect, "source": f"agent:{other_id}"})

    # ------------------------------------------------------------------ replay
    def snapshot(self) -> dict:
        """The initial state, enough to rebuild this persona exactly."""
        return {
            "schema_version": self.schema_version, "persona_id": self.persona_id, "seed": self.seed,
            "study": self.study, "stable": dict(self.stable), "initial_state": dict(self._initial),
            "attitudes": {k: {"probability": v["probability"], "answer": v["answer"]}
                          for k, v in self.attitudes.items()},
            "tone": self.tone, "links": list(self.links),
            "methods": {k: v["method"] for k, v in self.state.items()},
        }

    def change_log(self) -> list:
        return list(self.changes)

    @classmethod
    def replay(cls, snapshot: dict, changes: list) -> "PersonaState":
        """Rebuild the end state from a stored initial state and its change log (blueprint 7.3)."""
        if snapshot.get("schema_version") != STATE_SCHEMA_VERSION:
            raise ValueError(f"persona state schema {snapshot.get('schema_version')!r} "
                             f"cannot be replayed by {STATE_SCHEMA_VERSION}")
        obj = cls.__new__(cls)
        obj.persona_id = snapshot["persona_id"]
        obj.seed = snapshot["seed"]
        obj.study = snapshot.get("study", "")
        obj.schema_version = snapshot["schema_version"]
        obj.stable = _Frozen(snapshot["stable"])
        obj.provenance = {}
        obj.state = {k: {"value": v, "status": "assumption", "method": snapshot["methods"].get(k, "")}
                     for k, v in snapshot["initial_state"].items()}
        obj.attitudes = {k: {**v, "status": "modelled"} for k, v in snapshot["attitudes"].items()}
        obj.tone = snapshot["tone"]
        obj.links = list(snapshot.get("links", []))
        obj.objections, obj.exposure, obj.memory, obj.changes = [], [], [], []
        obj._initial = dict(snapshot["initial_state"])
        for c in changes:
            if c["key"] == "social":
                obj.changes.append(dict(c))
                continue
            obj.update(c["key"], c["to"], c["reason"], c.get("round", 0), c.get("source", "replay"))
        return obj

    # ------------------------------------------------------------------ checks
    def consistency(self) -> dict:
        """Did anything break the rules of 7.3 during this run? Used by the Trust Agent (M2-12)."""
        problems = []
        for c in self.changes:
            if c["key"] in self.stable:
                problems.append(f"stable fact {c['key']} was changed")
            if c["key"] != "social" and not c["reason"]:
                problems.append(f"change to {c['key']} in round {c['round']} has no reason")
        for key, (lo, hi) in MUTABLE.items():
            if key in self.state and not (lo <= self.state[key]["value"] <= hi):
                problems.append(f"{key} is outside its bounds")
        for m in self.memory:
            if m["origin"] not in ("simulation", "evidence"):
                problems.append(f"memory from an unknown origin: {m['origin']}")
        return {"persona_id": self.persona_id, "ok": not problems, "problems": problems,
                "changes": len(self.changes), "memories": len(self.memory),
                "exposures": len(self.exposure)}

    def allowed_claims(self) -> list:
        """What this persona may legitimately refer to: its evidence and its simulated memories."""
        return ([f"{k}={v}" for k, v in self.stable.items()]
                + [m["text"] for m in self.memory]
                + [e["what"] for e in self.exposure])

    def to_dict(self) -> dict:
        return {
            "persona_id": self.persona_id, "schema_version": self.schema_version,
            "state": self.state, "attitudes": self.attitudes, "tone": self.tone,
            "objections": self.objections, "exposure": self.exposure, "memory": self.memory,
            "changes": self.changes, "links": self.links,
        }

    def __repr__(self):
        return f"PersonaState({self.persona_id}, changes={len(self.changes)})"


def build_states(people, seed: int = 7, study: str = "") -> dict:
    """A PersonaState per persona, keyed by persona id."""
    return {p["id"]: PersonaState(p, seed=seed, study=study) for p in people}


def consistency_report(states) -> dict:
    """Run-level persona-consistency result for the Trust Center (blueprint 7.8)."""
    rows = [s.consistency() for s in (states.values() if isinstance(states, dict) else states)]
    bad = [r for r in rows if not r["ok"]]
    return {
        "personas": len(rows), "consistent": len(rows) - len(bad), "failed": len(bad),
        "pass_rate": round((len(rows) - len(bad)) / len(rows), 4) if rows else 1.0,
        "problems": [p for r in bad for p in r["problems"]][:20],
        "method": "stable facts frozen, every change carries a reason, state variables inside bounds, "
                  "memories only from this simulation or the persona's evidence",
        "schema_version": STATE_SCHEMA_VERSION,
    }
