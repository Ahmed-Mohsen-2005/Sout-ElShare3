"""Generate packages/shared-types/{openapi.json,index.ts} from the Pydantic schemas.

    python -m services.api.app.schemas.export          # write the files
    python -m services.api.app.schemas.export --check  # exit 1 if they are out of date

The OpenAPI document carries every /api/v1 path (M1-04) and every shared schema; the TypeScript is produced
from its components with no Node dependency.
"""
import json
import sys
from pathlib import Path

from pydantic.json_schema import models_json_schema

from . import ALL_MODELS, API_MODELS, SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[4]
OUT = ROOT / "packages" / "shared-types"
REF = "#/components/schemas/"


def openapi() -> dict:
    from fastapi import FastAPI

    from services.api.app.api.v1 import router

    api = FastAPI(title="Sout El Share3 API v1", version=SCHEMA_VERSION, separate_input_output_schemas=False,
                  description="Generated from services/api/app (schemas and /api/v1 routes). Do not edit by hand.")
    api.include_router(router)
    doc = api.openapi()
    _, top = models_json_schema([(m, "validation") for m in ALL_MODELS + API_MODELS], ref_template=REF + "{model}")
    schemas = doc.setdefault("components", {}).setdefault("schemas", {})
    for name, schema in top["$defs"].items():
        schemas.setdefault(name, schema)  # shared models no endpoint returns yet
    doc["components"]["schemas"] = dict(sorted(schemas.items()))
    return doc


def _ts(s: dict) -> str:
    if "$ref" in s:
        return s["$ref"].removeprefix(REF)
    if "const" in s:
        return json.dumps(s["const"], ensure_ascii=False)
    if "enum" in s:
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in s["enum"])
    for key in ("anyOf", "oneOf"):
        if key in s:
            return " | ".join(dict.fromkeys(_ts(x) for x in s[key]))
    t = s.get("type")
    if t == "array":
        if "prefixItems" in s:
            return "[" + ", ".join(_ts(x) for x in s["prefixItems"]) + "]"
        inner = _ts(s.get("items", {}))
        return f"({inner})[]" if "|" in inner else f"{inner}[]"
    if t == "object":
        if "properties" in s:
            return _object(s)
        extra = s.get("additionalProperties")
        return f"Record<string, {_ts(extra) if isinstance(extra, dict) else 'unknown'}>"
    return {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null"}.get(t, "unknown")


def _doc(s: dict, indent: str) -> str:
    d = s.get("description")
    return f"{indent}/** {' '.join(d.split())} */\n" if d else ""


def _object(s: dict, indent: str = "  ") -> str:
    req = set(s.get("required", []))
    lines = [f"{_doc(p, indent)}{indent}{k}{'' if k in req else '?'}: {_ts(p)};" for k, p in s["properties"].items()]
    return "{\n" + "\n".join(lines) + "\n" + indent[:-2] + "}"


def typescript(doc: dict) -> str:
    blocks = [f"// Generated from services/api/app/schemas (schema version {SCHEMA_VERSION}). Do not edit by hand.\n"
              "// Regenerate: python -m services.api.app.schemas.export\n",
              f'export const SCHEMA_VERSION = "{SCHEMA_VERSION}";\n']
    for name, s in doc["components"]["schemas"].items():
        body = f"export interface {name} {_object(s)}" if s.get("type") == "object" and "properties" in s \
            else f"export type {name} = {_ts(s)};"
        blocks.append(_doc(s, "") + body + "\n")
    return "\n".join(blocks)


def render() -> dict[Path, str]:
    doc = openapi()
    return {OUT / "openapi.json": json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
            OUT / "index.ts": typescript(doc)}


def main(argv):
    files = render()
    if "--check" in argv:
        stale = [str(p.relative_to(ROOT)) for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("Out of date, run `python -m services.api.app.schemas.export`:", ", ".join(stale))
            return 1
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for p, text in files.items():
        p.write_text(text, encoding="utf-8")
        print("wrote", p.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
