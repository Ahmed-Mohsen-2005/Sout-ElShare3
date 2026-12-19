"""Rules reading of a brief (issue #83, audit F03 and F18): which prices it states and which one is current,
which discounts and ordering channels it proposes, and a short product name.

Used when no LLM is configured. Pure and deterministic: no I/O, no model. A number is never turned into a price
unless the text supports it, and an unsure product name is flagged for the user to check (never hidden).
"""
import re
from dataclasses import dataclass, field
from typing import Optional

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUM = re.compile(r"\d+(?:\.\d+)?")
CURRENCY_AFTER = re.compile(r"^\s*(?:egp\b|le\b|l\.e\b\.?|pounds?\b|جنيه|جنية|جنيهات|ج\.م|ج\b|geneh\b|gneh\b|genih\b|ginih\b|geneih\b)")
CURRENCY_BEFORE = re.compile(r"(?:\begp|\ble|\bl\.e\.?)\s*$")
PERCENT_AFTER = re.compile(r"^\s*(?:%|٪|percent\b|per cent\b|pct\b|في المي[ةه]|في المائة|بالمي[ةه])")
DISCOUNT_BEFORE = re.compile(r"(?:خصم|تخفيض|discount of|discount)\s*$")
DURATION_AFTER = re.compile(r"^\s*(?:hours?\b|hrs?\b|minutes?\b|mins?\b|days?\b|weeks?\b|months?\b|years?\b|"
                            r"ساع[ةه]|ساعات|دقيق[ةه]|دقايق|دقائق|يوم|أيام|ايام|أسبوع|اسبوع|شهور|سن[ةه]|سنين|sa3a\b|yom\b)")
COUNT_AFTER = re.compile(r"^\s*(?:orders?\b|customers?\b|clients?\b|people\b|persons?\b|users?\b|families\b|households?\b|"
                         r"branches\b|stores\b|shops\b|items?\b|agents?\b|times?\b|km\b|kg\b|طلبات|طلب\b|عميل|عملاء|"
                         r"شخص|أشخاص|ناس|أسر[ةه]|أسر\b|فرع|فروع|مرات|مر[ةه]|كيلو)")
# A bare number (no unit) next to one of these still reads as a price ("compare with 5", "10 or 5 EGP").
BARE_PRICE_NEXT = re.compile(r"^\s*(?:$|[.,;:!?)\]،؛؟]|or\b|and\b|to\b|vs\.?|versus\b|instead\b|per\b|each\b|a\b|an\b|"
                             r"for\b|with\b|أو\b|او\b|ولا\b|و\b|بدل|لل|للطلب|walla\b|aw\b|bas\b)")
CLAUSE = re.compile(r"[.;!?\n،؛؟,]+")
CURRENT_MARKERS = [r"\btoday\b", r"\bcurrently\b", r"\bcurrent\b", r"\bnow\b", r"\bexisting\b", r"\bat the moment\b",
                   r"\bdelwa2ty\b", r"\bdilwa2ti\b", r"\b7alyan\b", "الحالي", "حاليا", "حالياً", "دلوقتي", "النهارده", "النهاردة"]
INSTEAD_MARKERS = [r"\binstead of\b", r"\brather than\b", "بدل", r"\bbadal\b"]
CHANNEL_WORDS = [  # (pattern, engine channel key, label)
    (r"\bwhats ?app\b", "delivery", "WhatsApp ordering"), ("واتس ?اب", "delivery", "WhatsApp ordering"),
    (r"\bby phone\b|\bphone\b|\bcall\b|\btelephone\b", "delivery", "phone ordering"),
    ("تليفون|تلفون|بالتليفون|مكالم", "delivery", "phone ordering"),
    (r"\bin[- ]store\b|\bstore\b|\bbranch\b|\bshop\b", "store", "in-store"), ("محل|فرع", "store", "in-store"),
    (r"\bonline\b|\bwebsite\b|\bapp\b", "online", "online / app"), ("تطبيق|أونلاين|اونلاين|أبلكيشن", "online", "online / app"),
]
BASE_CHANNEL = [  # the brief's own channel, same word lists the legacy regex parser has always used
    ("store", ("store", "shop", "branch", "محل", "فرع")),
    ("online", ("app", "online", "website", "أبلكيشن", "تطبيق", "اونلاين", "أونلاين", "موقع")),
    ("delivery", ("delivery", "توصيل", "دليفري")),
]
SERVICE_EN = {"app", "application", "service", "delivery", "subscription", "course", "clinic", "pharmacy", "platform",
              "tawseel", "store", "shop", "plan", "package", "bundle"}
