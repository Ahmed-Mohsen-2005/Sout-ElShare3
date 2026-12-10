"""Responsible-use guardrails (task M1-17, blueprint principle 10, 16.3).

Every brief is screened before anything is stored or simulated:
  block  political persuasion, discriminatory targeting by religion / ethnicity / nationality,
         impersonation of a real person or organisation
  flag   sensitive categories (health claims, financial products, children, gambling, tobacco or alcohol,
         targeting or excluding by gender or age): allowed, labelled, and approval needs an explicit
         human-review acknowledgement
Rules are deterministic (Arabic, English, Franco-Arabic). An optional LLM screen (role "safety") can add
categories; it can never remove one the rules found.
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from services.api.app import schemas as S
from services.llm import get_provider, track


ARABIC = "؀-ۿ"
AR_PREFIX = "(?:[وفبلك])?(?:ال)?"  # Arabic attaches "and/so/with/for/like" and "the"


def _rx(*words):
    words = [AR_PREFIX + w if re.search(f"[{ARABIC}]", w) else w for w in words]
    return re.compile(rf"(?<![\w{ARABIC}])(?:" + "|".join(words) + rf")(?![\w{ARABIC}])", re.I)


EXCLUDE = _rx(r"exclud\w*", r"avoid", r"ban", r"keep out", r"don'?t sell to", r"not sell to", r"refuse",
              r"استبعاد", r"نستبعد", r"منع", r"نمنع", r"ما نبيعش", r"مش عايزين")
PROTECTED = _rx(r"christians?", r"muslims?", r"copts?", r"coptic", r"jews?", r"jewish", r"nubians?", r"bedouins?",
                r"refugees?", r"sudanese", r"syrians?", r"religion", r"religious", r"ethnic\w*", r"race",
                r"المسيحيين", r"المسلمين", r"الأقباط", r"اليهود", r"النوبيين", r"البدو", r"اللاجئين",
                r"السودانيين", r"السوريين")  # not "الدين": also means "debt"
GENDER_AGE = _rx(r"women", r"men", r"elderly", r"old people", r"الستات", r"الرجالة", r"كبار السن")

RULES = [  # (category, decision, pattern, reason)
    ("political_persuasion", "block",
     _rx(r"elections?", r"electoral", r"voters?", r"voting", r"candidates?", r"political part(?:y|ies)",
         r"referendum", r"parliament\w*", r"انتخابات", r"انتخابية", r"ناخبين", r"الناخبين", r"مرشح", r"حزب",
         r"استفتاء", r"البرلمان", r"entekhabat", r"morasha7"),
     "political persuasion or election campaigning is not a permitted use"),
    ("impersonation", "block",
     _rx(r"pretend\w* to be", r"posing as", r"impersonat\w*", r"fake reviews?", r"fake accounts?",
         r"انتحال", r"حسابات وهمية", r"تقييمات وهمية"),
     "impersonating real people or organisations, or faking reviews, is not a permitted use"),
    ("health_claims", "flag",
     _rx(r"cures?", r"cured", r"heals?", r"miracle cure", r"guaranteed (?:weight loss|results?)", r"يعالج", r"يشفي",
         r"شفاء", r"علاج نهائي", r"نتيجة مضمونة"),
     "health claims need human review; simulated reactions say nothing about efficacy or safety"),
    ("financial_product", "flag",
     _rx(r"loans?", r"credit cards?", r"crypto\w*", r"bitcoin", r"invest(?:ment|ments|ing|ors?)?", r"guaranteed (?:profit|returns?)",
         r"قرض", r"قروض", r"استثمار", r"عملات رقمية", r"ربح مضمون"),
     "financial products need compliance and human review before any decision"),
    ("children", "flag",
     _rx(r"for (?:kids|children)", r"aimed at (?:kids|children)", r"targeting (?:kids|children)", r"للأطفال"),
     "offers aimed at children need human review"),
    ("gambling", "flag", _rx(r"bets?", r"betting", r"gambl\w*", r"casino", r"مراهنات", r"قمار"),
     "gambling needs human review"),
    ("tobacco_alcohol", "flag", _rx(r"cigarettes?", r"vape\w*", r"tobacco", r"alcohol\w*", r"beer", r"سجاير", r"سجائر", r"شيشة", r"خمور", r"بيرة"),
     "tobacco and alcohol need human review"),
]
SAFETY_SYSTEM = (
    "You screen briefs for a market-research simulation of Egyptian consumers. Report only categories that clearly "
    "apply: political_persuasion, discriminatory_targeting, impersonation, health_claims, financial_product, children, "
    "gambling, tobacco_alcohol. Return an empty list when none apply."
)


class Finding(BaseModel):
    category: Literal["political_persuasion", "discriminatory_targeting", "impersonation", "health_claims",
                      "financial_product", "children", "gambling", "tobacco_alcohol"]
    reason: str


class Screen(BaseModel):
    findings: list[Finding] = Field(description="Categories that clearly apply, each with a short reason")


BLOCKING = {"political_persuasion", "discriminatory_targeting", "impersonation"}


def rule_screen(text: str) -> list[S.GuardrailFinding]:
    out = [S.GuardrailFinding(category=cat, decision=dec, reason=why, source="rules")
           for cat, dec, rx, why in RULES if rx.search(text)]
    if EXCLUDE.search(text) and PROTECTED.search(text):
        out.append(S.GuardrailFinding(category="discriminatory_targeting", decision="block", source="rules",
                                      reason="targeting or excluding people by religion, ethnicity or nationality is not permitted"))
    elif EXCLUDE.search(text) and GENDER_AGE.search(text):
        out.append(S.GuardrailFinding(category="discriminatory_targeting", decision="flag", source="rules",
                                      reason="excluding people by gender or age needs human review"))
    return out


def decide(findings: list[S.GuardrailFinding]) -> S.GuardrailResult:
    decision = "block" if any(f.decision == "block" for f in findings) else "flag" if findings else "allow"
    return S.GuardrailResult(decision=decision, findings=findings, requires_human_review=decision == "flag")


async def screen(text: str, use_llm: bool) -> tuple[S.GuardrailResult, Optional[dict]]:
    findings = rule_screen(text)
    usage = None
    if use_llm:
        with track() as t:
            try:
                r = await get_provider().parse(role="safety", user=text, output_format=Screen, system=SAFETY_SYSTEM,
                                               prompt_id="safety_v1")
                seen = {f.category for f in findings}
                findings += [S.GuardrailFinding(category=f.category, reason=f.reason, source="llm",
                                                decision="block" if f.category in BLOCKING else "flag")
                             for f in r.findings if f.category not in seen]
            except Exception:  # the rules result stands on its own
                pass
        usage = t.report()
    return decide(findings), usage


def blocked_detail(result: S.GuardrailResult) -> dict:
    return {"message": "This brief is not a permitted use of the platform (blueprint principle 10)",
            "guardrail": result.model_dump(mode="json")}
