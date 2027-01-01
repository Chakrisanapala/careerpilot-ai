param(
    [string]$DatasetPath = "data\datasets\fake_job_postings.csv"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path $DatasetPath)) {
    Write-Error "EMSCAD dataset not found at $DatasetPath. Download 'fake_job_postings.csv' first (see docs/emscad_evaluation.md)."
    exit 1
}

Push-Location "backend"
& ".\.venv\Scripts\python.exe" -c "from pathlib import Path; import json; from app.ml.train_fraud_model import train_and_evaluate_emscad; r = train_and_evaluate_emscad(dataset_path=Path(r'$Root\$DatasetPath')); print(json.dumps(r, indent=2))"
Pop-Location
