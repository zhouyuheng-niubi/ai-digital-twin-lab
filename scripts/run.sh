#!/usr/bin/env bash
set -euo pipefail

PORT="${APP_PORT:-38765}"
PYTHONPATH=. uvicorn backend.app.main:app --host 127.0.0.1 --port "$PORT" --reload
