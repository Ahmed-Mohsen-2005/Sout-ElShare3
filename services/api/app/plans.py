"""Plans and quotas (task M1-21, blueprint 18). Plan names follow the illustrative packaging in blueprint 18.2.

No prices and no default limits: the blueprint says pricing must be validated in interviews and paid pilots
and never presented as researched fact. Limits are configuration, set with SES_PLANS_JSON, e.g.
    {"starter": {"runs_per_month": 20, "max_agents": 300}}
Unknown or unset limits mean "no limit".
"""
import json
import os

PLAN_NAMES = ["hackathon", "pilot", "starter", "pro", "agency", "enterprise"]


def plans() -> dict[str, dict]:
    out = {name: {"runs_per_month": None, "max_agents": None} for name in PLAN_NAMES}
    raw = os.environ.get("SES_PLANS_JSON")
    if raw:
        for name, limits in json.loads(raw).items():
            out.setdefault(name, {"runs_per_month": None, "max_agents": None}).update(
                {k: v for k, v in limits.items() if k in ("runs_per_month", "max_agents")})
    return out


def limits(plan: str) -> dict:
    return plans().get(plan, {"runs_per_month": None, "max_agents": None})
