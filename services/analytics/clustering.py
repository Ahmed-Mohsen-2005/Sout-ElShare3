"""Objection and motivation themes (task M3-07; blueprint 7.7, 12.3: sentence embeddings + K-means).

Texts are the agents' final-round reasons (not interested -> objections; maybe/interested -> motivations).
Embeddings: sentence-transformers when SES_EMBEDDINGS=sentence-transformers and the package is installed
(multilingual MiniLM); otherwise a built-in TF-IDF of character 3-4-grams and words over normalised Arabic,
which needs no download and is deterministic. Clustering: spherical K-means with seeded k-means++ on unique
texts weighted by how many agents said them; k in 2..6 chosen by silhouette. Each theme reports its share of
agents with a bootstrap interval, the dominant structured key (objection or motivation from the behaviour
model), top words, the most typical quote and the most over-represented segment.
"""
import math
import os
import re
import zlib
from collections import Counter, defaultdict

from services.analytics import stats
from services.simulation.consumers.templates import MOTIVATIONS, OBJECTIONS
from services.simulation.rng import stream

DIM = 1 << 18
MAX_UNIQUE = 150
AR_NORM = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ـ": ""})
DIACRITICS = re.compile(r"[ً-ٰٟ]")
STOP = {"في", "من", "على", "و", "بس", "لو", "ان", "انا", "ده", "دي", "مش", "عشان", "حاجه", "اللي", "the", "a", "and", "to",
        "يا", "او", "كده", "ما", "مع", "عن", "هو", "هي", "لا", "الا", "كل", "جنيه"}


def normalise(text):
    t = DIACRITICS.sub("", text.lower()).translate(AR_NORM)
    return re.sub(r"[\d\W_]+", " ", t).strip()


def _h(s):
    return zlib.crc32(s.encode("utf-8")) % DIM


def _features(text):
    t = normalise(text)
    words = [w for w in t.split() if w not in STOP and len(w) > 1]
    f = Counter()
    padded = f" {' '.join(words) or t} "
    for n in (3, 4):
        for i in range(len(padded) - n + 1):
            f[_h("c:" + padded[i:i + n])] += 1
    for w in words:
        f[_h("w:" + w)] += 2
    return f, words


def _normalise_vec(v):
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    return {k: x / norm for k, x in v.items()}


def _dot(a, b):
    return sum(a[k] * b[k] for k in a.keys() & b.keys())


def embed(texts):
    """Unit-length sparse vectors {index: value} and the method used."""
    if os.environ.get("SES_EMBEDDINGS", "").lower() == "sentence-transformers":
        try:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
            dense = model.encode(texts, normalize_embeddings=True)
            return [{i: float(x) for i, x in enumerate(row)} for row in dense], "sentence-transformers paraphrase-multilingual-MiniLM-L12-v2"
        except Exception:
            pass
    feats = [_features(t)[0] for t in texts]
    df = Counter(k for f in feats for k in f)
    n = len(texts)
    vecs = [_normalise_vec({k: (1 + math.log(c)) * math.log((1 + n) / (1 + df[k])) + 1e-9 for k, c in f.items()}) for f in feats]
    return vecs, "TF-IDF of character 3-4-grams and words (normalised Arabic), hashed"


def _centroid(vecs, weights, members):
    c = defaultdict(float)
    for i in members:
        for k, x in vecs[i].items():
            c[k] += weights[i] * x
    return _normalise_vec(c)


def _kmeans_once(vecs, weights, k, rng, iters):
    m = len(vecs)
    first = rng.choices(range(m), weights=weights)[0]
    cents = [vecs[first]]
    while len(cents) < k:
        d = [w * max(0.0, 1 - max(_dot(v, c) for c in cents)) ** 2 for v, w in zip(vecs, weights)]
        if sum(d) <= 0:
            break
        cents.append(vecs[rng.choices(range(m), weights=d)[0]])
    labels = [0] * m
    for it in range(iters):
        new = [max(range(len(cents)), key=lambda j: (_dot(v, cents[j]), -j)) for v in vecs]
        if new == labels and it > 0:
            break
        labels = new
        cents = [(_centroid(vecs, weights, [i for i in range(m) if labels[i] == j]) if j in labels else cents[j]) for j in range(len(cents))]
    score = sum(w * _dot(v, cents[l]) for v, w, l in zip(vecs, weights, labels))
    return score, labels


def kmeans(vecs, weights, k, seed=7, iters=30, restarts=5):
    """Spherical K-means with seeded, weighted k-means++ initialisation; the best of `restarts` seeded runs by
    total weighted cosine similarity to the centroids (avoids poor local optima). Returns labels."""
    best = None
    for r in range(restarts):
        score, labels = _kmeans_once(vecs, weights, k, stream(seed, "kmeans", k, r), iters)
        if best is None or score > best[0] + 1e-12:
            best = (score, labels)
    return best[1]


