"""Creative assessment (task M3-11; blueprint 7.6, 8.9).

    a = await assess({"message": "...", "slogan": "...", "brand_name": "...", "product_description": "...",
                      "image": {"media_type": "image/png", "data": "<base64>"}}, engine="llm")

Two steps, so a language model never sets a number (CLAUDE.md: numbers come from models, the LLM writes language):

1. Observations: what the creative says. The rules extractor reads text only: benefit, proof, superlative,
   emotional, urgency and jargon cues, price mention, Latin/Franco-Arabic mixing, long sentences. With
   engine="llm" Claude (vision for images) also lists claims, confusing phrases, positive and negative
   interpretations, image observations and copy suggestions; these are merged with the rules observations.
2. Dimensions (0-1): a fixed rubric over the observation counts (RUBRIC below). The behaviour model reads
   clarity, language_ambiguity, relevance, credibility, emotional_appeal, differentiation and purchase_motivation
   (behavior.model.creative_appeal). memorability_proxy is a *model proxy*, never a measured memory result.

Every assessment is status "assumption" with method_key "heuristic" or "llm_observations+rubric".
"""
import re

from pydantic import BaseModel, Field

RUBRIC_VERSION = "creative-rubric-1.0"
METHODS = {"heuristic": "rules text cues + rubric (text only)",
           "llm_observations+rubric": "Claude observations (text and image) + rules cues, scored by a fixed rubric"}

# Cue lexicons (normalised Egyptian Arabic and common English/Franco terms). Assumptions, listed for review.
BENEFIT = {"توفير", "وفر", "اوفر", "ارخص", "سريع", "بسرعه", "توصيل", "جوده", "طازه", "طازج", "ضمان", "مجاني", "مجانا", "خصم",
           "عرض", "صحي", "طبيعي", "سهل", "مريح", "قريب", "استرجاع", "free", "fast", "delivery", "discount", "fresh", "save"}
PROOF = {"مجرب", "شهاده", "تقييم", "تقييمات", "عملاء", "زبون", "زباين", "معتمد", "مرخص", "مضمون", "مضمونه", "تحليل", "ضمان", "استرجاع", "certified", "rated"}
SUPERLATIVE = {"الافضل", "احسن", "الاحسن", "الاول", "مفيش زيه", "الوحيد", "رقم", "100", "best", "number one", "#1"}
EMOTION = {"عيله", "عيلتك", "ولادك", "اولادك", "بيتك", "امان", "راحه", "فرحه", "حب", "صحتك", "امك", "ستك", "لمه", "family", "love"}
URGENCY = {"دلوقتي", "النهارده", "الحق", "محدود", "محدوده", "اخر", "فرصه", "now", "today", "limited"}
JARGON = {"app", "download", "promo", "code", "cashback", "voucher", "checkout", "اونلاين", "ابلكيشن", "ابليكيشن", "تطبيق", "لينك",
          "بروموكود", "كاش", "باك", "subscribe", "اشتراك"}
PRICE = re.compile(r"(\d+\s*(ج|جنيه|جنية|egp|le|l\.e)\b)|(جنيه)|(egp)", re.I)
LATIN = re.compile(r"[A-Za-z]")
FRANCO = re.compile(r"\b[a-z]*[2375689][a-z]+\b|\b[a-z]+[2375689][a-z]*\b", re.I)
AR_NORM = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": ""})
LONG_SENTENCE = 18


def clamp01(x):
    return max(0.0, min(1.0, x))


def norm(text):
    return re.sub(r"[ً-ٰٟ]", "", (text or "").lower()).translate(AR_NORM)


def _text(c):
    return " . ".join(x for x in (c.get("slogan"), c.get("message"), c.get("text_in_image")) if x)


def _hits(text, lex):
    t = f" {norm(text)} "
    return sorted({w for w in lex if f" {w} " in t or (len(w) > 4 and w in t)})


def observe(c):
    """Rules observations from the creative's text (no image reading)."""
    text = _text(c)
    t = norm(text)
    words = re.findall(r"\w+", t)
    sentences = [s.strip() for s in re.split(r"[.!؟?\n،,]+", text) if s.strip()]
    latin = len(LATIN.findall(text))
    letters = len(re.findall(r"[^\W\d_]", text)) or 1
    brand = norm(c.get("brand_name") or "")
    prod_words = {w for w in re.findall(r"\w+", norm(c.get("product_description") or "") + " " + norm(c.get("product") or "")) if len(w) > 2}
    return {
        "words": len(words), "sentences": len(sentences),
        "benefits": _hits(text, BENEFIT), "proof": _hits(text, PROOF), "superlatives": _hits(text, SUPERLATIVE),
        "emotional_cues": _hits(text, EMOTION), "urgency": _hits(text, URGENCY), "jargon": _hits(text, JARGON),
        "price_mentioned": bool(PRICE.search(t)), "brand_mentioned": bool(brand) and brand in t,
        "latin_share": round(latin / letters, 2), "franco_words": sorted(set(FRANCO.findall(text)))[:5],
        "long_sentences": [s for s in sentences if len(s.split()) > LONG_SENTENCE],
        "product_overlap": round(len(prod_words & set(words)) / len(prod_words), 2) if prod_words else None,
        "has_image": bool(c.get("image")),
    }


