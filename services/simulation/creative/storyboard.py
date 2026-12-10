"""Video concept / storyboard input for creative tests (task M3-13; blueprint 7.6 "video concept or storyboard").

A storyboard is a list of scenes: {"text": on-screen text, "voiceover": spoken words, "visual": what is shown,
"duration_s": seconds}. Optional key frames (images) can be attached as creative["frames"] for Claude vision.
Video files are not read: the test is of the *concept*, as storyboarded.

Timing cues add to the creative rubric (adjust): a brand that appears late or never, voiceover faster than
SPEECH_MAX words a second, and length beyond LONG_S seconds. Thresholds are assumptions, listed here for review.
"""
import re

from services.simulation.creative.assess import clamp01, norm

SPEECH_MAX = 2.5   # words a second; faster voiceover is hard to follow (assumption)
LONG_S = 30        # seconds; longer concepts lose clarity on social feeds (assumption)
MAX_SCENES = 20
MAX_FRAMES = 6


def validate(sb):
    if not isinstance(sb, list) or not 1 <= len(sb) <= MAX_SCENES:
        raise ValueError(f"a storyboard has 1 to {MAX_SCENES} scenes")
    for i, s in enumerate(sb, 1):
        if not any(s.get(k) for k in ("text", "voiceover", "visual")):
            raise ValueError(f"scene {i} is empty")
        d = s.get("duration_s")
        if d is not None and not 0 < float(d) <= 120:
            raise ValueError(f"scene {i}: duration_s must be in (0, 120]")


def text(sb):
    """All words a viewer reads or hears, in scene order."""
    return " . ".join(x for s in sb for x in (s.get("text"), s.get("voiceover")) if x)


def observe(sb, brand_name=None):
    validate(sb)
    brand = norm(brand_name or "")
    t0, first_brand_scene, first_brand_s, price_scene, fast = 0.0, None, None, None, []
    durations = [float(s.get("duration_s") or 0) for s in sb]
    known = all(d > 0 for d in durations)
    for i, (s, d) in enumerate(zip(sb, durations), 1):
        words = " ".join(x for x in (s.get("text"), s.get("voiceover"), s.get("visual")) if x)
        if brand and first_brand_scene is None and brand in norm(words):
            first_brand_scene, first_brand_s = i, (t0 if known else None)
        if price_scene is None and re.search(r"\d+\s*(ج|جنيه|egp)|جنيه|egp", norm(words)):
            price_scene = i
        vo = len(re.findall(r"\w+", s.get("voiceover") or ""))
        if d > 0 and vo / d > SPEECH_MAX:
            fast.append(i)
        t0 += d
    total = t0 if known else None
    return {"scenes": len(sb), "duration_s": total, "durations_known": known, "brand_first_scene": first_brand_scene,
            "brand_first_s": first_brand_s, "price_scene": price_scene, "fast_voiceover_scenes": fast,
            "brand_late": first_brand_scene is not None and first_brand_scene > max(1, round(len(sb) / 3)),
            "brand_missing": bool(brand) and first_brand_scene is None}


def adjust(dims, so):
    """Rubric additions for storyboards (version suffix '+storyboard-1.0')."""
    d = dict(dims)
    if so["brand_missing"]:
        d["memorability_proxy"] -= 0.15
        d["differentiation"] -= 0.05
    elif so["brand_late"]:
        d["memorability_proxy"] -= 0.08
    if so["fast_voiceover_scenes"]:
        d["clarity"] -= 0.05 * min(3, len(so["fast_voiceover_scenes"]))
    if so["duration_s"] and so["duration_s"] > LONG_S:
        d["clarity"] -= min(0.15, 0.01 * (so["duration_s"] - LONG_S))
    d = {k: round(clamp01(v), 3) for k, v in d.items()}
    d["comprehension"] = round(clamp01(d["clarity"] - 0.25 * d["language_ambiguity"]), 3)
    return d


def suggestions(so, brand_name=None):
    out = []
    if so["brand_missing"]:
        out.append({"original": None, "suggested": f"show or say {brand_name} in the first scenes", "reason": "brand never appears"})
    elif so["brand_late"]:
        out.append({"original": f"brand first in scene {so['brand_first_scene']}", "suggested": "bring the brand into the first third",
                    "reason": "late branding weakens recall (model proxy)"})
    for i in so["fast_voiceover_scenes"]:
        out.append({"original": f"scene {i} voiceover", "suggested": "cut words or lengthen the scene",
                    "reason": f"faster than {SPEECH_MAX} words a second"})
    if so["duration_s"] and so["duration_s"] > LONG_S:
        out.append({"original": f"{so['duration_s']:g} s", "suggested": f"a cut of {LONG_S} s or less", "reason": "long for social feeds"})
    if so["price_scene"] is None:
        out.append({"original": None, "suggested": "state the price in a scene", "reason": "no price in the concept"})
    return out


def prompt_blocks(sb, frames=None):
    """Text block describing the scenes and up to MAX_FRAMES image blocks (key frames)."""
    lines = ["Storyboard (scene: on-screen text | voiceover | visual | seconds):"]
    for i, s in enumerate(sb, 1):
        lines.append(f"{i}: {s.get('text') or '-'} | {s.get('voiceover') or '-'} | {s.get('visual') or '-'} | {s.get('duration_s') or '?'}")
    blocks = [{"type": "image", "source": {"type": "base64", "media_type": f["media_type"], "data": f["data"]}}
              for f in (frames or [])[:MAX_FRAMES]]
    return blocks, "\n".join(lines)
