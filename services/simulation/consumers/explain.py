"""LLM explanation layer (task M3-02; blueprint 10.1 layer 6, 10.4, principle 8; CLAUDE.md product rules).

The behaviour model has already computed every number, the decision, the objections and the motivations.
Claude only writes the agent's words in Egyptian Arabic. A mismatch check rejects any text that:
  - explains a different decision than the computed one (the model must echo it in `stance`),
  - commits to the opposite action ("هشتري" for a computed "no", "مش هشتري" for "interested"),
  - contains a number that is not in the agent's own prompt (fact sheet, offer or computed result),
  - is empty, not Arabic, or too long.
A rejected text is replaced by the rule template and flagged, so the LLM can never change a result.

Efficiency (10.4): agents are explained in batches (SES_EXPLAIN_BATCH, default 8) on the consumer model,
and an explanation is cached per (persona, offer, computed result) so repeats and identical scenarios reuse it.
"""
import asyncio
import os
import re
from typing import List, Literal

from pydantic import BaseModel, Field

from services.llm import get_provider

from .templates import INFO_NEEDS, MOTIVATIONS, OBJECTIONS

PROMPT_ID = "consumer_explanation"
SYSTEM = (
    "You write the words of simulated Egyptian consumers in a market-research simulation. They are synthetic "
    "personas built from Egyptian statistics, not real people. A behavioural model has ALREADY decided each "
    "agent's decision, scores, objections and motivations; you must not change them. For each agent write "
    "`reason`: 1-2 sentences in Egyptian colloquial Arabic (عامية مصرية), first person, that explain the given "
    "decision through the given main objection or motivation and one concrete fact from the agent's fact sheet. "
    "Use only numbers that appear in that agent's text below; never invent income, family, job, place or prices. "
    "Copy the given decision into `stance` and the agent id into `agent_id`. No stereotypes about regions or classes."
)
TEMPLATE = "Agents to explain (one item per agent, same order):\n"


class AgentExplanation(BaseModel):
    agent_id: str
    stance: Literal["interested", "maybe", "no"] = Field(description="The decision being explained, copied unchanged")
    reason: str = Field(description="1-2 sentences, Egyptian colloquial Arabic, first person")


class ExplanationBatch(BaseModel):
    items: List[AgentExplanation]


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUM = re.compile(r"\d+(?:[.,]\d+)*")
NEG_COMMIT = ("مش هشتري", "مش هجرب", "مش هدفع", "مش هشترك", "مش هطلب", "مستحيل")
POS_COMMIT = ("أكيد هجرب", "هشتريه أكيد", "أكيد هشتري", "هشترك أكيد", "هطلبه أكيد")


def numbers_in(text):
    out = set()
    for m in NUM.findall(text.translate(DIGITS)):
        s = m.replace(",", "")
        try:
            out.add(round(float(s), 2))
        except ValueError:
            continue
    return out


def check_explanation(item, decision, prompt_text):
    """None if the text may be used; otherwise the reason it is rejected."""
    text = (item.reason or "").strip()
    if item.stance != decision:
        return f"stance mismatch ({item.stance} vs computed {decision})"
    if not text:
        return "empty text"
    if len(text) > 500:
        return "text too long"
    if not any("؀" <= ch <= "ۿ" for ch in text):
        return "no Arabic text"
    if decision == "interested" and any(x in text for x in NEG_COMMIT):
        return "text refuses although the computed decision is interested"
    if decision == "no" and any(x in text for x in POS_COMMIT) and not any(x in text for x in NEG_COMMIT):
        return "text commits to buy although the computed decision is no"
    extra = numbers_in(text) - numbers_in(prompt_text)
    if extra:
        return f"unsupported number(s) {sorted(extra)[:3]}"
    return None


