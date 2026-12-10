# Sout El Share3: rules for every Claude session in this repo

Four team members work in parallel, each with their own Claude account. Read these before any change.

## Before you code
1. Read `docs/IMPLEMENTATION_PLAN.md` (who owns what, task IDs, priorities) and the blueprint sections your task cites (`docs/product/implementation-blueprint.md`).
2. Work only in the folders your member (M1-M4) owns. Need a change elsewhere, or in `services/api/app/schemas/`? Describe it in your PR; do not make it.
3. One task per branch: `m<N>/<task-id>-<slug>`. Rebase on `origin/main` before you start and before you open the PR.

## Run and test (from the repo root)
- `pip install -r requirements.txt`
- `uvicorn services.api.app.main:app --port 8000` then open http://localhost:8000 (`?run=demo` = cached run; build the web app first, see below)
- `python -m pytest -q` must pass. Develop on `SES_ENGINE=rules` (free); use the LLM engine only for integration checks.
- Web: `cd apps/web && npm ci && npm run build` (static export in `apps/web/out`, served by the API; `npm run dev` on :3000 talks to the API on :8000). Without Node: `docker compose up`, which builds it.
- Re-cache the demo run: `python -m scripts.make_demo --engine rules|llm`

## Non-negotiable product rules (blueprint 2.3, 24)
- Every number shown to a user carries provenance: `published`, `derived` or `assumption`, plus its source. Never invent statistics, benchmark results or market sizes.
- Numbers come from models and data; the LLM writes language. An LLM must not change a computed score, and its text must match the structured result.
- Same population and common seeds across scenarios; every random process is seeded and reproducible.
- Keep the social model explicit and testable; LLMs may explain changes, never replace the update equations.
- Keep interest, stated intent, modelled conversion and actual purchases separate and labelled.
- Label all synthetic output as simulated. Never present personas as real interviewed Egyptians. Synthetic names and IDs only.
- Never hide missing data or low confidence. Do not promise an accuracy figure before it is measured.
- Never commit secrets (`.env`), survey microdata (`data/raw/`) or client data.
- Models: consumer agents `claude-haiku-5-5`, brief/study design/report `claude-opus-5-5`, always through the provider abstraction (task M1-10) once it exists.

## Data
All engine inputs live in `data/processed/*.json` with their sources; `services/population/data_sources.py` loads them and builds the per-run sources table. Update data by editing those files (and `data/registry.yaml` once it exists), not code.
