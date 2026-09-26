# Sofi fresh-clone bootstrap: python venv + pip deps + frontend build + .env creation.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $PSScriptRoot
$B = Join-Path $ROOT "backend"
$F = Join-Path $ROOT "frontend"

Write-Host "Sofi setup at $ROOT"

if (-not (Test-Path (Join-Path $B ".venv"))) {
    Write-Host "[1/4] creating python venv... (needs Python 3.9-3.12 on PATH)"
    & python -m venv (Join-Path $B ".venv")
    if (-not $?) { throw "venv creation failed" }
} else {
    Write-Host "[1/4] venv already exists"
}

Write-Host "[2/4] pip install -r requirements.txt"
& (Join-Path $B ".venv\Scripts\python.exe") -m pip install -r (Join-Path $B "requirements.txt")
if (-not $?) { throw "pip install failed" }

if (-not (Test-Path (Join-Path $F "node_modules"))) {
    Write-Host "[3/4] npm ci (needs Node.js 18+)"
    Push-Location $F
    & npm ci
    if (-not $?) { throw "npm ci failed" }
    Pop-Location
} else {
    Write-Host "[3/4] node_modules already exists"
}

Write-Host "[4/4] building frontend"
Push-Location $F
& npm run build
if (-not $?) { throw "frontend build failed" }
Pop-Location

if (-not (Test-Path (Join-Path $B ".env"))) {
    Copy-Item (Join-Path $B ".env.example") (Join-Path $B ".env")
    Write-Host ""
    Write-Host "Created backend\.env from .env.example - EDIT IT BEFORE LAUNCHING:" -ForegroundColor Yellow
    Write-Host "  - SOFI_DATA_ROOT  = folder holding your Voices\, Piper\, vosk model dirs" -ForegroundColor Yellow
    Write-Host "  - WAKE_TOKEN      = replace the placeholder with a random string" -ForegroundColor Yellow
} else {
    Write-Host "backend\.env already exists (skipped)"
}

Write-Host ""
Write-Host "Next: install the external pieces you're missing (see README 'Assets you still need')," -ForegroundColor Cyan
Write-Host "then run:  powershell -ExecutionPolicy Bypass -File `"$ROOT\start_sofi.ps1`"" -ForegroundColor Cyan
Write-Host "Self-test:  $B\.venv\Scripts\python.exe $B\smoke_test.py" -ForegroundColor Cyan