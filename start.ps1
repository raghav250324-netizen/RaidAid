param([switch]$Reset)

$root = $PSScriptRoot
$db = Join-Path $root "backend\war_council.db"

if ($Reset) {
    if (Test-Path $db) { Remove-Item $db -Force; Write-Host "Deleted $db" }
    else { Write-Host "No database to delete" }
}

Start-Process powershell -WorkingDirectory (Join-Path $root "backend") -ArgumentList "-NoExit", "-Command", "uv run uvicorn app.main:app --reload --port 8000"

$frontend = Join-Path $root "frontend"
if (Test-Path (Join-Path $frontend "package.json")) {
    # First run: install dependencies, then start the dev server (port 5173, proxies /api and /ws to 8000).
    $install = if (Test-Path (Join-Path $frontend "node_modules")) { "" } else { "npm install; " }
    Start-Process powershell -WorkingDirectory $frontend -ArgumentList "-NoExit", "-Command", "${install}npm run dev"
}

Write-Host "API docs: http://localhost:8000/docs"
Write-Host "UI:       http://localhost:5173"

