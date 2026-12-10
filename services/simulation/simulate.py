"""Simulator: first reactions + word-of-mouth rounds with herding control, for ANY offer.

Two engines produce the same JSON contract per agent per round:
  - "llm":   each consumer agent is a Claude call, constrained to its persona facts.
  - "rules": transparent utility model over persona facts (no API key needed; fallback).

An offer (brief) is: product, category, price, unit (per purchase / per month / one time),
purchases_per_month, channel (online / delivery / store / any), optional reference_price
(what people pay now for the closest alternative), city label, notes.

Herding control (both engines): Friedkin-Johnsen anchoring to each agent's own first reaction,
max 1 intent point change per round, and an opinion-diversity monitor.
"""
import asyncio
import math
import os
import random
from pathlib import Path
from typing import List, Literal

from pydantic import BaseModel, Field

LAMBDA = 0.4
MAX_STEP = 1
OBJECTIONS = {
    "price_too_high": "السعر غالي",
    "cheaper_alternative": "فيه بديل أرخص",
    "tight_budget": "الميزانية مش مستحملة",
    "no_internet": "مش بيستخدم نت/أبلكيشن",
    "not_relevant": "مش محتاجه",
    "trust_quality": "مش واثق في الجودة",
    "access": "صعب يوصله / مش متاح عنده",
    "none": "مفيش اعتراض",
}
UNIT_AR = {"per_purchase": "للمرة", "per_month": "في الشهر", "one_time": "مرة واحدة"}


def intent_to_decision(i):
    return "interested" if i >= 4 else ("maybe" if i == 3 else "no")


# --------------------------------------------------------------------------- rules engine
def _sensitivity(p):
    return 0.6 + 0.8 * p["food_insecure"] + 0.4 * (p["quintile"] <= 2) - 0.3 * (p["quintile"] == 5)


def _fit(p, brief):
    """How relevant the offer is to this household (category + channel), from persona facts."""
    c, ch = brief["category"], brief["channel"]
    f = 0.9
    young = p["age"] < 35
    f += {"food": 0.35 * (p["hh_size"] >= 5),
          "restaurants": 0.4 * p["urban"] + 0.3 * young + 0.3 * p["employed_woman"] - 0.3 * (p["age"] >= 60),
          "health": 0.4 * (p["age"] >= 45),
          "education": 0.8 * (p["children"] > 0) - 0.6 * (p["children"] == 0),
          "communication": 0.4 * young + 0.3 * p["online_daily"],
          "clothing": 0.3 * (p["children"] > 0) + 0.2 * young,
          "transport": 0.4 * p["employed"] + 0.2 * p["urban"],
          "recreation": 0.4 * young - 0.3 * (p["age"] >= 60),
          }.get(c, 0.0)
    if ch in ("online", "delivery"):
        f += 0.3 * p["online_daily"] + 0.4 * p["employed_woman"] + (0.35 if p["urban"] else -0.55) - 0.4 * (p["age"] >= 60)
    elif ch == "store":
        f += 0.15 if p["urban"] else -0.2
    f += 0.25 * (p["quintile"] >= 4)
    return f


def _monthly_cost(price, brief):
    u = brief["unit"]
    if u == "per_purchase":
        return price * max(0.25, brief["purchases_per_month"])
    if u == "per_month":
        return price
    return price / 12.0  # one-time: spread over a year


def _pain(p, brief, price):
    scale = max(brief["price_scale"], 1)
    ref = brief.get("reference_price")
    if brief["unit"] == "one_time":  # lumpy purchase: judged against ~3 months of household spending (savings / installments)
        burden = min(4.0, price / max(3 * p["hh_exp_now"], 1))
    else:
        burden = min(4.0, _monthly_cost(price, brief) / max(p["cat_budget"], 1))
    gap = max(0.0, price - ref) / scale if ref is not None else 0.4 * price / scale
    return _sensitivity(p) * (0.9 * price / scale + 2.5 * burden + 0.8 * gap)


