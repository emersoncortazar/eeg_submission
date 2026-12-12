#!/usr/bin/env bash
# One command to run Vitals from one address (P31):   ./serve.sh   then open http://localhost:8000
# (start.sh is the development runner: server with reload plus the web app on :5173.)
# It installs what is missing, builds the web app if Node is here, makes .env on first run, and starts the server.
# Options: PORT=8000 (default).  Nothing here is sent anywhere; the database is a file beside the server.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
PY="$(command -v python3 || command -v python)"

if [ ! -f .env ]; then
  cp .env.example .env
  pass="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(9))')"
  code="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(6))')"
  sed -i.bak -e "s|^DESK_PASSCODE=.*|DESK_PASSCODE=$pass|" -e "s|^JOIN_CODE=.*|JOIN_CODE=$code|" \
      -e "s|^ALLOWED_ORIGINS=.*|ALLOWED_ORIGINS=http://localhost:5173,http://localhost:$PORT|" .env && rm -f .env.bak
  echo "Made .env with a new desk passcode and join code. They are in .env, which git ignores."
fi

[ -d .venv ] || "$PY" -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt

if command -v npm >/dev/null 2>&1; then
  (cd web && { [ -d node_modules ] || npm ci --silent; } && npx vite build --logLevel error)
else
  echo "Node is not installed, so the web app was not built. The server still answers requests."
fi

echo "Vitals is starting on http://localhost:$PORT  (desk passcode and join code: see .env)"
exec python -m uvicorn api.main:app --host 0.0.0.0 --port "$PORT"