def silhouette(sim, labels):
    """Mean silhouette with cosine distance from a precomputed similarity matrix."""
    m = len(labels)
    groups = defaultdict(list)
    for i, l in enumerate(labels):
        groups[l].append(i)
    if len(groups) < 2:
        return -1.0
    s = 0.0
    for i in range(m):
        own = [j for j in groups[labels[i]] if j != i]
        if not own:
            continue
        a = sum(1 - sim[i][j] for j in own) / len(own)
        b = min(sum(1 - sim[i][j] for j in g) / len(g) for l, g in groups.items() if l != labels[i])
        s += (b - a) / max(a, b, 1e-12)
    return s / m


def themes(people, final, group, seed=7):
    """group: 'objections' (agents not interested) or 'motivations' (maybe or interested)."""
    by_id = {p["id"]: p for p in people}
    if group == "objections":
        ids = [p["id"] for p in people if final[p["id"]]["intent"] < 4]
        key_of, names = (lambda r: r["objection"]), OBJECTIONS
    else:
        ids = [p["id"] for p in people if final[p["id"]]["intent"] >= 3]
        key_of, names = (lambda r: (r.get("motivations") or ["unspecified"])[0]), MOTIVATIONS
    if not ids:
        return {"themes": [], "n": 0, "method": None}
    texts = defaultdict(list)
    for i in ids:
        texts[final[i]["reason"]].append(i)
    uniq = sorted(texts, key=lambda t: (-len(texts[t]), t))
    core, rest = uniq[:MAX_UNIQUE], uniq[MAX_UNIQUE:]
    vecs, method = embed(core + rest)
    weights = [len(texts[t]) for t in core]
    cv = vecs[:len(core)]
    m = len(core)
    if m < 3:
        labels, k = [0] * m, 1
    else:
        sim = [[1.0] * m for _ in range(m)]
        for i in range(m):
            for j in range(i + 1, m):
                sim[i][j] = sim[j][i] = _dot(cv[i], cv[j])
        best = None
        for k in range(2, min(6, m - 1) + 1):
            lab = kmeans(cv, weights, k, seed)
            sc = silhouette(sim, lab)
            if best is None or sc > best[0] + 1e-9:
                best = (sc, lab, k)
        _, labels, k = best
    cents = {j: _centroid(cv, weights, [i for i in range(m) if labels[i] == j]) for j in set(labels)}
    all_labels = labels + [max(cents, key=lambda j: _dot(v, cents[j])) for v in vecs[len(core):]]
    members = defaultdict(list)
    for t, l in zip(core + rest, all_labels):
        members[l] += texts[t]
    total = len(ids)
    out = []
    base = _segment_shares(by_id, ids)
    for j, agents in sorted(members.items(), key=lambda kv: -len(kv[1])):
        keys = Counter(key_of(final[i]) for i in agents)
        key, kc = keys.most_common(1)[0]
        typical = max((t for t, l in zip(core, labels) if l == j), key=lambda t: (_dot(cv[core.index(t)], cents[j]), len(texts[t])), default=None)
        words = Counter(w for i in agents for w in _features(final[i]["reason"])[1])
        ci = stats.share_interval([True] * len(agents) + [False] * (total - len(agents)), seed=seed, key=f"theme-{group}-{j}")
        out.append({"theme": f"{group[:3]}-{len(out) + 1}", "n": len(agents), "pct": round(100 * len(agents) / total, 1),
                    "ci": list(ci), "key": key, "label_ar": names.get(key, key), "key_share_pct": round(100 * kc / len(agents)),
                    "top_words": [w for w, _ in words.most_common(5)], "quote": typical,
                    "quote_agent": texts[typical][0] if typical else None,
                    "over_represented": _lift(by_id, agents, base)})
    return {"themes": out, "n": total, "k": len(out), "method": method + "; spherical K-means, k by silhouette",
            "status": "simulated"}


def _segment_shares(by_id, ids):
    from services.analytics.segments import dimensions
    dims = dimensions(list(by_id.values()))
    shares = {}
    for dim in ("Area", "Age", "Spending quintile", "Gender"):
        fn, labels = dims[dim]
        name = dict(labels)
        c = Counter(fn(by_id[i]) for i in ids)
        shares[dim] = (fn, name, {k: v / len(ids) for k, v in c.items()})
    return shares


def _lift(by_id, agents, base):
    best = None
    for dim, (fn, name, overall) in base.items():
        c = Counter(fn(by_id[i]) for i in agents)
        for k, v in c.items():
            if v < 3 or not overall.get(k):
                continue
            lift = (v / len(agents)) / overall[k]
            if best is None or lift > best["lift"]:
                best = {"dimension": dim, "segment": name.get(k, str(k)), "lift": round(lift, 2)}
    return best if best and best["lift"] >= 1.2 else None
