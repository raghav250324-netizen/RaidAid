param([switch]$Reset)

$root = $PSScriptRoot
$db = Join-Path $root "backend\war_council.db"

if ($Reset) {
    if (Test-Path $db) { Remove-Item $db -Force; Write-Host "Deleted $db" }
    else { Write-Host "No database to delete" }
}

Start-Process powershell -WorkingDirectory (Join-Path $root "backend") -ArgumentList "-NoExit", "-Command", "uv run uvicorn app.main:app --reload --port 8000"

if (Test-Path (Join-Path $root "frontend\package.json")) {
    Start-Process powershell -WorkingDirectory (Join-Path $root "frontend") -ArgumentList "-NoExit", "-Command", "npm run dev"
}

Write-Host "API docs: http://localhost:8000/docs"
Write-Host "UI:       http://localhost:5173"
