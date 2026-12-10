"""Seeded statistics helpers (pure Python, no numpy needed in CI). Every interval says how it was made."""
import math

from services.simulation.rng import stream

REPS = 500


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def sd(xs):
    if len(xs) < 2:
        return 0.0
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / len(xs))


def quantile(sorted_xs, q):
    """Linear-interpolation quantile of an already sorted list."""
    if not sorted_xs:
        return None
    pos = q * (len(sorted_xs) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(sorted_xs) - 1)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def bootstrap(xs, stat=mean, reps=REPS, seed=7, level=0.95, key="bootstrap"):
    """Percentile bootstrap interval of `stat` over xs. Returns (lower, upper) or None for empty input."""
    if not xs:
        return None
    rng, n = stream(seed, key), len(xs)
    vals = sorted(stat([xs[rng.randrange(n)] for _ in range(n)]) for _ in range(reps))
    a = (1 - level) / 2
    return quantile(vals, a), quantile(vals, 1 - a)


def share_interval(flags, seed=7, reps=REPS, key="share"):
    """95% bootstrap interval, in percentage points, for the share of True in flags."""
    ci = bootstrap([1 if f else 0 for f in flags], reps=reps, seed=seed, key=key)
    return None if ci is None else (round(100 * ci[0], 1), round(100 * ci[1], 1))


def paired_difference(xs, ys, seed=7, reps=REPS, key="paired"):
    """Mean of (y - x) over the same agents with a paired bootstrap interval (common random numbers make
    scenario differences much tighter than comparing two independent shares)."""
    if len(xs) != len(ys):
        raise ValueError("paired samples must have the same agents")
    d = [y - x for x, y in zip(xs, ys)]
    ci = bootstrap(d, reps=reps, seed=seed, key=key)
    return {"diff": mean(d), "lower": ci[0] if ci else None, "upper": ci[1] if ci else None,
            "method": f"paired bootstrap over agents, {reps} resamples"}


def interval(lower, upper, method, level=0.95):
    """An `Interval`-shaped dict (shared schema)."""
    return {"lower": lower, "upper": upper, "level": level, "method": method}
