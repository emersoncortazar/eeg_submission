# One command to run Vitals on Windows (P31):   powershell -ExecutionPolicy Bypass -File serve.ps1
# Installs what is missing, builds the web app if Node is here, makes .env on first run, and starts the server.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Port = if ($env:PORT) { $env:PORT } else { "8000" }

if (-not (Test-Path .env)) {
  $pass = python -c "import secrets; print(secrets.token_urlsafe(9))"
  $code = python -c "import secrets; print(secrets.token_urlsafe(6))"
  (Get-Content .env.example) `
    -replace '^DESK_PASSCODE=.*', "DESK_PASSCODE=$pass" `
    -replace '^JOIN_CODE=.*', "JOIN_CODE=$code" `
    -replace '^ALLOWED_ORIGINS=.*', "ALLOWED_ORIGINS=http://localhost:5173,http://localhost:$Port" | Set-Content .env
  Write-Host "Made .env with a new desk passcode and join code. They are in .env, which git ignores."
}

if (-not (Test-Path .venv)) { python -m venv .venv }
& .\.venv\Scripts\Activate.ps1
pip install -q -r requirements.txt

if (Get-Command npm -ErrorAction SilentlyContinue) {
  Push-Location web
  if (-not (Test-Path node_modules)) { npm ci --silent }
  npx vite build --logLevel error
  Pop-Location
} else {
  Write-Host "Node is not installed, so the web app was not built. The server still answers requests."
}

Write-Host "Vitals is starting on http://localhost:$Port  (desk passcode and join code: see .env)"
python -m uvicorn api.main:app --host 0.0.0.0 --port $Port
