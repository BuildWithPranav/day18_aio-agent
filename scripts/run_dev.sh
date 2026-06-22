#!/usr/bin/env bash
set -e

echo "Installing AIO Agent in development mode..."
pip install -e ".[dev]"

echo "Initializing database..."
python - <<PY
import asyncio
from aio_agent.database import init_db
asyncio.run(init_db())
PY

echo "Starting AIO Agent API on http://localhost:8000"
uvicorn aio_agent.api:app --reload --host 0.0.0.0 --port 8000