def _utility(p, brief, price, noise):
    if brief["channel"] == "online" and not p["internet"]:
        return -1.2 + noise * 0.5
    return _fit(p, brief) + noise - _pain(p, brief, price)


def _wtp(p, brief, noise):
    """Highest price at which this agent would still be 'interested' (bisection on the utility)."""
    thr = 0.4545  # intent >= 4
    if _utility(p, brief, 0.0, noise) < thr:
        return 0
    lo, hi = 0.0, brief["price_scale"] * 4
    if _utility(p, brief, hi, noise) >= thr:
        return round(hi)
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _utility(p, brief, mid, noise) >= thr else (lo, mid)
    return round(lo, 1) if brief["price_scale"] < 20 else round(lo)


def rules_first_reaction(p, brief, rng):
    noise = rng.gauss(0, 0.45)
    u = _utility(p, brief, brief["price"], noise)
    intent = int(min(5, max(1, round(3 + 1.1 * u))))
    tag = _objection(p, brief, intent)
    return {"decision": intent_to_decision(intent), "intent": intent, "wtp_egp": _wtp(p, brief, noise),
            "reason": _reason(p, brief, tag, rng), "objection": tag,
            "shares_with_friends": rng.random() < (0.75 if p["online_daily"] else 0.4)}


def _objection(p, brief, intent):
    if intent >= 4:
        return "none"
    if brief["channel"] == "online" and not p["internet"]:
        return "no_internet"
    if p["food_insecure"] and p["quintile"] <= 2:
        return "tight_budget"
    if _fit(p, brief) < 0.7:
        return "not_relevant"
    if not p["urban"] and brief["channel"] in ("delivery", "store"):
        return "access"
    if brief.get("reference_price") is not None and brief["price"] > brief["reference_price"]:
        return "cheaper_alternative"
    return "trust_quality" if p["age"] >= 50 else "price_too_high"


def _reason(p, brief, tag, rng):
    prod, price, unit = brief["product"], brief["price"], UNIT_AR[brief["unit"]]
    n, budget, place = p["hh_size"], p["cat_budget"], p["place"]
    f = p["gender"] == "female"
    g = lambda m, fm: fm if f else m
    pick = lambda *xs: xs[rng.randrange(len(xs))]
    pr = f"{price:g} جنيه {unit}"
    if tag == "no_internet":
        return pick("أنا مش بستخدم النت ولا الأبلكيشنات، فمش هعرف أستخدم الحاجة دي أصلاً.",
                    "معنديش نت على الموبايل، ولادي هم اللي بيعرفوا في الحاجات دي.")
    if tag == "tight_budget":
        return pick(f"إحنا {n} أفراد والشهر بيخلص قبل الفلوس، مش وقته أدفع {pr} في {prod}.",
                    f"كل جنيه محسوب عندنا، {pr} كتير على ميزانيتنا دلوقتي.")
    if tag == "price_too_high":
        return pick(f"{prod} فكرة حلوة بس {pr} غالي، لو السعر أقل شوية أجرب.",
                    f"مش هدفع {pr}، ممكن أجرب لو فيه عرض أو خصم أول مرة.")
    if tag == "cheaper_alternative":
        return pick(f"أنا بلاقي بديل بـ{brief['reference_price']:g} جنيه، ليه أدفع {price:g}؟",
                    f"اللي بستخدمه دلوقتي أرخص، {prod} لازم يقدم حاجة زيادة عشان أغير.")
    if tag == "not_relevant":
        return pick(f"بصراحة {prod} مش حاجة {g('محتاجها', 'محتاجاها')} دلوقتي.",
                    f"ظروفي مختلفة، {prod} مش في دماغي خالص.")
    if tag == "access":
        return pick(f"إحنا في {place}، مش {g('متأكد', 'متأكدة')} إن {prod} هيوصل لحد عندنا أو متاح قريب مننا.",
                    f"الحاجات دي بتبقى في المدينة، عندنا في {place} صعب.")
    if tag == "trust_quality":
        return pick(f"مش {g('واثق', 'واثقة')} في الجودة لسه، لازم حد أعرفه يجربه الأول.",
                    f"جربت حاجات جديدة قبل كده وطلعت مش زي الإعلان، {g('محتاج', 'محتاجة')} أتأكد.")
    if p["employed_woman"]:
        return pick(f"أنا شغالة ووقتي ضيق، {prod} بـ{pr} هيوفر عليا وقت ومجهود.",
                    f"برجع من الشغل متأخر، فـ{prod} يستاهل {pr}.")
    if n >= 5:
        return pick(f"إحنا {n} أفراد، {prod} هيفرق معانا و{pr} معقول.",
                    f"البيت كبير والمصاريف كتير، بس {prod} بـ{pr} يستاهل التجربة.")
    return pick(f"{pr} سعر معقول لـ{prod}، أكيد هجرب.",
                f"شكله مفيد، و{pr} في حدود ميزانيتي ({budget:,} جنيه في الشهر للحاجات دي).")


