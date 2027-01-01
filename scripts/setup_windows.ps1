param(
    [switch]$InstallOptionalML
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== CareerPilot AI Windows Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example. Add optional API keys and TOKEN_ENCRYPTION_KEY." -ForegroundColor Yellow
}

if (-not (Test-Path "backend\.venv\Scripts\python.exe")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv backend\.venv
}

Write-Host "Installing backend Python dependencies..."
& "backend\.venv\Scripts\python.exe" -m pip install --upgrade pip
& "backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements.txt"

if ($InstallOptionalML) {
    Write-Host "Installing optional CPU PyTorch + Sentence Transformers + Playwright..."
    & "backend\.venv\Scripts\python.exe" -m pip install torch --index-url https://download.pytorch.org/whl/cpu
    & "backend\.venv\Scripts\python.exe" -m pip install -r "backend\requirements-optional.txt"
}

Write-Host "Generating Fernet TOKEN_ENCRYPTION_KEY example (copy into .env if blank):" -ForegroundColor Green
& "backend\.venv\Scripts\python.exe" -c "from cryptography.fernet import Fernet; print('TOKEN_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"

Write-Host "Installing frontend dependencies..."
Push-Location "frontend"
npm install
Pop-Location

Write-Host "Setup complete! Start with: .\scripts\start_windows.ps1" -ForegroundColor Green
