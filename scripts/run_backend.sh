#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"

exec uv run --directory "$BACKEND_DIR" python -c '
import uvicorn
from app.main import app
config = app.state.runtime.config
uvicorn.run(app, host=config.host, port=config.port)
'