def relevant(msgs):
    """Messages that carry information about the offer (an offline neighbour's 'I don't use apps' does not)."""
    return [m for m in msgs if m.get("objection") != "no_internet"]


def rules_wom_proposal(p, prev, msgs, rng):
    msgs = relevant(msgs)
    if not msgs:
        return float(prev["intent"])
    s = 0.6 if p["age"] < 40 else 0.45
    nb = sum(m["intent"] for m in msgs) / len(msgs)
    return (1 - s) * prev["intent"] + s * nb + rng.gauss(0, 0.3)


def rules_wom_reason(prev, final_intent, msgs, rng):
    msgs = relevant(msgs)
    if final_intent > prev["intent"]:
        m = max([m for m in msgs if m["intent"] >= 4] or msgs, key=lambda m: m["intent"])
        first, fm = m["name"].split()[0], m.get("gender") == "female"
        return rng.choice([f"{first} {'قالتلي إنها ناوية تجربه' if fm else 'قالي إنه ناوي يجربه'}، فممكن أجربه أنا كمان.",
                           f"{first} {'بتقول' if fm else 'بيقول'} إنه يستاهل، خلاني أفكر فيه بجد."]), [m["agent_id"]]
    if final_intent < prev["intent"]:
        m = min([m for m in msgs if m["intent"] <= 2] or msgs, key=lambda m: m["intent"])
        first, fm = m["name"].split()[0], m.get("gender") == "female"
        snip = m["reason"] if len(m["reason"]) <= 80 else m["reason"][:78] + "..."
        return f"{first} {'قالتلي' if fm else 'قالي'}: «{snip}» وده خلاني أتردد أكتر.", [m["agent_id"]]
    return prev["reason"], []


# --------------------------------------------------------------------------- LLM engine
class Reaction(BaseModel):
    decision: Literal["interested", "maybe", "no"]
    intent: int = Field(description="Purchase intent 1-5")
    wtp_egp: float = Field(description="Highest price in EGP you would accept, in the same unit as the offer price")
    reason: str = Field(description="One or two sentences in Egyptian Arabic, first person, mentioning a concrete fact about your life")
    objection: Literal["price_too_high", "cheaper_alternative", "tight_budget", "no_internet", "not_relevant", "trust_quality", "access", "none"]
    shares_with_friends: bool
    influenced_by: List[str] = Field(description="ids of people who changed your mind; empty list if none")


