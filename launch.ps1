param(
    [switch]$Check
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[SciForge] 'uv' is required. Install it on Windows via:" -ForegroundColor Yellow
    Write-Host "  winget install --id=astral-sh.uv -e"
    exit 1
}

if (-not $env:SCIPLATFORM_EDITION) { $env:SCIPLATFORM_EDITION = "oss" }
if (-not $env:SCIPLATFORM_AUTH_MODE) { $env:SCIPLATFORM_AUTH_MODE = "local_single_user" }
if (-not $env:SCIPLATFORM_SERVE_WEB_DIST) { $env:SCIPLATFORM_SERVE_WEB_DIST = "true" }
if (-not $env:SCIPLATFORM_DATABASE_URL) { $env:SCIPLATFORM_DATABASE_URL = "sqlite:///./data/sciplatform.db" }
if (-not $env:SCIPLATFORM_STORAGE_DIR) { $env:SCIPLATFORM_STORAGE_DIR = "./data/objects" }
if (-not $env:SCIPLATFORM_WORKDIR_ROOT) { $env:SCIPLATFORM_WORKDIR_ROOT = "./data/workdirs" }

$BindHost = if ($env:SCIPLATFORM_HOST) { $env:SCIPLATFORM_HOST } else { "127.0.0.1" }
$Port = if ($env:SCIPLATFORM_PORT) { $env:SCIPLATFORM_PORT } else { "8000" }

if ($Check) {
    $uvVer = (uv --version)
    Write-Host "[SciForge] Preflight OK ($uvVer, OS=Windows, mode=$($env:SCIPLATFORM_EDITION)/$($env:SCIPLATFORM_AUTH_MODE))"
    exit 0
}

Write-Host "[SciForge] Syncing Python 3.12 scientific environment..."
uv sync --python 3.12

if (-not (Test-Path "applications/web/dist/index.html")) {
    if (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "[SciForge] Building frontend bundle (one-time)..."
        Push-Location applications/web
        try {
            npm install --no-audit --no-fund
            npm run build
        } finally {
            Pop-Location
        }
    } else {
        Write-Host "[SciForge] Note: npm not found and applications/web/dist is missing." -ForegroundColor Yellow
        Write-Host "              To open the full UI without Node.js, either download the pre-built Release .zip"
        Write-Host "              or run: docker compose -f infrastructure/docker-compose.oss.yml up --build"
        Write-Host "              API & OpenAPI docs will still run at http://${BindHost}:${Port}/docs"
    }
}

New-Item -ItemType Directory -Force -Path "data/objects", "data/workdirs" | Out-Null
Write-Host "[SciForge] Applying SQLite WAL migrations..."
uv run alembic upgrade head

$WorkerProc = Start-Process -FilePath "uv" -ArgumentList @("run", "python", "-m", "applications.worker.worker") -PassThru -NoNewWindow
$Url = "http://${BindHost}:${Port}"
Write-Host "[SciForge] Starting Workbench at $Url (No login required · Press Ctrl+C to stop)"

try {
    Start-Job -ScriptBlock { param($u) Start-Sleep -Seconds 2; Start-Process $u } -ArgumentList $Url | Out-Null
    uv run uvicorn applications.api.main:app --host $BindHost --port $Port
} finally {
    if ($WorkerProc -and -not $WorkerProc.HasExited) {
        Write-Host "[SciForge] Stopping worker ($($WorkerProc.Id))..."
        Stop-Process -Id $WorkerProc.Id -Force -ErrorAction SilentlyContinue
    }
}
