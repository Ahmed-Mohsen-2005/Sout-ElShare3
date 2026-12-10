"""Fit response curves to real experimental data (task M3-14; blueprint 10.2, 7.8; depends on M2-18 pilot data).

Until real pilot data is loaded, every price output stays `calibration_status: "uncalibrated"` and
`calibrate()` says so. Nothing here invents data: the functions only fit what they are given.

Pilot data: one row per price cell of a real experiment (price test, pilot sale, survey with a purchase task):

    {"price": 10, "offered": 120, "bought": 31, "split": "train"|"validation"|"test",
     "source": "Pilot 1, Mansoura pharmacies", "date": "2027-02-01", "method": "in-store price test",
     "segment": "all"}

* Response curve: P(buy | price) = logistic(a + b x price), fitted by binomial maximum likelihood (Newton-Raphson
  / IRLS) with standard errors from the inverse Fisher information and delta-method intervals.
* Calibration of the simulation: observed purchase rate vs simulated stated intent at the same prices, as a
  ratio (the intent-to-purchase rate that replaces the assumed DEFAULT_CONVERSION), with an interval.
* Splits (blueprint 7.8, M2-18): fit on train, choose on validation, report on test only; test rows never enter
  a fit.
"""
import math

from services.simulation.rng import stream

Z95 = 1.959964
SPLITS_FIT = ("train", "validation")


def _check(rows):
    for r in rows:
        if not (r["offered"] > 0 and 0 <= r["bought"] <= r["offered"] and r["price"] >= 0):
            raise ValueError(f"bad pilot row {r}")
        for k in ("source", "method"):
            if not r.get(k):
                raise ValueError(f"pilot row needs '{k}' (provenance): {r}")


def fit_logistic(rows, iters=100):
    """Binomial MLE of P(buy) = logistic(a + b price). Returns estimates, SEs, covariance and fit statistics,
    or raises ValueError when the data cannot identify a curve."""
    _check(rows)
    prices = sorted({r["price"] for r in rows})
    if len(prices) < 2:
        raise ValueError("need at least two distinct prices to fit a response curve")
    k_tot, n_tot = sum(r["bought"] for r in rows), sum(r["offered"] for r in rows)
    if k_tot in (0, n_tot):
        raise ValueError("all or none bought: the curve is not identified")
    sx = max(prices) or 1.0  # fit on price / sx for conditioning
    a, b = math.log(k_tot / (n_tot - k_tot)), 0.0
    for _ in range(iters):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for r in rows:
            x = r["price"] / sx
            p = 1 / (1 + math.exp(-(a + b * x)))
            w = r["offered"] * p * (1 - p)
            res = r["bought"] - r["offered"] * p
            g0, g1 = g0 + res, g1 + res * x
            h00, h01, h11 = h00 + w, h01 + w * x, h11 + w * x * x
        det = h00 * h11 - h01 * h01
        if det <= 1e-12:
            raise ValueError("information matrix is singular")
        da, db = (h11 * g0 - h01 * g1) / det, (-h01 * g0 + h00 * g1) / det
        a, b = a + da, b + db
        if abs(da) + abs(db) < 1e-10:
            break
    # covariance on the original price scale
    va, vb, cab = h11 / det, h00 / det / sx ** 2, -h01 / det / sx
    b = b / sx
    ll = sat = 0.0
    for r in rows:
        p = 1 / (1 + math.exp(-(a + b * r["price"])))
        k, n = r["bought"], r["offered"]
        ll += k * math.log(p) + (n - k) * math.log(1 - p)
        q = k / n
        sat += (k * math.log(q) if k else 0) + ((n - k) * math.log(1 - q) if n - k else 0)
    out = {"a": a, "b": b, "se_a": math.sqrt(va), "se_b": math.sqrt(vb), "cov_ab": cab,
           "b_ci": [b - Z95 * math.sqrt(vb), b + Z95 * math.sqrt(vb)], "log_likelihood": ll,
           "deviance": 2 * (sat - ll), "df": len(rows) - 2, "n_cells": len(rows), "n_people": n_tot,
           "method": "binomial maximum likelihood (Newton-Raphson); SEs from the inverse Fisher information"}
    if b < 0:
        x50 = -a / b
        # delta method: d x50 / da = -1/b, d x50 / db = a / b^2
        var = va / b ** 2 + vb * a ** 2 / b ** 4 + 2 * cab * (-1 / b) * (a / b ** 2)
        out["price_at_50pct"] = x50
        out["price_at_50pct_ci"] = [x50 - Z95 * math.sqrt(max(var, 0)), x50 + Z95 * math.sqrt(max(var, 0))]
    return out


