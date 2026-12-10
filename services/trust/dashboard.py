"""Trust dashboard backend (task M2-13; blueprint 7.8 "Trust dashboard", 8.11).

Everything the Trust & Validation Center shows, in one payload, each section built from something
stored rather than asserted:

  dataset coverage and source vintage  <- the data registry (M2-01)
  benchmark results                    <- the hold-out evaluation (M2-09, M2-10)
  calibration status                   <- what has and has not been calibrated, said plainly
  subgroup performance                 <- subgroup error gaps from the evaluation
  confidence                           <- the rubric card and the current ceiling (M2-11)
  data missingness                     <- ingestion missingness, or what is missing while it is pending
  assumptions                          <- every modelling choice that reaches a user
  model and prompt versions            <- version block
  run reproducibility                  <- what is needed to replay a run
  known limitations                    <- collected from the registry, the sampler and the evaluation
"""
from __future__ import annotations

from services.population import attitudes, registry, sampling
from services.population.data_sources import CATS, PRIORS
from services.population.ingestion import pipeline
from services.population.persona_state import STATE_SCHEMA_VERSION
from services.trust import (benchmarks, bias_audit, confidence, data_safety, evaluation,
                            human_validation, sensitivity)

DASHBOARD_VERSION = "trust-overview-1"


def assumptions() -> list:
    """Every modelling choice that reaches a user, with what would replace it."""
    rows = []
    for block, spec in PRIORS.items():
        if block.startswith("_") or not isinstance(spec, dict):
            continue
        rows.append({
            "key": block,
            "status": spec.get("_status", "assumption"),
            "method": spec.get("_method", ""),
            "calibrated_to": spec.get("_calibrated_to"),
            "replace_from": spec.get("_replace_from", "survey microdata once licensed"),
        })
    rows += [{"key": f"category_budget_share:{k}", "status": v["status"], "method": v["source"],
              "calibrated_to": None, "replace_from": "CAPMAS CPI weights table"}
             for k, v in CATS.items() if v["status"] != "published"]
    return sorted(rows, key=lambda r: (r["status"] != "assumption", r["key"]))


def missingness() -> dict:
    """What we do not know, per dataset. While microdata is pending, this is the honest answer."""
    rows = []
    for status in pipeline.status():
        rows.append({
            "dataset": status["dataset"], "ingested": status["ingested"],
            "approval_status": status["approval_status"],
            "by_column": None if not status["ingested"] else "see the processed dataset manifest",
            "note": status["blocked_reason"] or "ingested; per-column missingness is in the manifest",
        })
    return {
        "datasets": rows,
        "persona_fields_without_a_source": [
            {"field": "brand_history", "why": "no source tells us a household's brand history"},
            {"field": "education", "why": "modelled from priors until microdata is licensed"},
            {"field": "employment", "why": "modelled from priors until microdata is licensed"},
        ],
        "rule": "missing data is shown, never filled in silently",
    }


def calibration_status(ev: dict | None) -> dict:
    """What has been calibrated, what has not, and what must never be (blueprint 7.8)."""
    return {
        "sample_calibration": {
            "status": "active",
            "what": "candidate samples are scored against published national marginals and the "
                    "closest is kept, but only on targets the audience's filters leave valid",
            "where": "services/population/sampling.py",
        },
        "attitude_model_calibration": {
            "status": "none",
            "what": "model coefficients and intercepts are fixed before scoring and have never been "
                    "fitted on hold-out results",
            "why": "a benchmark that the model is tuned against stops measuring anything",
            "planned": "calibration on a separate calibration set and on real human responses "
                       "(M2-18), never on the hold-out",
            "procedure": "docs/methodology/calibration.md",
        },
        "behavioural_model_calibration": {
            "status": "none",
            "what": "price-response coefficients have not been fitted to experimental data",
            "planned": "fit to pilot data when it exists (M3-14)",
        },
        "sensitivity_suite": {
            "status": "active",
            "what": "the headline is re-run under resampling, sample size, calibrated selection "
                    "and prompt wording; a recommendation that flips between runs is reported",
            "where": "services/trust/sensitivity.py; see the sensitivity block on this payload",
        },
        "holdout_untouched": True,
        "last_evaluation": None if not ev else {
            "benchmark_id": ev["versions"]["benchmark_id"],
            "mean_absolute_error": ev["headline"]["mean_absolute_error"],
            "attitude_model": ev["versions"]["attitude_model"],
        },
    }