SERVICE_AR = ("تطبيق", "خدمة", "خدمه", "توصيل", "اشتراك", "كورس", "صيدلية", "صيدليه", "عيادة", "منصة", "باقة")
LEAD_STOP = {"a", "an", "the", "we", "our", "my", "i", "us", "launch", "launching", "should", "want", "wants", "to",
             "plan", "planning", "run", "running", "start", "starting", "open", "opening", "new", "is", "are", "for",
             "3ayez", "3ayzeen", "3ayzin", "a3mel", "n3mel", "ne3mel", "3andena", "3andy", "el", "fel"}
EN_BREAK = {"in", "at", "on", "for", "with", "is", "are", "was", "fee", "price", "costs", "cost", "charges", "from",
            "that", "which", "who", "today", "and", "or", "of", "to", "by", "fel", "fi", "f"}
AR_PREFIX_STOP = ("نفسنا", "عايزين", "عايز", "عاوزين", "عاوز", "نعمل", "هنعمل", "نطلق", "هنطلق", "إحنا", "احنا")
AR_BREAK = ("في", "فى", "بسعر", "ب", "عشان", "علشان", "و", "أو", "او", "ولا", "مع", "من", "سعر", "رسوم")
LABEL_WORDS, LABEL_CHARS = 6, 48


@dataclass
class OfferMentions:
    prices: list = field(default_factory=list)        # EGP amounts in order of first mention, de-duplicated
    baseline_price: Optional[float] = None            # the current price
    baseline_reason: str = "none"                     # "marked as current" | "first mentioned" | "none"
    discounts_pct: list = field(default_factory=list) # e.g. [30.0] from "30% off", "خصم 30%", "30 في المية"
    discount_messages: list = field(default_factory=list)  # the clause stating each discount, for the scenario message
    channels: list = field(default_factory=list)      # engine channel keys proposed as alternatives
    channel_labels: list = field(default_factory=list)
    base_channel: str = "online"
    product: str = ""
    product_needs_review: bool = False
    non_prices: set = field(default_factory=set)      # numbers read as discounts, durations, counts or years


def normalize(text: str) -> str:
    """Arabic-Indic digits to ASCII, thousands separators dropped (1,500 -> 1500)."""
    t = (text or "").translate(ARABIC_DIGITS)
    return re.sub(r"(?<=\d)[,٬](?=\d{3}\b)", "", t)


def base_channel(text: str, default: str = "online") -> str:
    t = normalize(text).lower()
    for key, words in BASE_CHANNEL:
        if any(w in t for w in words):
            return key
    return default


def _classify(t: str) -> list:
    """[(value, kind, start, end)] for every number; kind is price, bare, discount, duration, count or year."""
    out = []
    for m in NUM.finditer(t):
        v, after, before = float(m.group()), t[m.end():], t[:m.start()]
        if (before[-1:].isalpha() or after[:1].isalpha()) and not CURRENCY_AFTER.match(after):
            continue  # a digit inside a word: Franco-Arabic letters (3ayez, delwa2ty, 7alyan), not a number
        if PERCENT_AFTER.match(after) or DISCOUNT_BEFORE.search(before[-20:]):
            kind = "discount"
        elif CURRENCY_AFTER.match(after) or CURRENCY_BEFORE.search(before[-6:]):
            kind = "price"
        elif DURATION_AFTER.match(after):
            kind = "duration"
        elif COUNT_AFTER.match(after):
            kind = "count"
        elif m.group().isdigit() and len(m.group()) == 4 and 1900 <= v <= 2100:
            kind = "year"
        elif before.endswith(("-", "/")) or after.startswith(("-", "/", "st", "nd", "rd", "th")):
            kind = "other"  # 24/7, first-2, 3rd
        else:
            kind = "bare" if BARE_PRICE_NEXT.match(after) else "other"
        out.append((v, kind, m.start(), m.end()))
    return out


def _price_spans(nums: list) -> list:
    if any(k == "price" for _, k, _, _ in nums):  # currency stated: currency-marked prices, plus bare ones next to them
        return [(v, s, e) for v, k, s, e in nums if k in ("price", "bare")]
    return [(v, s, e) for v, k, s, e in nums if k in ("bare", "other")]  # no currency anywhere: every plain number


def _clauses(t: str) -> list:
    spans, start = [], 0
    for m in CLAUSE.finditer(t):
        if m.start() > start:
            spans.append((start, m.start()))
        start = m.end()
    if start < len(t):
        spans.append((start, len(t)))
    return spans