def predict(fit, price):
    """P(buy) at a price with a 95% delta-method interval (on the log-odds scale)."""
    eta = fit["a"] + fit["b"] * price
    se = math.sqrt(max(0.0, fit["se_a"] ** 2 + price ** 2 * fit["se_b"] ** 2 + 2 * price * fit["cov_ab"]))
    f = lambda z: 1 / (1 + math.exp(-z))  # noqa: E731
    return {"price": price, "p": f(eta), "lower": f(eta - Z95 * se), "upper": f(eta + Z95 * se)}


def conversion_ratio(rows, simulated_stated, reps=1000, seed=7):
    """Observed purchase rate / simulated stated-intent share, pooled over price cells present in both.
    simulated_stated: {price: share 0-1}. Interval: parametric bootstrap of the observed counts."""
    cells = [r for r in rows if r["price"] in simulated_stated and simulated_stated[r["price"]] > 0]
    if not cells:
        raise ValueError("no pilot price matches a simulated price")
    denom = sum(r["offered"] * simulated_stated[r["price"]] for r in cells)
    ratio = sum(r["bought"] for r in cells) / denom
    rng = stream(seed, "conversion")
    boots = []
    for _ in range(reps):
        k = 0
        for r in cells:
            p = r["bought"] / r["offered"]
            k += sum(rng.random() < p for _ in range(r["offered"]))
        boots.append(k / denom)
    boots.sort()
    return {"rate": ratio, "ci": [boots[int(0.025 * reps)], boots[int(0.975 * reps) - 1]], "cells": len(cells),
            "method": "pooled observed purchases / (offered x simulated stated-intent share); parametric bootstrap"}


def calibrate(pilot_rows, simulated_stated=None):
    """Fit on train+validation, evaluate on test. Returns {"calibration_status": "uncalibrated", ...} when no
    pilot data is given, so callers can always show the status."""
    if not pilot_rows:
        return {"calibration_status": "uncalibrated", "reason": "no real experimental data loaded (task M2-18)"}
    _check(pilot_rows)
    fit_rows = [r for r in pilot_rows if r.get("split", "train") in SPLITS_FIT]
    test_rows = [r for r in pilot_rows if r.get("split") == "test"]
    fit = fit_logistic(fit_rows)
    out = {"calibration_status": "calibrated", "curve": fit,
           "sources": sorted({r["source"] for r in pilot_rows}), "methods": sorted({r["method"] for r in pilot_rows}),
           "n_fit_people": sum(r["offered"] for r in fit_rows), "n_test_people": sum(r["offered"] for r in test_rows),
           "status": "derived"}
    if test_rows:
        errs = [abs(predict(fit, r["price"])["p"] - r["bought"] / r["offered"]) for r in test_rows]
        w = [r["offered"] for r in test_rows]
        out["test"] = {"mae_pts": round(100 * sum(e * x for e, x in zip(errs, w)) / sum(w), 2), "cells": len(test_rows),
                       "note": "test cells were not used in the fit"}
    else:
        out["test"] = None
        out["warning"] = "no held-out test cells: the fit is not yet validated"
    if simulated_stated:
        sim = {p: s for p, s in simulated_stated.items()}
        out["conversion"] = conversion_ratio(fit_rows, sim)
        if test_rows:
            r = out["conversion"]["rate"]
            errs = [abs(r * sim[t["price"]] - t["bought"] / t["offered"]) for t in test_rows if t["price"] in sim]
            out["conversion"]["test_mae_pts"] = round(100 * sum(errs) / len(errs), 2) if errs else None
    return out


def calibrated_curve(calib, prices):
    """Purchase probability with intervals along prices, or None while uncalibrated."""
    if calib.get("calibration_status") != "calibrated":
        return None
    return [{k: (round(100 * v, 1) if k != "price" else v) for k, v in predict(calib["curve"], x).items()} for x in prices]
