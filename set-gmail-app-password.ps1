# Update Gmail App Password in .env and verify SMTP login.
# Usage:  .\scripts\set-gmail-app-password.ps1
# Get password: https://myaccount.google.com/apppasswords  (2FA must be ON)

$Root = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $Root '.env'
if (-not (Test-Path $EnvFile)) {
    Write-Host ".env not found at $EnvFile" -ForegroundColor Red
    exit 1
}

Write-Host "Open https://myaccount.google.com/apppasswords" -ForegroundColor Cyan
Write-Host "Create app password for 'Mail' / 'KaamSetu', then paste the 16 characters below.`n"

$secure = Read-Host "Gmail App Password" -AsSecureString
$BSTR = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($BSTR)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($BSTR)
}
$plain = ($plain -replace '\s', '').Trim()
if ($plain.Length -lt 16) {
    Write-Host "Password looks too short ($($plain.Length)). Use the 16-char App Password, not your Gmail login password." -ForegroundColor Red
    exit 1
}

$existingUser = ""
foreach ($line in (Get-Content $EnvFile)) {
    if ($line -match '^\s*EMAIL_HOST_USER\s*=\s*(.+)$') {
        $existingUser = $matches[1].Trim()
    }
}

$inputUser = Read-Host "Gmail Address (press Enter to keep '$existingUser')"
$finalUser = if ([string]::IsNullOrWhiteSpace($inputUser)) { $existingUser } else { $inputUser.Trim() }

$lines = Get-Content $EnvFile
$hasBackend = $false
$hasUser = $false
$hasPass = $false
$hasFrom = $false

$newLines = foreach ($line in $lines) {
    if ($line -match '^\s*EMAIL_BACKEND\s*=') {
        $hasBackend = $true
        "EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend"
    } elseif ($line -match '^\s*EMAIL_HOST_USER\s*=') {
        $hasUser = $true
        "EMAIL_HOST_USER=$finalUser"
    } elseif ($line -match '^\s*DEFAULT_FROM_EMAIL\s*=') {
        $hasFrom = $true
        "DEFAULT_FROM_EMAIL=$finalUser"
    } elseif ($line -match '^\s*EMAIL_HOST_PASSWORD\s*=') {
        $hasPass = $true
        "EMAIL_HOST_PASSWORD=$plain"
    } else {
        $line
    }
}
if (-not $hasBackend) { $newLines += "EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend" }
if (-not $hasUser) { $newLines += "EMAIL_HOST_USER=$finalUser" }
if (-not $hasFrom) { $newLines += "DEFAULT_FROM_EMAIL=$finalUser" }
if (-not $hasPass) { $newLines += "EMAIL_HOST_PASSWORD=$plain" }

Set-Content -Path $EnvFile -Value $newLines -Encoding UTF8

Write-Host "Saved to .env. Testing SMTP for $finalUser..." -ForegroundColor Yellow
& "$Root\backend\venv\Scripts\python.exe" "$Root\backend\manage.py" verify_email

if ($LASTEXITCODE -ne 0) {
    Write-Host "SMTP still failing. Regenerate App Password (2-Step Verification must be enabled)." -ForegroundColor Red
    exit 1
}

Write-Host "`nOK. Restart backend so it picks up the new password:" -ForegroundColor Green
Write-Host "  Stop old server, then:  cd backend; .\\venv\\Scripts\\python.exe manage.py runserver"
