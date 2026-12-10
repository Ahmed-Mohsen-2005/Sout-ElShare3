"""Ingestion pipeline (task M2-03, blueprint 11.1), the eleven stages, in order:

  1 obtain through an authorized route      -> recorded in data/registry.yaml (M2-01), not code
  2 save originals in a restricted area     -> data/raw/<spec id>/ (gitignored)
  3 record licence and usage terms          -> registry entry, checked here before reading a byte
  4 parse documentation and codebooks       -> services/population/ingestion/spec.py
  5 validate schema and variable types      -> stage "schema"
  6 inspect missingness and weights         -> stage "missingness", stage "weights"
  7 clean and normalise fields              -> stage "clean" (drops source identifiers)
  8 create derived variables                -> stage "derive" (formulas stored with the output)
  9 validate against published tables       -> stage "published_checks"
 10 version the processed dataset           -> data/processed/microdata/<id>.v<version>.json
 11 make it available to the Population Engine -> `load_processed`, used by sampling.py (M2-04)

Reproducibility: the written payload is canonical JSON (sorted keys, no timestamps inside the
hashed body), so rerunning the pipeline on the same input reproduces the same sha256. The run
timestamp lives in the manifest next to the file, never inside it.
"""
from __future__ import annotations

import csv
import hashlib
import json
import time
from pathlib import Path

from services.population import registry
from services.population.ingestion.spec import SPECS, DatasetSpec

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed" / "microdata"


class IngestionError(RuntimeError):
    pass


def raw_dir(spec: DatasetSpec) -> Path:
    return RAW / spec.id


def processed_path(spec: DatasetSpec) -> Path:
    return PROCESSED / f"{spec.id}.v{spec.version}.json"


def manifest_path(spec: DatasetSpec) -> Path:
    return PROCESSED / f"{spec.id}.v{spec.version}.manifest.json"


