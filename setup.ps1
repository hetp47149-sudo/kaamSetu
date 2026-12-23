# KaamSetu — new PC par ek vaar setup (PowerShell)
# Usage:  cd F:\KaamSetu
#         .\scripts\setup.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "`n=== KaamSetu Setup ===" -ForegroundColor Cyan
Write-Host "Project: $Root`n"

# --- .env files (copy from example if missing) ---
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    Write-Host "[OK] Created .env from .env.example" -ForegroundColor Green
} else {
    Write-Host "[OK] .env already exists"
}

# --- Python backend / Web App ---
Write-Host "`n--- Web Application (Django) ---" -ForegroundColor Cyan
Set-Location "$Root\backend"

if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv venv
}

Write-Host "Installing Python packages..."
& .\venv\Scripts\pip.exe install -r requirements.txt -q

Write-Host "Running migrations..."
& .\venv\Scripts\python.exe manage.py migrate

Write-Host "Checking Django configuration..."
& .\venv\Scripts\python.exe manage.py check

Write-Host "[OK] Django Web Application ready" -ForegroundColor Green

# --- Public tunnel (mobile data + WiFi reset links) ---
Write-Host "`n--- Public tunnel (optional, for phone on mobile data) ---" -ForegroundColor Cyan
$cf = Get-Command cloudflared -ErrorAction SilentlyContinue
if ($cf) {
    Write-Host "[OK] cloudflared found — run-dev will start public HTTPS link"
} else {
    Write-Host "[!] Install cloudflared for mobile-data reset links:" -ForegroundColor Yellow
    Write-Host "    winget install Cloudflare.cloudflared"
}

Set-Location $Root

Write-Host "`n=== Setup complete ===" -ForegroundColor Green
Write-Host "Run app:  .\scripts\run-dev.ps1"
Write-Host "Open:     http://localhost:8000`n"