def score(o, llm=None):
    """RUBRIC: dimensions 0-1 from observation counts. llm = merged LLM observations (counts only are used)."""
    llm = llm or {}
    confusing = len(o["long_sentences"]) + len(llm.get("confusing_phrases", []))
    unsupported = len(o["superlatives"]) + sum(1 for x in llm.get("claims", []) if not x.get("supported"))
    supported = len(o["proof"]) + sum(1 for x in llm.get("claims", []) if x.get("supported"))
    benefits = len(set(o["benefits"]) | set(llm.get("benefits", [])))
    emotion = len(set(o["emotional_cues"]) | set(llm.get("emotional_cues", [])))
    negatives = len(llm.get("negative_interpretations", []))
    length_pen = 0.0 if o["words"] <= 25 else min(0.3, (o["words"] - 25) / 100)
    d = {
        "clarity": clamp01(0.75 - 0.12 * confusing - length_pen + 0.05 * (o["sentences"] <= 3)),
        "language_ambiguity": clamp01(0.1 + 0.6 * o["latin_share"] + 0.08 * len(o["jargon"]) + 0.1 * len(o["franco_words"])
                                      + 0.05 * confusing),
        "relevance": clamp01(0.4 + 0.08 * benefits + 0.3 * (o["product_overlap"] or 0) + 0.05 * o["price_mentioned"]),
        "credibility": clamp01(0.55 + 0.08 * supported - 0.1 * unsupported - 0.05 * negatives),
        "emotional_appeal": clamp01(0.35 + 0.12 * emotion + 0.03 * len(o["urgency"])),
        "differentiation": clamp01(0.35 + 0.06 * benefits + 0.1 * o["brand_mentioned"] + 0.05 * supported - 0.05 * unsupported),
        "purchase_motivation": clamp01(0.35 + 0.07 * benefits + 0.08 * o["price_mentioned"] + 0.05 * len(o["urgency"])
                                       + 0.04 * supported),
    }
    d["comprehension"] = clamp01(d["clarity"] - 0.25 * d["language_ambiguity"])
    d["memorability_proxy"] = clamp01(0.3 + 0.2 * (o["words"] <= 12) + 0.15 * o["brand_mentioned"] + 0.08 * emotion
                                      - 0.05 * confusing)
    return {k: round(v, 3) for k, v in d.items()}


def suggestions(o, c):
    """Rules copy suggestions; each says why."""
    out = []
    for s in o["superlatives"]:
        out.append({"original": s, "suggested": "a checkable proof (rating, guarantee, number of customers)",
                    "reason": "unsupported superlative lowers credibility"})
    for j in o["jargon"]:
        out.append({"original": j, "suggested": "a plain Egyptian Arabic word", "reason": "jargon is harder for offline and older audiences"})
    for s in o["long_sentences"]:
        out.append({"original": s, "suggested": "split into two short sentences", "reason": f"more than {LONG_SENTENCE} words"})
    if not o["price_mentioned"]:
        out.append({"original": None, "suggested": "state the price", "reason": "price is the most common objection in this model"})
    if c.get("brand_name") and not o["brand_mentioned"]:
        out.append({"original": None, "suggested": f"mention {c['brand_name']}", "reason": "the brand name is not in the copy"})
    return out


class Claim(BaseModel):
    text: str
    supported: bool = Field(description="True only if the creative itself gives evidence for it")


class Phrase(BaseModel):
    phrase: str
    why: str


class Suggestion(BaseModel):
    original: str | None = None
    suggested: str
    reason: str


class CreativeObservations(BaseModel):
    """What Claude observes. No scores: the rubric turns observations into numbers."""
    main_message: str
    claims: list[Claim] = []
    benefits: list[str] = []
    emotional_cues: list[str] = []
    confusing_phrases: list[Phrase] = []
    positive_interpretations: list[str] = []
    negative_interpretations: list[str] = []
    image_observations: list[str] = []
    text_in_image: str | None = None
    suggestions: list[Suggestion] = []


SYSTEM = ("You review a marketing creative for Egyptian consumers. Describe only what the creative contains and how "
          "a typical Egyptian reader could read it. Do not score it. Quote phrases exactly. Interpretations and "
          "suggestions in the creative's language. A claim is supported only if the creative itself gives evidence.")