SYSTEM = (
    "You are role-playing ONE specific Egyptian household member in a market-research simulation. "
    "Your facts come from Egyptian national statistics (CAPMAS HIECS 2021/22 spending, Census 2017, Arab Barometer). "
    "Rules: stay strictly consistent with your facts; never invent a different income, family size, job or place. "
    "Money is in EGP at today's prices. Compare the offer with what people like you actually use today in your area. "
    "If you do not use the internet you cannot use an app or website yourself. "
    "React honestly as this person would, not politely to the company. "
    "Write `reason` in Egyptian colloquial Arabic (عامية مصرية), 1-2 sentences."
)


def persona_block(p):
    return f"Name: {p['name']} ({p['gender']})\n" + "\n".join(f"- {f['label']}: {f['value']}" for f in p["facts"])


def brief_block(b):
    unit = {"per_purchase": "per purchase/order", "per_month": "per month (subscription)", "one_time": "one-time price"}[b["unit"]]
    ref = f"\nWhat people typically pay today for the closest alternative: {b['reference_price']:g} EGP" if b.get("reference_price") is not None else ""
    disc = f" (list price {b['list_price']:g} EGP, {b['discount_pct']:g}% off)" if b.get("discount_pct") else ""
    msg = f"\nHow it is advertised: {b['message']}" if b.get("message") else ""
    return (f"Offer: {b['product']}\nCategory: {b['category_label']}\nWhere: {b['city']}\n"
            f"Price: {b['price']:g} EGP {unit}{disc}\nTypical use: {b['purchases_per_month']:g} times per month\n"
            f"Sold through: {b['channel']}{ref}{msg}\nNotes: {b.get('notes', '')}")


class LLM:
    def __init__(self):
        import anthropic
        self.client = anthropic.AsyncAnthropic()
        self.model = os.environ.get("SES_MODEL", "claude-haiku-5-5")
        self.sem = asyncio.Semaphore(int(os.environ.get("SES_CONCURRENCY", "8")))

    async def ask(self, user):
        async with self.sem:
            r = await self.client.messages.parse(
                model=self.model, max_tokens=1024, system=SYSTEM,
                messages=[{"role": "user", "content": user}], output_format=Reaction)
            return r.parsed_output.model_dump()


def llm_available():
    e = os.environ.get("SES_ENGINE", "").lower()
    if e == "rules":
        return False
    if e == "llm":
        return True
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
                or (Path.home() / ".config" / "anthropic").exists())


# --------------------------------------------------------------------------- orchestration
def _herding_control(initial_intent, prev_intent, proposed):
    anchored = LAMBDA * initial_intent + (1 - LAMBDA) * proposed
    step = max(-MAX_STEP, min(MAX_STEP, round(anchored) - prev_intent))
    return int(min(5, max(1, prev_intent + step)))


def _std(xs):
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


