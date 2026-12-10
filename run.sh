#!/usr/bin/env bash
# Start the app: http://localhost:8000  (cached run: http://localhost:8000/?demo=1)
cd "$(dirname "$0")" && pip install -q -r requirements.txt && uvicorn services.api.app.main:app --port 8000
