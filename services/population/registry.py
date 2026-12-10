"""Data registry (task M2-01, blueprint 11.2).

Loads `data/registry.yaml`, validates that every source declares the fields the blueprint
requires, verifies file checksums, and builds the coverage payload the Trust Center and the
Population Explorer show.

Rule this file enforces: a number may only reach a user if the source it came from is in the
registry and approved. `assert_source_registered` is the gate; `sources_used` is what a run
reports.

CLI:
    python -m services.population.registry            # print a summary
    python -m services.population.registry --verify   # recompute checksums, exit 1 on a mismatch
    python -m services.population.registry --write-checksums
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "data" / "registry.yaml"

REQUIRED_FIELDS = (
    "id", "name", "publisher", "country", "wave", "access_date", "licence", "terms",
    "checksum", "variables", "sampling_design", "weight_variables", "limitations",
    "processing_version", "approval_status",
)
APPROVAL_STATES = ("approved", "requested", "not_requested", "blocked")
ACCESS_LEVELS = ("public", "restricted")


class RegistryError(ValueError):
    """The registry is malformed, or a source was used that the registry does not approve."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


@lru_cache(maxsize=1)
def load(path: str | None = None) -> dict:
    """Parse and validate the registry. Raises RegistryError on anything malformed."""
    p = Path(path) if path else REGISTRY_PATH
    if not p.exists():
        raise RegistryError(f"Data registry missing: {p}")
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "sources" not in doc:
        raise RegistryError("registry.yaml must be a mapping with a `sources` list")
    seen = set()
    for s in doc["sources"]:
        missing = [f for f in REQUIRED_FIELDS if f not in s]
        if missing:
            raise RegistryError(f"source {s.get('id', '?')} is missing required fields: {missing}")
        if s["id"] in seen:
            raise RegistryError(f"duplicate source id {s['id']}")
        seen.add(s["id"])
        if s["approval_status"] not in APPROVAL_STATES:
            raise RegistryError(f"source {s['id']}: approval_status {s['approval_status']!r} not in {APPROVAL_STATES}")
        if s.get("access_level", "public") not in ACCESS_LEVELS:
            raise RegistryError(f"source {s['id']}: access_level {s.get('access_level')!r} not in {ACCESS_LEVELS}")
        if not isinstance(s["limitations"], list) or not s["limitations"]:
            raise RegistryError(f"source {s['id']}: `limitations` must be a non-empty list (blueprint principle: never hide limits)")
        if s.get("access_level") == "restricted" and str(s.get("file", "")).startswith("data/processed"):
            raise RegistryError(f"source {s['id']}: restricted data must not live in data/processed")
    return doc


def sources() -> list[dict]:
    return load()["sources"]


def by_id(source_id: str) -> dict:
    for s in sources():
        if s["id"] == source_id:
            return s
    raise RegistryError(f"source {source_id!r} is not in the data registry (data/registry.yaml)")


def assert_source_registered(source_id: str) -> dict:
    """Gate: a value may only be shown to a user if its source is registered AND approved."""
    s = by_id(source_id)
    if s["approval_status"] != "approved":
        raise RegistryError(
            f"source {source_id!r} has approval_status {s['approval_status']!r}; it may not be used in a run")
    return s


def available() -> list[dict]:
    return [s for s in sources() if s["approval_status"] == "approved"]


def pending() -> list[dict]:
    return [s for s in sources() if s["approval_status"] in ("requested", "not_requested")]


def verify_checksums(write: bool = False) -> list[dict]:
    """Compare each recorded checksum with the file on disk.

    status: ok | mismatch | recorded | missing_file (restricted microdata is expected to be absent)
    """
    out, doc = [], load()
    for s in doc["sources"]:
        rel = s.get("file") or ""
        p = ROOT / rel if rel else None
        row = {"id": s["id"], "file": rel, "recorded": s["checksum"], "actual": None, "status": "missing_file"}
        if p is not None and p.is_file():
            row["actual"] = sha256(p)
            row["status"] = "ok" if s["checksum"] == row["actual"] else ("recorded" if s["checksum"] is None else "mismatch")
        out.append(row)
    if write:
        text = REGISTRY_PATH.read_text(encoding="utf-8")
        for row in out:
            if row["actual"] and row["status"] in ("recorded", "mismatch"):
                old = f'checksum: {"null" if row["recorded"] is None else row["recorded"]}'
                # replace only the checksum line that follows this source's file line
                marker = f"file: {row['file']}"
                i = text.index(marker)
                j = text.index("checksum:", i)
                k = text.index("\n", j)
                text = text[:j] + f"checksum: {row['actual']}" + text[k:]
        REGISTRY_PATH.write_text(text, encoding="utf-8")
        load.cache_clear()
    return out


def coverage() -> dict:
    """Payload for /api/v1/population/coverage and the Trust Center dataset registry (M2-01, 8.11)."""
    doc = load()
    rows = []
    for s in doc["sources"]:
        rows.append({
            "id": s["id"], "name": s["name"], "publisher": s["publisher"], "country": s["country"],
            "wave": s["wave"], "vintage": s["wave"], "access_date": s["access_date"],
            "access_level": s.get("access_level", "public"), "licence": s["licence"], "terms": s["terms"],
            "url": s.get("url", ""), "file": s.get("file", ""), "checksum": s["checksum"],
            "sampling_design": s["sampling_design"], "weight_variables": s["weight_variables"],
            "variables": s["variables"], "limitations": s["limitations"],
            "processing_version": s["processing_version"], "approval_status": s["approval_status"],
            "used_for": s.get("used_for", []),
        })
    return {
        "registry_version": doc["registry_version"], "updated": doc["updated"], "owner": doc.get("owner", "M2"),
        "sources": rows,
        "counts": {
            "total": len(rows),
            "approved": sum(r["approval_status"] == "approved" for r in rows),
            "requested": sum(r["approval_status"] == "requested" for r in rows),
            "restricted": sum(r["access_level"] == "restricted" for r in rows),
        },
        "microdata_available": any(r["access_level"] == "restricted" and r["approval_status"] == "approved" for r in rows),
        "notes": [
            "Restricted microdata is never committed to the repository; data/raw/ is gitignored.",
            "Benchmark hold-out questions come only from sources whose used_for is benchmark_holdout, "
            "and those sources are never used in persona construction.",
        ],
    }


def sources_used(ids) -> list[dict]:
    """Per-run source table: what this run actually read, with vintage and limitations."""
    out = []
    for sid in dict.fromkeys(ids):
        s = by_id(sid)
        out.append({"id": s["id"], "name": s["name"], "publisher": s["publisher"], "wave": s["wave"],
                    "url": s.get("url", ""), "licence": s["licence"], "approval_status": s["approval_status"],
                    "processing_version": s["processing_version"], "limitations": s["limitations"]})
    return out


if __name__ == "__main__":  # pragma: no cover - operator tool
    import sys
    if "--write-checksums" in sys.argv:
        for r in verify_checksums(write=True):
            print(f"{r['status']:12} {r['id']}")
    elif "--verify" in sys.argv:
        rows = verify_checksums()
        for r in rows:
            print(f"{r['status']:12} {r['id']}  {r['file']}")
        sys.exit(1 if any(r["status"] == "mismatch" for r in rows) else 0)
    else:
        print(json.dumps(coverage()["counts"], indent=2))
        for s in sources():
            print(f"  {s['approval_status']:14} {s['id']:38} {s['wave']}")
