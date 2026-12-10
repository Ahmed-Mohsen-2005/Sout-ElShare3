"""Price response analysis (task M3-07; blueprint 7.7, 10.2, 19.1).

All price outputs come from the behaviour model's willingness to pay, which is uncalibrated: they are
screening estimates of *stated* acceptance, not demand forecasts. No correction factor is applied; a
calibration from real experiments is task M3-14.

  acceptance curve   share of agents whose final-round WTP >= price, with a bootstrap interval per point
  logistic fit       acceptance(price) ~ 1 / (1 + exp(-(a + b price))): price at 50% acceptance and slope
  elasticity         arc elasticity of acceptance around the offered price
  revenue proxy      price x acceptance(price) per person reached; the maximising grid price with an interval
  WTP distribution   quantiles, zero share, histogram
  price sweep        re-simulates the whole study (including social rounds) at several prices
"""
import bisect
import math

from services.analytics import stats
from services.simulation.rng import stream
from services.simulation.behavior.model import clamp

METHOD_CURVE = "share of agents whose final-round willingness to pay is >= the price (behaviour model, uncalibrated)"


def nice_step(top):
    for s in (0.5, 1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000, 20000, 50000):
        if top / s <= 25:
            return s
    return top / 25


def grid(price_scale):
    top = max(price_scale * 2, 1)
    step = nice_step(top)
    return [round(i * step, 2) for i in range(int(top / step) + 1)]


def acceptance(wtps, price):
    return sum(w > 0 and w >= price for w in wtps) / len(wtps) if wtps else 0.0


def _accept_sorted(sorted_pos, n, price):
    """acceptance() on a sorted list of the positive WTPs of n agents."""
    return (len(sorted_pos) - bisect.bisect_left(sorted_pos, price)) / n if n else 0.0


def curve(wtps, prices, seed=7, reps=200):
    """Acceptance curve with bootstrap intervals computed on the same resamples for every price.
    Returns the rows and the resamples (each as its sorted positive WTPs)."""
    n = len(wtps)
    rng = stream(seed, "curve")
    boot = [sorted(w for w in (wtps[rng.randrange(n)] for _ in range(n)) if w > 0) for _ in range(reps)] if n else []
    rows = []
    for g in prices:
        vals = sorted(_accept_sorted(b, n, g) for b in boot)
        lo, hi = (stats.quantile(vals, 0.025), stats.quantile(vals, 0.975)) if vals else (0, 0)
        rows.append({"price": g, "accept_pct": round(100 * acceptance(wtps, g)), "lower": round(100 * lo, 1), "upper": round(100 * hi, 1)})
    return rows, boot


def logistic_fit(points, iters=200):
    """Least-squares fit of acceptance = 1/(1+exp(-(a + b price))) on (price, share) points by Gauss-Newton.
    Returns a, b or None when the curve is flat."""
    xs = [p for p, _ in points]
    ys = [clamp(y, 0.001, 0.999) for _, y in points]
    if max(ys) - min(ys) < 0.02:
        return None
    sx = max(xs) or 1.0
    a, b = 0.0, -1.0
    for _ in range(iters):
        jtj = [[0.0, 0.0], [0.0, 0.0]]
        jtr = [0.0, 0.0]
        for x, y in zip(xs, ys):
            z = x / sx
            f = 1 / (1 + math.exp(-clamp(a + b * z, -30, 30)))
            d = f * (1 - f)
            j = (d, d * z)
            r = y - f
            for i in range(2):
                jtr[i] += j[i] * r
                for k in range(2):
                    jtj[i][k] += j[i] * j[k]
        det = jtj[0][0] * jtj[1][1] - jtj[0][1] * jtj[1][0] + 1e-12
        da = (jtj[1][1] * jtr[0] - jtj[0][1] * jtr[1]) / det
        db = (-jtj[1][0] * jtr[0] + jtj[0][0] * jtr[1]) / det
        a, b = a + clamp(da, -5, 5), b + clamp(db, -5, 5)
        if abs(da) + abs(db) < 1e-9:
            break
    return a, b / sx


