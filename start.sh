#!/usr/bin/env bash
# Runs the server on :8000 and the web app on :5173. Stop both with Ctrl+C.
set -e
cd "$(dirname "$0")"
PY=python; [ -x .venv/Scripts/python.exe ] && PY=.venv/Scripts/python.exe; [ -x .venv/bin/python ] && PY=.venv/bin/python
$PY -m uvicorn api.main:app --reload --port 8000 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
cd web && npm run dev