async def run_variant(people, brief, rounds=2, engine="rules", seed=11, progress=None):
    rng = random.Random(seed)
    by_id = {p["id"]: p for p in people}
    llm = LLM() if engine == "llm" else None
    history = []
    errors = {"count": 0, "first": None, "calls": 0}

    def note_error(e):
        errors["count"] += 1
        errors["first"] = errors["first"] or f"{type(e).__name__}: {str(e)[:300]}"

    def agent_rng(p):
        return random.Random(int(p["id"][2:]) * 7919 + seed)

    async def first(p):
        if llm:
            try:
                errors["calls"] += 1
                r = await llm.ask(persona_block(p) + "\n\n" + brief_block(brief) + "\n\nThis is the first time you hear about this offer. React.")
                r["intent"] = int(min(5, max(1, r["intent"])))
                r["decision"] = intent_to_decision(r["intent"])
                return r
            except Exception as e:
                note_error(e)
                r = rules_first_reaction(p, brief, agent_rng(p))
                r["engine_note"] = f"rules fallback ({type(e).__name__})"
                return r
        return rules_first_reaction(p, brief, agent_rng(p))

    r0 = await asyncio.gather(*[first(p) for p in people])
    if llm and errors["count"] == len(people):
        raise RuntimeError("Every LLM call failed, so no LLM result was produced. First error: " + str(errors["first"]))
    cur = {p["id"]: {**r, "agent_id": p["id"], "round": 0, "influenced_by": r.get("influenced_by", [])} for p, r in zip(people, r0)}
    history.append(cur)
    initial = {k: v["intent"] for k, v in cur.items()}

    for rnd in range(1, rounds + 1):
        prev = history[-1]

        async def step(p):
            me = prev[p["id"]]
            msgs = [{**prev[f], "name": by_id[f]["name"], "gender": by_id[f]["gender"]} for f in p["friends"] if prev[f]["shares_with_friends"]]
            llm_r = None
            if llm and relevant(msgs):
                heard = "\n".join(f"- {m['agent_id']} ({m['name']}): \"{m['reason']}\" (decision: {m['decision']})" for m in relevant(msgs)[:4])
                try:
                    errors["calls"] += 1
                    llm_r = await llm.ask(
                        persona_block(p) + "\n\n" + brief_block(brief) +
                        f"\n\nYour previous reaction: decision={me['decision']}, intent={me['intent']}, reason=\"{me['reason']}\"\n\n"
                        f"People you know said:\n{heard}\n\n"
                        "Update your reaction only if what they said genuinely matters for YOUR situation; your own facts weigh more than their opinions. "
                        "Put the ids of anyone who changed your mind in influenced_by.")
                except Exception as e:
                    note_error(e)
            proposed = float(llm_r["intent"]) if llm_r else rules_wom_proposal(p, me, msgs, rng)
            intent = _herding_control(initial[p["id"]], me["intent"], proposed)
            direction = (intent > me["intent"]) - (intent < me["intent"])
            if llm_r:
                llm_dir = (proposed > me["intent"]) - (proposed < me["intent"])
                if direction == llm_dir:
                    reason, inf = llm_r["reason"], (llm_r.get("influenced_by", []) if direction else [])
                else:  # herding control overruled the model's move: keep the previous stated reason
                    reason, inf = me["reason"], []
                obj, share, wtp = llm_r["objection"], llm_r["shares_with_friends"], llm_r["wtp_egp"]
            else:
                reason, inf = rules_wom_reason(me, intent, msgs, rng)
                obj, share, wtp = me["objection"], me["shares_with_friends"], me["wtp_egp"]
            if intent >= 4:
                obj = "none"
            elif obj == "none":
                obj = me["objection"] if me["objection"] != "none" else "price_too_high"
            return {"agent_id": p["id"], "round": rnd, "decision": intent_to_decision(intent), "intent": intent,
                    "raw_intent": round(float(proposed), 2), "wtp_egp": wtp, "reason": reason, "objection": obj,
                    "shares_with_friends": share, "influenced_by": inf}

        res = await asyncio.gather(*[step(p) for p in people])
        history.append({r["agent_id"]: r for r in res})

    return {"brief": brief, "engine": engine, "rounds": history, "herding": _herding_report(history),
            "llm_calls": errors["calls"], "llm_fallbacks": errors["count"], "llm_first_error": errors["first"]}


def _herding_report(history):
    out = []
    for i, rnd in enumerate(history):
        ints = [r["intent"] for r in rnd.values()]
        raw = [r.get("raw_intent", r["intent"]) for r in rnd.values()]
        out.append({"round": i, "intent_std": round(_std(ints), 2), "raw_std": round(_std(raw), 2),
                    "interested_pct": round(100 * sum(r["decision"] == "interested" for r in rnd.values()) / len(rnd))})
    base = out[0]["intent_std"] or 1
    collapse = round(100 * (1 - out[-1]["intent_std"] / base))
    return {"per_round": out, "diversity_drop_pct": collapse, "flag": collapse > 35,
            "method": f"Friedkin-Johnsen anchoring (lambda={LAMBDA}) to each agent's own first reaction + max {MAX_STEP} intent point change per round"}
