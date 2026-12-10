# shared-types (generated)

TypeScript types and the OpenAPI components for the v1 contracts in `services/api/app/schemas/` (task M1-02).

- `index.ts`: one interface per schema, for the web app and `packages/api-client` (M4-02).
- `openapi.json`: the shared components. The API paths are added by M1-04.

Do not edit these files by hand. Change the Pydantic schemas (PR tagging all four members), then from the repo root:

```bash
python -m services.api.app.schemas.export
```

`python -m pytest -q` fails if these files are out of date.