def price_response(people, final, brief, seed=7):
    """Everything the price panel shows for one scenario."""
    wtps = [final[p["id"]]["wtp_egp"] for p in people]
    prices = grid(brief["price_scale"])
    rows, boot = curve(wtps, prices, seed)
    price = brief["price"]
    fit = logistic_fit([(r["price"], r["accept_pct"] / 100) for r in rows])
    p50 = None
    if fit and fit[1] < 0:
        x = -fit[0] / fit[1]
        p50 = round(x, 2) if 0 <= x <= prices[-1] else None
    # arc elasticity of acceptance between the two grid points around the offered price
    lo_p = max([g for g in prices if g < price] or [prices[0]])
    hi_p = min([g for g in prices if g > price] or [prices[-1]])
    a_lo, a_hi = acceptance(wtps, lo_p), acceptance(wtps, hi_p)
    elasticity = None
    if hi_p > lo_p and (a_lo + a_hi) > 0:
        elasticity = round(((a_hi - a_lo) / ((a_hi + a_lo) / 2)) / ((hi_p - lo_p) / ((hi_p + lo_p) / 2)), 2)
    rev = [(g, g * acceptance(wtps, g)) for g in prices if g > 0]
    best = max(rev, key=lambda t: (t[1], -t[0])) if rev else (None, 0)
    n = len(wtps)
    boot_best = sorted(max(((g, g * _accept_sorted(b, n, g)) for g in prices if g > 0), key=lambda t: (t[1], -t[0]))[0]
                       for b in boot) if boot and rev else []
    pos = sorted(w for w in wtps if w > 0)
    med_ci = stats.bootstrap(pos, stat=lambda xs: stats.quantile(sorted(xs), 0.5), seed=seed, key="median-wtp", reps=300) if pos else None
    top = max(pos[-1] if pos else 0, price * 2, 1)
    bw = top / 10
    hist = [{"from": round(i * bw, 2), "to": round((i + 1) * bw, 2),
             "n": sum(1 for w in wtps if i * bw <= w < (i + 1) * bw or (i == 9 and w == top))} for i in range(10)]
    return {
        "curve": rows, "curve_method": METHOD_CURVE,
        "price_at_50pct": p50, "logistic": {"a": round(fit[0], 4), "b": round(fit[1], 6)} if fit else None,
        "elasticity_at_price": elasticity, "elasticity_between": [lo_p, hi_p],
        "revenue_proxy_max_price": best[0],
        "revenue_proxy_max_price_ci": [stats.quantile(boot_best, 0.025), stats.quantile(boot_best, 0.975)] if boot_best else None,
        "revenue_proxy_method": "price x stated acceptance per person reached, on the price grid; equal unit costs assumed",
        "wtp": {"n_positive": len(pos), "zero_pct": round(100 * (len(wtps) - len(pos)) / len(wtps)) if wtps else 0,
                "quantiles": {q: (round(stats.quantile(pos, q / 100), 2) if pos else None) for q in (10, 25, 50, 75, 90)},
                "median_ci": [round(med_ci[0], 2), round(med_ci[1], 2)] if med_ci else None, "histogram": hist,
                "unit": brief["unit"], "calibration_status": "uncalibrated",
                "method": "behaviour-model willingness to pay (bisection), final round; not a measured human WTP"},
        "status": "simulated",
        **_calibration(brief, rows),
    }


def _calibration(brief, rows):
    """Pilot calibration (M3-14) when the study carries real experiment rows; otherwise stated as uncalibrated."""
    from services.analytics.calibration import calibrate, calibrated_curve
    pilot = brief.get("pilot_data")
    if not pilot:
        return {"calibration": calibrate([])}
    sim = {r["price"]: r["accept_pct"] / 100 for r in rows}
    c = calibrate(pilot, {x["price"]: sim[x["price"]] for x in pilot if x["price"] in sim} or None)
    return {"calibration": c, "calibrated_curve": calibrated_curve(c, [r["price"] for r in rows]),
            "calibrated_curve_method": "real purchase probability from the fitted pilot curve, 95% delta-method band"}


async def price_sweep(people, brief, prices, rounds=3, seed=7, coef=None):
    """Re-run the full simulation (first reactions and word of mouth) at each price; numbers only, so the
    rules engine is used and the sweep costs no LLM calls. Same population and random draws at every price."""
    from services.simulation.behavior.model import DEFAULT
    from services.simulation.simulate import run_variant
    out = []
    for x in prices:  # price_scale is part of the model, so it stays the study's: a price scores as in the study
        b = {**brief, "price": x, "list_price": x, "discount_pct": 0}
        v = await run_variant(people, b, rounds, "rules", seed, None, coef or DEFAULT)
        final = v["rounds"][-1]
        flags = [r["intent"] >= 4 for r in final.values()]
        ci = stats.share_interval(flags, seed=seed, key=f"sweep-{x}")
        out.append({"price": x, "stated_intent_pct": round(100 * sum(flags) / len(flags), 1), "ci": list(ci)})
    return {"points": out, "rounds": rounds, "status": "simulated",
            "method": "full simulation repeated at each price on the same population and seed (rules numbers)"}