TEMPLATE = "Creative to review (brand, product, slogan, ad text; image attached if any):"


def _prompt(c):
    parts = [TEMPLATE] + [f"{k}: {c[k]}" for k in ("brand_name", "product_description", "slogan", "message") if c.get(k)]
    blocks = []
    if c.get("storyboard"):
        from services.simulation.creative import storyboard as SB
        blocks, sb_text = SB.prompt_blocks(c["storyboard"], c.get("frames"))
        parts.append(sb_text)
    text = "\n".join(parts)
    img = c.get("image")
    if img:
        blocks = [{"type": "image", "source": {"type": "base64", "media_type": img["media_type"], "data": img["data"]}}] + blocks
    return blocks + [{"type": "text", "text": text}] if blocks else text


async def assess(c, engine="rules", provider=None):
    """Creative dict for brief["creative"]: dimensions, observations, suggestions, method and limitations."""
    limitations = ["dimension scores come from a fixed rubric over observed cues: a screening estimate, not a measured "
                   "human response", "memorability_proxy is a model proxy, not a measured memory result"]
    llm, method, error = None, "heuristic", None
    if c.get("storyboard") is not None:
        from services.simulation.creative import storyboard as SB
        SB.validate(c["storyboard"])  # bad input fails before any model call
    if engine == "llm":
        try:
            from services.llm import get_provider
            from services.llm.registry import ROLE_MODELS
            role = "creative" if "creative" in ROLE_MODELS else "report"
            out = await (provider or get_provider()).parse(role=role, user=_prompt(c), output_format=CreativeObservations,
                                                           system=SYSTEM, prompt_id="creative_observations", template=TEMPLATE)
            llm = out.model_dump()
            method = "llm_observations+rubric"
        except Exception as e:  # keep the rules assessment and say so
            error = f"{type(e).__name__}: {str(e)[:200]}"
    sb = c.get("storyboard")
    if sb:
        from services.simulation.creative import storyboard as SB
        so = SB.observe(sb, c.get("brand_name"))
        c = {**c, "message": " . ".join(x for x in (c.get("message"), SB.text(sb)) if x)}
        if c.get("frames") and not llm:
            limitations.append("key frames were not read (rules engine reads text only)")
        limitations.append("video files are not read: the concept is tested as storyboarded")
    o = observe({**c, "text_in_image": (llm or {}).get("text_in_image")})
    if c.get("image") and not llm:
        limitations.append("the image was not read (rules engine reads text only)")
    if error:
        limitations.append(f"LLM observations failed, rules only ({error})")
    dims = score(o, llm)
    sugg = suggestions(o, c) + ((llm or {}).get("suggestions") or [])
    rubric = RUBRIC_VERSION
    if sb:
        dims = SB.adjust(dims, so)
        sugg = SB.suggestions(so, c.get("brand_name")) + sugg
        o["storyboard"] = so
        rubric += "+storyboard-1.0"
    return {
        "creative_id": c.get("creative_id") or c.get("id"), "name": c.get("name"),
        "dimensions": dims, "observations": o, "llm_observations": llm,
        "confusing_phrases": [{"phrase": s, "why": f"more than {LONG_SENTENCE} words"} for s in o["long_sentences"]]
        + ((llm or {}).get("confusing_phrases") or []),
        "interpretations": {"positive": (llm or {}).get("positive_interpretations", []),
                            "negative": (llm or {}).get("negative_interpretations", [])},
        "suggestions": sugg, "method_key": method, "method": METHODS[method], "rubric": rubric,
        "status": "assumption", "limitations": limitations,
    }


def apply_fatigue(a, exposures, wear_rate=None):
    """Message fatigue for a repeated-exposure scenario: persuasive dimensions shrink toward neutral (0.5) as
    1 / (1 + rate x (exposures - 1)). The wear-out rate is an assumption (faster for low differentiation and
    low emotional appeal); it is not measured."""
    d = a["dimensions"]
    rate = wear_rate if wear_rate is not None else 0.15 * (1.5 - 0.5 * d["differentiation"] - 0.5 * d["emotional_appeal"])
    f = 1 / (1 + rate * max(0, exposures - 1))
    nd = dict(d)
    for k in ("emotional_appeal", "differentiation", "purchase_motivation", "relevance"):
        nd[k] = round(0.5 + (d[k] - 0.5) * f, 3)
    return {**a, "dimensions": nd, "fatigue": {"exposures": exposures, "wear_rate": round(rate, 3), "retained": round(f, 3),
                                               "status": "assumption", "method": "hyperbolic wear-out toward neutral"}}


def fatigue_curve(a, max_exposures=8):
    return [{"exposures": k, "retained": apply_fatigue(a, k)["fatigue"]["retained"]} for k in range(1, max_exposures + 1)]
