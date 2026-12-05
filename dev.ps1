# dev.ps1 (place in repo root)
param(
    [switch]$SkipChecks
)

if (-not $SkipChecks) {
    Write-Host ">>> Running backend tests..." -ForegroundColor Cyan
    uv run --directory backend pytest -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host ">>> Running ruff lint..." -ForegroundColor Cyan
    uv run --directory backend ruff check app/services/ tests/
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host ">>> Starting API (:8000) and Web (:3000)..." -ForegroundColor Green

$browserJob = Start-Job -ScriptBlock {
    $apiReady = $false
    $webReady = $false
    for ($i = 0; $i -lt 60; $i++) {
        if (-not $apiReady) {
            try {
                $health = Invoke-RestMethod -Uri "http://localhost:8000/health" -TimeoutSec 2
                if ($health.status -eq "ok") { $apiReady = $true }
            } catch {}
        }
        if (-not $webReady) {
            try {
                $web = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 2
                if ($web.StatusCode -eq 200) { $webReady = $true }
            } catch {}
        }
        if ($apiReady -and $webReady) {
            C:\Program Files\Mozilla Firefox\firefox.exe "http://localhost:3000" -new-tab
            return
        }
        Start-Sleep -Milliseconds 500
    }
}

try {
    npx --yes concurrently --kill-others --names "API,WEB" --prefix-colors "cyan,magenta" `
        "uv run --directory backend uvicorn app.main:app --reload" `
        "npm --prefix frontend run dev"
}
finally {
    Stop-Job $browserJob -ErrorAction SilentlyContinue
    Remove-Job $browserJob -ErrorAction SilentlyContinue
}