def reproducibility() -> dict:
    """What is stored so a run can be replayed exactly (blueprint principle 5, 14.2)."""
    return {
        "stored_per_run": ["seed", "audience definition", "sampling method and candidate-sample count",
                           "persona schema version", "attitude model version", "behavioural model version",
                           "social model version", "scenario versions and changed variables",
                           "confidence rubric version", "dataset versions", "LLM model id where used"],
        "persona_replay": f"persona state schema {STATE_SCHEMA_VERSION}: a saved initial state plus "
                          "the change log rebuilds the end state exactly",
        "sampling_replay": "the same audience definition and seed redraw the same records",
        "ingestion_replay": "the processed dataset is canonical JSON, so re-running ingestion on the "
                            "same input reproduces the same sha256",
        "verified_by": ["services/population/tests/test_sampling.py", "services/population/tests/test_persona_state.py",
                        "services/population/tests/test_ingestion.py"],
    }


def limitations(ev: dict | None) -> list:
    """Known limitations, collected rather than written by hand."""
    out = []
    for s in registry.sources():
        if s["approval_status"] == "approved":
            out += [f"{s['name']}: {lim}" for lim in s["limitations"]]
    method, meta = sampling.available_method()
    if method != "microdata":
        out.append(f"Sampling: {meta['limitation']}")
    if ev:
        out += ev["limitations"]
        worst = ev["headline"]["worst_question"]
        if worst:
            out.append(f"Weakest benchmark question: {worst}, "
                       f"{ev['headline']['worst_error']:.0%} away from the published figure.")
    else:
        out.append("No hold-out benchmark result is available, so nothing here is validated.")
    return out


def overview(ev: dict | None = None, n: int = evaluation.DEFAULT_N,
             repeats: int = evaluation.DEFAULT_REPEATS, sens: dict | None = None) -> dict:
    """The /trust/overview payload (M2-13, extended with the sensitivity suite in M2-15)."""
    if ev is None:
        ev = evaluation.cached(n=n, repeats=repeats)
    if sens is None:
        sens = sensitivity.latest()
    method, method_meta = sampling.available_method()
    cap = confidence.ceiling(ev, method)
    return {
        "version": DASHBOARD_VERSION,
        "dataset_coverage": registry.coverage(),
        "microdata_status": pipeline.status(),
        "benchmark": benchmarks.split_card(),
        "benchmark_results": None if not ev else {
            "headline": ev["headline"],
            "by_intercept_kind": ev["by_intercept_kind"],
            "questions": [{k: q.get(k) for k in
                           ("key", "question", "response", "observed", "predicted", "absolute_error",
                            "within_tolerance", "tolerance", "precision", "scored", "reason",
                            "intercept_kind", "page")}
                          for q in ev["questions"]],
            "not_scored": ev["not_scored"],
            "n_agents": ev["n_agents"], "repeats": ev["repeats"],
        },
        "calibration": calibration_status(ev),
        "sensitivity": None if not sens else {
            "headline": sens["headline"], "settings": sens["settings"],
            "procedure": sens["procedure"],
            "families": [{k: f.get(k) for k in
                          ("family", "status", "question", "what_varied", "spread_pp",
                           "tolerance_pp", "recommendation_flips", "stable", "verdict",
                           "resampling_noise_by_n", "items")}
                         for f in sens["families"]],
        },
        "subgroup_performance": None if not ev else ev["subgroups"],
        "stability": None if not ev else ev["stability"],
        "diversity": None if not ev else ev["diversity"],
        "confidence": {"rubric": confidence.rubric_card(), "ceiling": cap},
        "bias_audit": {"version": bias_audit.BIAS_AUDIT_VERSION,
                       "findings": bias_audit.register(),
                       "open_findings": [f["id"] for f in bias_audit.register() if f["status"] == "open"],
                       "document": "docs/methodology/bias-audit.md",
                       "note": "the checks themselves run at GET /api/v1/trust/bias-audit; they "
                               "build a population and are not run on every overview"},
        "human_validation": human_validation.status(),
        "data_safety": {k: data_safety.run()[k] for k in
                        ("version", "automated_passed", "failed", "not_run", "manual_outstanding",
                         "document", "label")},
        "missingness": missingness(),
        "assumptions": assumptions(),
        "versions": {
            "attitude_model": attitudes.ATTITUDE_MODEL_VERSION,
            "persona_state_schema": STATE_SCHEMA_VERSION,
            "confidence_rubric": confidence.RUBRIC_VERSION,
            "evaluation_code": evaluation.EVALUATION_CODE_VERSION,
            "sensitivity_code": sensitivity.SENSITIVITY_CODE_VERSION,
            "bias_audit": bias_audit.BIAS_AUDIT_VERSION,
            "sampling_method": method,
            "sampling_method_meta": method_meta,
            "registry_version": registry.load()["registry_version"],
            "benchmark_id": benchmarks.split_card()["benchmark_id"],
        },
        "model_card": attitudes.model_card(),
        "reproducibility": reproducibility(),
        "limitations": limitations(ev),
        "label": "Everything in this product is simulated. This page exists to show how far the "
                 "simulation is from the evidence we can check it against.",
    }