def agent_prompt(p, r, persona_text, heard=None, prev=None):
    """Prompt block for one agent: its facts, the computed result and, for a change, what it heard."""
    main = OBJECTIONS.get(r["objection"]) if r["objection"] != "none" else None
    mot = ", ".join(MOTIVATIONS.get(m, m) for m in r.get("motivations") or []) or "-"
    needs = ", ".join(INFO_NEEDS.get(m, m) for m in r.get("info_needs") or []) or "-"
    lines = [f"### agent_id: {r['agent_id']}", persona_text,
             f"Computed decision: {r['decision']} (stated intent {r['intent']} of 5)",
             f"Main objection: {main or 'none'}", f"Motivations: {mot}", f"Open questions: {needs}"]
    if prev is not None:
        lines.append(f"Previous decision: {prev['decision']} (intent {prev['intent']}); it changed after hearing:")
        lines += [f"- {m['name']}: \"{m['reason']}\" ({m['decision']})" for m in (heard or [])[:3]]
        lines.append("Explain the change, citing what they heard.")
    return "\n".join(lines)


class Explainer:
    """Writes explanations for a list of (persona, reaction, prompt) items; replaces `reason` in place."""
    cache: dict = {}
    CACHE_MAX = 5000

    def __init__(self, brief_text, batch_size=None):
        self.brief_text = brief_text
        self.batch_size = batch_size or int(os.environ.get("SES_EXPLAIN_BATCH", "8"))
        self.calls = 0
        self.failures = 0
        self.first_error = None
        self.rejected = 0
        self.cached = 0

    @staticmethod
    def key(p, r, brief, prev=None):
        return (p["id"], brief["product"], brief["price"], brief.get("message", ""), r["decision"], r["intent"],
                r["objection"], tuple(r.get("motivations") or []), prev["intent"] if prev else None,
                tuple(r.get("influenced_by") or []))

    async def explain(self, items, brief):
        """items: [(persona, reaction, agent_prompt_text, prev_or_None)]. Mutates each reaction."""
        todo = []
        for p, r, text, prev in items:
            k = self.key(p, r, brief, prev)
            if k in self.cache:
                r["reason"], r["text_engine"] = self.cache[k], "llm"
                r.setdefault("text_flags", []).append("explanation reused from cache")
                self.cached += 1
            else:
                todo.append((p, r, text, prev, k))
        batches = [todo[i:i + self.batch_size] for i in range(0, len(todo), self.batch_size)]
        await asyncio.gather(*[self._batch(b) for b in batches])

    async def _batch(self, batch):
        user = self.brief_text + "\n\n" + TEMPLATE + "\n\n".join(text for _, _, text, _, _ in batch)
        self.calls += 1
        try:
            out = await get_provider().parse(role="consumer", user=user, output_format=ExplanationBatch, system=SYSTEM,
                                             prompt_id=PROMPT_ID, template=TEMPLATE, max_tokens=300 + 250 * len(batch))
        except Exception as e:
            self.failures += 1
            self.first_error = self.first_error or f"{type(e).__name__}: {str(e)[:300]}"
            for _, r, _, _, _ in batch:
                r["engine_note"] = f"rules text fallback ({type(e).__name__})"
            return
        by_id = {it.agent_id: it for it in out.items}
        for _, r, text, _, k in batch:
            it = by_id.get(r["agent_id"])
            problem = "no explanation returned" if it is None else check_explanation(it, r["decision"], self.brief_text + "\n" + text)
            if problem:
                self.rejected += 1
                r.setdefault("text_flags", []).append(f"llm explanation rejected: {problem}")
                r["engine_note"] = "rules text: llm explanation rejected"
                continue
            r["reason"], r["text_engine"] = it.reason.strip(), "llm"
            if len(self.cache) < self.CACHE_MAX:
                self.cache[k] = r["reason"]

    def report(self):
        return {"explanation_calls": self.calls, "explanation_failures": self.failures,
                "explanations_rejected": self.rejected, "explanations_cached": self.cached,
                "batch_size": self.batch_size, "first_error": self.first_error}
