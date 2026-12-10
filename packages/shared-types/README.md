# shared-types (generated)

TypeScript types and the OpenAPI document for the v1 contracts in `services/api/app/schemas/` (tasks M1-02, M1-04).

- `index.ts`: one interface per schema, for the web app and `packages/api-client` (M4-02).
- `openapi.json`: every `/api/v1` endpoint and every shared schema (also served live at `/openapi.json`).

Do not edit these files by hand. Change the Pydantic schemas (PR tagging all four members), then from the repo root:

```bash
python -m services.api.app.schemas.export
```

`python -m pytest -q` fails if these files are out of date.