def canonical_bytes(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _rows_from(path: Path, spec: DatasetSpec):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        yield from csv.DictReader(fh, delimiter=spec.delimiter)


def ingest(spec_id: str, source_file: str | Path | None = None, out_dir: Path | None = None,
           write: bool = True) -> dict:
    """Run the pipeline. Returns the stage report; writes the versioned dataset when `write`."""
    spec = SPECS.get(spec_id) or SPECS[spec_id]
    entry = registry.by_id(spec.registry_id)                              # stages 1 and 3
    if entry["approval_status"] != "approved":
        raise IngestionError(
            f"{spec.registry_id}: approval_status is {entry['approval_status']!r}. "
            "Record the granted licence in data/registry.yaml before ingesting (blueprint 11.1 step 3).")

    src = Path(source_file) if source_file else _only_raw_file(spec)
    if not src.is_file():
        raise IngestionError(f"No raw file for {spec.id}: expected one file in {raw_dir(spec)}")

    report = {"spec": spec.id, "version": spec.version, "registry_id": spec.registry_id,
              "source_file": src.name, "unit": spec.unit, "stages": {}, "ok": True}
    cols = spec.column_map

    # ---- stage 5: schema and types -----------------------------------------------------------
    raw_rows = list(_rows_from(src, spec))
    if not raw_rows:
        raise IngestionError(f"{src} has no data rows")
    header = set(raw_rows[0])
    missing_cols = [c.name for c in spec.columns if c.required and c.name not in header]
    if missing_cols:
        raise IngestionError(f"{src.name} is missing required columns {missing_cols}")
    parsed, type_errors = [], []
    for i, raw in enumerate(raw_rows):
        row = {}
        for c in spec.columns:
            try:
                row[c.name] = c.parse(raw.get(c.name, ""))
            except (TypeError, ValueError):
                row[c.name] = None
                type_errors.append({"row": i, "reason": f"{c.name}={raw.get(c.name)!r} is not {c.kind}"})
            reason = c.check(row[c.name])
            if reason:
                row[c.name] = None
                type_errors.append({"row": i, "reason": reason})
        parsed.append(row)
    report["stages"]["schema"] = {"rows": len(parsed), "columns": len(spec.columns),
                                  "violations": len(type_errors), "examples": type_errors[:10],
                                  "note": "values failing the contract are set to missing, never silently coerced"}

    # ---- stage 6: missingness and weights ------------------------------------------------------
    miss = {c.name: round(sum(r[c.name] is None for r in parsed) / len(parsed), 4) for c in spec.columns}
    report["stages"]["missingness"] = {
        "by_column": miss,
        "worst": sorted(miss.items(), key=lambda kv: -kv[1])[:5],
        "note": "missingness is recorded, never imputed silently; imputation, if any, is a derived variable",
    }
    weights = [r[spec.weight_column] for r in parsed if r[spec.weight_column] is not None]
    if not weights:
        raise IngestionError(f"no usable values in weight column {spec.weight_column}")
    total_w = sum(weights)
    report["stages"]["weights"] = {
        "column": spec.weight_column, "n_with_weight": len(weights), "n_without_weight": len(parsed) - len(weights),
        "sum": round(total_w, 4), "min": round(min(weights), 6), "max": round(max(weights), 6),
        "mean": round(total_w / len(weights), 6),
        "design_effect_kish": round(len(weights) * sum(w * w for w in weights) / (total_w ** 2), 4),
        "effective_n": round((total_w ** 2) / sum(w * w for w in weights), 1),
    }

    # ---- stage 7: clean, drop source identifiers -----------------------------------------------
    clean = []
    dropped_no_weight = 0
    for i, r in enumerate(parsed):
        if r[spec.weight_column] is None:
            dropped_no_weight += 1
            continue
        row = {k: v for k, v in r.items() if k != spec.id_column}
        row["_weight"] = r[spec.weight_column] / total_w * len(weights)   # normalised: mean weight 1
        row["_id"] = f"{spec.id[:2].upper()}-{i:06d}"                     # synthetic, positional, no source id
        clean.append(row)
    report["stages"]["clean"] = {
        "kept": len(clean), "dropped_no_weight": dropped_no_weight,
        "identifier_dropped": spec.id_column,
        "weight_normalisation": "w_i / sum(w) * n, so the weights average 1 and sum to n",
        "note": "source respondent/household identifiers are not written to the processed file (blueprint 11.3)",
    }

    # ---- stage 8: derived variables -------------------------------------------------------------
    derived_meta = []
    for d in spec.derived:
        n_null = 0
        for row in clean:
            try:
                row[d.name] = d.fn(row)
            except (TypeError, ValueError, ZeroDivisionError):
                row[d.name] = None
            n_null += row[d.name] is None
        derived_meta.append({"name": d.name, "label": d.label, "formula": d.formula,
                             "missing_share": round(n_null / len(clean), 4)})
    report["stages"]["derive"] = {"variables": derived_meta}

    # ---- stage 9: validate against published tables ---------------------------------------------
    checks = []
    for ch in spec.checks:
        try:
            value = ch.statistic(clean, lambda r: r)
        except (TypeError, ValueError, ZeroDivisionError) as e:
            checks.append({"name": ch.name, "status": "error", "reason": str(e)})
            report["ok"] = False
            continue
        diff = abs(value - ch.published)
        ok = diff <= ch.tolerance
        checks.append({"name": ch.name, "weighted_sample": round(value, 4), "published": ch.published,
                       "difference": round(diff, 4), "tolerance": ch.tolerance,
                       "published_source": ch.published_source, "status": "pass" if ok else "fail"})
        report["ok"] = report["ok"] and ok
    report["stages"]["published_checks"] = {"checks": checks,
                                            "note": "a failed check blocks the processed dataset from being marked usable"}

    # ---- stage 10: versioned processed dataset ---------------------------------------------------
    payload = {
        "dataset": spec.id, "processing_version": spec.version, "registry_id": spec.registry_id,
        "unit": spec.unit, "weight_variable": spec.weight_column, "n": len(clean),
        "columns": [{"name": c.name, "kind": c.kind, "label": c.label, "source_variable": c.source_variable}
                    for c in spec.columns if c.name != spec.id_column],
        "derived": derived_meta,
        "missingness": {k: v for k, v in miss.items() if k != spec.id_column},
        "published_checks": checks,
        "notes": list(spec.notes),
        "rows": clean,
    }
    body = canonical_bytes(payload)
    report["checksum"] = hashlib.sha256(body).hexdigest()
    report["n"] = len(clean)

    if write:
        out = (out_dir or PROCESSED)
        out.mkdir(parents=True, exist_ok=True)
        target = out / processed_path(spec).name
        target.write_bytes(body)
        (out / manifest_path(spec).name).write_text(json.dumps({
            "dataset": spec.id, "processing_version": spec.version, "checksum": report["checksum"],
            "n": len(clean), "source_file": src.name, "source_bytes": src.stat().st_size,
            "source_sha256": registry.sha256(src), "ingested_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "published_checks_passed": report["ok"], "stages": report["stages"],
        }, indent=1, ensure_ascii=False), encoding="utf-8")
        report["written"] = str(target)
    return report


def _only_raw_file(spec: DatasetSpec) -> Path:
    d = raw_dir(spec)
    files = sorted(p for p in d.glob("*") if p.is_file()) if d.exists() else []
    if len(files) != 1:
        raise IngestionError(
            f"Expected exactly one raw file in {d} (found {len(files)}). "
            "Place the licensed export there; data/raw/ is gitignored.")
    return files[0]


def load_processed(spec_id: str, directory: Path | None = None) -> dict | None:
    """Stage 11: hand the processed dataset to the Population Engine, or None if not ingested."""
    spec = SPECS[spec_id]
    p = (directory / processed_path(spec).name) if directory else processed_path(spec)
    if not p.is_file():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    data["_checksum"] = hashlib.sha256(p.read_bytes()).hexdigest()
    data["_path"] = str(p)
    return data


def status() -> list[dict]:
    """What the Trust Center shows: which microdata is ingested and which is still pending."""
    out = []
    for spec in SPECS.values():
        entry = registry.by_id(spec.registry_id)
        p = processed_path(spec)
        out.append({
            "dataset": spec.id, "registry_id": spec.registry_id, "approval_status": entry["approval_status"],
            "processing_version": spec.version, "unit": spec.unit,
            "ingested": p.is_file(),
            "checksum": hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None,
            "raw_present": raw_dir(spec).exists() and any(raw_dir(spec).glob("*")),
            "blocked_reason": None if entry["approval_status"] == "approved" else
                              f"access {entry['approval_status']}: see docs/data-governance/data-access.md",
        })
    return out


if __name__ == "__main__":  # pragma: no cover - operator tool
    import sys
    if len(sys.argv) > 1:
        print(json.dumps(ingest(sys.argv[1], *sys.argv[2:3]), indent=2, ensure_ascii=False))
    else:
        print(json.dumps(status(), indent=2))
