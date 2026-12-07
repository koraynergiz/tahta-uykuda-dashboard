#!/bin/sh
# Start Tahta Uykuda in DEMO mode on any Linux/macOS computer (safe: never suspends this computer).
#   ./scripts/run-demo.sh            -> open http://127.0.0.1:8080  (user: admin, password below)
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PASSWORD=${TAHTA_DEMO_PASSWORD:-tahta-demo-2026}
cd "$ROOT/backend"
if [ ! -x .venv/bin/python ]; then
    echo "Creating Python virtual environment…"
    python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
fi
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then
    if command -v npm >/dev/null 2>&1; then
        (cd "$ROOT/frontend" && npm install --no-audit --no-fund && npm run build)
    else
        echo "Node.js not found: the API runs, but the dashboard needs 'npm run build' in frontend/ once." >&2
    fi
fi
export TAHTA_DATA_DIR=${TAHTA_DATA_DIR:-$ROOT/.demo-data}
echo "Login: admin / $PASSWORD   (only used the very first time the demo database is created)"
exec .venv/bin/python -m tahta_uykuda --config "$ROOT/config/config.dev.toml" demo --demo-password "$PASSWORD"
