Set-Location (Split-Path -Parent $PSScriptRoot)
Write-Host "Starting SilverGuard Backend with uv (http://127.0.0.1:8000/docs) ..." -ForegroundColor Cyan
uv run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