def _baseline(t: str, prices: list):
    """The price nearest a 'current' marker in the same clause ('X instead of Y': Y); else the first mentioned."""
    if not prices:
        return None, "none"
    hits = []
    for pat in CURRENT_MARKERS:
        hits += [(m.start(), m.end(), False) for m in re.finditer(pat, t)]
    for pat in INSTEAD_MARKERS:
        hits += [(m.start(), m.end(), True) for m in re.finditer(pat, t)]
    clauses = _clauses(t)
    for ms, me, instead in sorted(hits):
        cs, ce = next(((a, b) for a, b in clauses if a <= ms < b), (0, len(t)))
        inside = [(v, s, e) for v, s, e in prices if cs <= s < ce]
        if instead:
            inside = [p for p in inside if p[1] >= me]
        if inside:
            v = min(inside, key=lambda p: min(abs(p[1] - me), abs(ms - p[2])))[0]
            return v, "marked as current"
    return prices[0][0], "first mentioned"


def _clause_text(t_orig: str, t: str, pos: int) -> str:
    cs, ce = next(((a, b) for a, b in _clauses(t) if a <= pos < b), (0, len(t)))
    s = t_orig[cs:ce].strip()
    s = re.sub(r"^(?:or|and|but|so|أو|او|و|ولا)\s+", "", s, flags=re.I)
    return s[:200]


def _channels(t: str, base: str) -> tuple:
    found = []
    for pat, key, label in CHANNEL_WORDS:
        m = re.search(pat, t)
        if m and key != base:
            found.append((m.start(), key, label))
    keys, labels = [], []
    for _, key, label in sorted(found):
        if key not in keys:
            keys.append(key)
            labels.append(label)
    return keys, labels


def _words(s: str) -> list:
    return re.findall(r"[\w'\-]+", s)


def _ar_break(w: str) -> bool:
    return w in AR_BREAK or w.isdigit() or w.startswith(("بسعر", "بـ")) or w.isascii()


def _product(text: str, cat_words: Optional[dict]) -> tuple:
    t = normalize(text).strip()
    q = re.search(r"[\"“«]([^\"”»\n]{2,60})[\"”»]", t)
    if q:
        return q.group(1).strip(), False
    for clause in CLAUSE.split(t):
        words = _words(clause)
        low = [w.lower() for w in words]
        for i, w in enumerate(low):
            if w in SERVICE_EN:  # English order: modifiers before the head ("Grocery delivery app")
                j = i
                while j + 1 < len(low) and low[j + 1] in SERVICE_EN and j - i < 2:
                    j += 1
                k = i
                while k > 0 and j - (k - 1) < LABEL_WORDS and low[k - 1] not in EN_BREAK and not low[k - 1].isdigit():
                    k -= 1
                while k < i and low[k] in LEAD_STOP:
                    k += 1
                return " ".join(words[k:j + 1]), False
            if any(w.startswith(sv) or w.startswith("ل" + sv) or w.startswith("و" + sv) for sv in SERVICE_AR):
                j = i  # Arabic order: head first ("تطبيق توصيل أدوية")
                while j + 1 < len(words) and j - i < 2 and not _ar_break(words[j + 1]):
                    j += 1
                return " ".join(words[i:j + 1]), False
    if cat_words is None:
        from services.api.app.main import CAT_WORDS as cat_words  # lazy: main imports the API routers
    low_t = t.lower()
    for words in cat_words.values():
        for phrase in words:
            m = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", low_t)
            if m:
                before = [w for w in _words(t[:m.start()])[-2:] if w.lower() not in LEAD_STOP and w not in AR_PREFIX_STOP]
                after = [w for w in _words(t[m.end():])[:2] if w.lower() not in EN_BREAK and w not in AR_BREAK
                         and not w.isdigit()]
                after = after[:1] if after and after[0].lower() in EN_BREAK else after
                return " ".join([*before, t[m.start():m.end()], *after]).strip(), False
    first = " ".join(_words(t)[:LABEL_WORDS])
    if len(first) > LABEL_CHARS:
        first = first[:LABEL_CHARS].rstrip()
    return (first + "..." if first else ""), True


def extract(text: str, *, cat_words: Optional[dict] = None) -> OfferMentions:
    t_orig = normalize(text)
    t = t_orig.lower()
    nums = _classify(t)
    spans = [p for p in _price_spans(nums) if p[0] > 0]
    prices = list(dict.fromkeys(v for v, _, _ in spans))  # first-mention order, de-duplicated
    baseline, reason = _baseline(t, spans)  # every mention: "10 or 15 ..., 15 is the current one"
    discounts, messages = [], []
    for v, k, s, _ in nums:
        if k == "discount" and 0 < v <= 90 and v not in discounts:
            discounts.append(v)
            messages.append(_clause_text(t_orig, t, s))
    base = base_channel(t)
    keys, labels = _channels(t, base)
    product, review = _product(text, cat_words)
    return OfferMentions(
        prices=prices, baseline_price=baseline, baseline_reason=reason, discounts_pct=discounts,
        discount_messages=messages, channels=keys, channel_labels=labels, base_channel=base, product=product,
        product_needs_review=review,
        non_prices={v for v, k, _, _ in nums if k in ("discount", "duration", "count", "year")} - set(prices))
