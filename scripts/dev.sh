#!/bin/sh
# Developer mode: API with auto-demo on :8080 and the Vite dev server (hot reload) on :5173.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
"$ROOT/scripts/run-demo.sh" &
API=$!
trap 'kill $API' EXIT INT TERM
cd "$ROOT/frontend" && npm run dev
