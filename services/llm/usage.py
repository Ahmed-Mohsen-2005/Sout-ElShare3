"""Per-call records and per-run totals: latency, tokens, cost and failures (blueprint 18.3, rule 14).

    with track() as usage:          # one tracker per run (or per request)
        ... any number of provider calls, including concurrent asyncio tasks ...
    usage.cost_metadata()            # matches the CostMetadata schema (M1-02)
    usage.report(personas=50, scenarios=4)   # totals, breakdowns, per-100-personas, per-scenario
"""
import contextvars
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from typing import Optional

from .registry import PRICES_SOURCE


@dataclass
class CallRecord:
    role: str
    model: str                       # model that answered (a fallback can differ from the one requested)
    requested_model: str
    prompt_version: Optional[str]
    latency_ms: float
    ok: bool
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: Optional[float] = None
    error: Optional[str] = None
    refused: bool = False


@dataclass
class UsageTracker:
    calls: list = field(default_factory=list)

    def add(self, rec: CallRecord):
        self.calls.append(rec)

    @property
    def failures(self):
        return [c for c in self.calls if not c.ok]

    def total_cost(self):
        """Sum of call costs; None if any successful call has an unknown price (never a silent partial sum)."""
        priced = [c.cost_usd for c in self.calls if c.ok or c.input_tokens or c.output_tokens]
        if any(x is None for x in priced):
            return None
        return round(sum(priced), 6)

    def cost_metadata(self) -> dict:
        """Same keys as services/api/app/schemas CostMetadata. Every failed call falls back to the rules engine,
        so failures are reported as llm_fallbacks."""
        first = next((c.error for c in self.calls if c.error), None)
        return {
            "llm_calls": len(self.calls),
            "llm_fallbacks": len(self.failures),
            "input_tokens": sum(c.input_tokens for c in self.calls),
            "output_tokens": sum(c.output_tokens for c in self.calls),
            "cost_usd": self.total_cost() if self.calls else 0.0,
            "latency_ms_total": round(sum(c.latency_ms for c in self.calls), 1),
            "first_error": first,
        }

    def report(self, personas: Optional[int] = None, scenarios: Optional[int] = None) -> dict:
        meta = self.cost_metadata()
        n = len(self.calls)
        by = {}
        for key in ("role", "model"):
            groups = {}
            for c in self.calls:
                g = groups.setdefault(getattr(c, key), {"calls": 0, "failures": 0, "input_tokens": 0, "output_tokens": 0, "cost": []})
                g["calls"] += 1
                g["failures"] += not c.ok
                g["input_tokens"] += c.input_tokens
                g["output_tokens"] += c.output_tokens
                g["cost"].append(c.cost_usd)
            for g in groups.values():
                costs = g.pop("cost")
                g["cost_usd"] = None if any(x is None for x in costs) else round(sum(costs), 6)
            by[key] = groups
        cost = meta["cost_usd"]
        lat = sorted(c.latency_ms for c in self.calls)
        out = {**meta,
               "failure_rate": round(len(self.failures) / n, 3) if n else 0.0,
               "refusals": sum(c.refused for c in self.calls),
               "latency_ms_p50": lat[len(lat) // 2] if lat else None,
               "by_role": by["role"], "by_model": by["model"],
               "prompt_versions": sorted({c.prompt_version for c in self.calls if c.prompt_version}),
               "price_source": PRICES_SOURCE,
               "cost_status": "derived" if cost is not None else "missing"}
        if personas:
            out["cost_usd_per_100_personas"] = None if cost is None else round(cost * 100 / personas, 6)
            out["calls_per_100_personas"] = round(n * 100 / personas, 1)
        if scenarios:
            out["cost_usd_per_scenario"] = None if cost is None else round(cost / scenarios, 6)
        return out

    def records(self) -> list:
        return [asdict(c) for c in self.calls]


_current: contextvars.ContextVar[Optional[UsageTracker]] = contextvars.ContextVar("ses_llm_usage", default=None)


@contextmanager
def track():
    """Collect every provider call made inside the block (asyncio tasks inherit the tracker)."""
    tracker = UsageTracker()
    token = _current.set(tracker)
    try:
        yield tracker
    finally:
        _current.reset(token)


def current_tracker() -> Optional[UsageTracker]:
    return _current.get()
