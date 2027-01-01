$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== Running Backend Pytest Suite ===" -ForegroundColor Cyan
Push-Location "backend"
& ".\.venv\Scripts\python.exe" -m pytest -v
$backendExit = $LASTEXITCODE
Pop-Location

Write-Host "=== Running Frontend Typecheck, Vitest & Build ===" -ForegroundColor Cyan
Push-Location "frontend"
npm run typecheck
$tsExit = $LASTEXITCODE
npm test
$vitestExit = $LASTEXITCODE
npm run build
$buildExit = $LASTEXITCODE
Pop-Location

if ($backendExit -ne 0 -or $tsExit -ne 0 -or $vitestExit -ne 0 -or $buildExit -ne 0) {
    exit 1
}
Write-Host "All checks passed!" -ForegroundColor Green
