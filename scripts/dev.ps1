# One-command local startup script (PowerShell 5.1 compatible)
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
Set-Location $RepoRoot

$VenvActivate = Join-Path $RepoRoot "venv\Scripts\Activate.ps1"
$VenvPython = Join-Path $RepoRoot "venv\Scripts\python.exe"
$PythonCmd = "python"

if (Test-Path $VenvPython) {
    $PythonCmd = $VenvPython
}
if (Test-Path $VenvActivate) {
    . $VenvActivate
}

# Create .env (and demo users) automatically if missing
$EnvFile = Join-Path $RepoRoot ".env"
if (-not (Test-Path $EnvFile)) {
    Write-Host "No .env found; running scripts/setup_local_env.py --create-users..."
    & $PythonCmd (Join-Path $RepoRoot "scripts\setup_local_env.py") --create-users
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to initialize local .env."
        exit 1
    }
}

# Start FastAPI backend and Streamlit dashboard in two separate PowerShell windows
$BackendCmd = "Set-Location '$RepoRoot'; if (Test-Path '$VenvActivate') { . '$VenvActivate' }; & '$PythonCmd' -m uvicorn backend.app.main:app --reload"
$FrontendCmd = "Set-Location '$RepoRoot'; if (Test-Path '$VenvActivate') { . '$VenvActivate' }; & '$PythonCmd' -m streamlit run frontend\streamlit_app.py"

Start-Process powershell -ArgumentList @("-NoExit", "-Command", $BackendCmd) | Out-Null
Start-Process powershell -ArgumentList @("-NoExit", "-Command", $FrontendCmd) | Out-Null

# Wait up to 60 seconds for the backend /health endpoint to respond
Write-Host "Waiting for FastAPI backend at http://127.0.0.1:8000/health ..."
$Healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $Resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        if ($Resp.status -eq "ok") {
            $Healthy = $true
            break
        }
    } catch {
        # Backend still starting up
    }
    Start-Sleep -Seconds 1
}

if (-not $Healthy) {
    Write-Error "Backend did not respond at http://127.0.0.1:8000/health within 60 seconds. Check the backend PowerShell window for details."
    exit 1
}

Write-Host "Backend is ready. Opening dashboard at http://localhost:8501 ..."
Start-Process "http://localhost:8501"
