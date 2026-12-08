# Start the local application without depending on two open terminal windows.
[CmdletBinding()]
param([ValidateRange(10, 600)][int]$StartupTimeoutSeconds = 180)

$ErrorActionPreference = 'Stop'
$repoRoot = $PSScriptRoot
$logDirectory = Join-Path $repoRoot 'output/logs'

function Get-ApiStatus([string]$Url) {
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
    } catch {
        # An HTTP error still means a service answered. A connection error
        # can occur while Uvicorn starts or when the port is free.
        if ($_.Exception.Response) { return 'unexpected' }
        return 'unreachable'
    }
    try {
        $body = $response.Content | ConvertFrom-Json
        if ($response.StatusCode -eq 200 -and $body.service -eq 'Patent Intelligence API' -and $body.status -eq 'ok') {
            return 'ready'
        }
    } catch {
        # Another HTTP service may serve HTML instead of a health payload.
        return 'unexpected'
    }
    return 'unexpected'
}

function Test-BackendReady {
    $status = Get-ApiStatus 'http://127.0.0.1:8000/api/health'
    if ($status -eq 'unexpected') {
        throw 'Port 8000 is answering HTTP requests without a valid Patent Intelligence API health response. Free port 8000 and rerun start.ps1. If you previously ran this project with Chroma, check for a running patent_chroma container.'
    }
    return ($status -eq 'ready')
}

function Test-FrontendReady {
    try {
        $response = Invoke-WebRequest -Uri 'http://localhost:5173/' -UseBasicParsing -TimeoutSec 2
        return ($response.StatusCode -eq 200 -and $response.Content -match '/@vite/client')
    } catch { return $false }
}

function Wait-ForService([string]$Name, [scriptblock]$Check, $StartedProcess, [string]$ErrorLog) {
    $deadline = (Get-Date).AddSeconds($StartupTimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Check) { return }
        if ($null -ne $StartedProcess) {
            $StartedProcess.Refresh()
            if ($StartedProcess.HasExited) {
                throw "$Name exited with code $($StartedProcess.ExitCode). Check $ErrorLog"
            }
        }
        Start-Sleep -Milliseconds 500
    }
    throw "$Name did not become ready within $StartupTimeoutSeconds seconds. Check $ErrorLog"
}

New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$python = Join-Path $repoRoot 'venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Project Python environment is missing. Follow the README setup instructions first.'
}

function Get-AccountStorageStatus {
    $result = & $python (Join-Path $repoRoot 'backend/scripts/database/check_account_storage.py')
    if ($LASTEXITCODE -notin @(0, 1)) {
        throw 'Account storage check could not run. Check the backend dependencies.'
    }
    try { return ($result | ConvertFrom-Json) }
    catch { throw 'Account storage check did not return a valid status.' }
}

function Test-DockerReady {
    # Windows PowerShell 5 treats redirected native stderr as an error record.
    # An offline engine is an expected probe result, not a terminating error.
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker info --format '{{.ServerVersion}}' *> $null
        return ($LASTEXITCODE -eq 0)
    } finally { $ErrorActionPreference = $previousErrorAction }
}

$accountStorage = Get-AccountStorageStatus
if (-not $accountStorage.ready -and $accountStorage.uses_compose_mysql -and $accountStorage.state -eq 'unreachable') {
    if (-not (Get-Command docker.exe -ErrorAction SilentlyContinue)) {
        throw 'Docker is required for the configured local MySQL. Install/start Docker Desktop and rerun this script.'
    }
    if (-not (Test-DockerReady)) {
        $dockerDesktop = Join-Path $env:ProgramFiles 'Docker/Docker/Docker Desktop.exe'
        if (-not (Test-Path -LiteralPath $dockerDesktop)) {
            throw 'Docker Engine is unavailable. Start Docker Desktop and rerun this script.'
        }
        Write-Host 'Starting Docker Desktop for account storage...'
        Start-Process -FilePath $dockerDesktop -WindowStyle Hidden
        Wait-ForService 'Docker Engine' { Test-DockerReady } $null 'Docker Desktop diagnostics'
    }
    Write-Host 'Starting MySQL and waiting for its health check...'
    Push-Location $repoRoot
    try {
        & docker compose up -d --wait --wait-timeout $StartupTimeoutSeconds mysql
        if ($LASTEXITCODE -ne 0) { throw 'MySQL could not start. Check docker compose logs mysql.' }
    } finally { Pop-Location }
    $accountStorage = Get-AccountStorageStatus
}
if (-not $accountStorage.ready) { throw $accountStorage.message }
Write-Host 'Account storage is ready.'

if (Test-BackendReady) {
    Write-Host 'Backend is already running.'
} else {
    $listener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
    $apiProcess = $null
    $apiErrorLog = Join-Path $logDirectory 'backend.stderr.log'
    if ($listener) {
        Write-Host 'Port 8000 is in use; waiting for the existing backend to become ready...'
    } else {
        # A single Uvicorn process avoids the development reloader's extra
        # process. Logs and the server survive this launcher returning.
        $apiProcess = Start-Process -FilePath $python -ArgumentList @('-u', '-m', 'uvicorn', 'api.main:app', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory (Join-Path $repoRoot 'backend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory 'backend.stdout.log') -RedirectStandardError $apiErrorLog -PassThru
        Write-Host "Starting backend (PID $($apiProcess.Id)); waiting for model loading..."
    }
    Wait-ForService 'Backend' { Test-BackendReady } $apiProcess $apiErrorLog
}

if (Test-FrontendReady) {
    Write-Host 'Frontend is already running.'
} else {
    if (Get-NetTCPConnection -State Listen -LocalPort 5173 -ErrorAction SilentlyContinue) {
        throw 'Port 5173 is occupied by a different service. Stop that service or use the manual README commands.'
    }
    $vite = Join-Path $repoRoot 'frontend/node_modules/vite/bin/vite.js'
    if (-not (Test-Path -LiteralPath $vite)) {
        throw 'Frontend dependencies are missing. Run npm install in frontend first.'
    }
    $node = (Get-Command node.exe -ErrorAction Stop).Source
    $frontendErrorLog = Join-Path $logDirectory 'frontend.stderr.log'
    $frontendProcess = Start-Process -FilePath $node -ArgumentList @(('"' + $vite + '"'), '--host', 'localhost', '--port', '5173', '--strictPort') -WorkingDirectory (Join-Path $repoRoot 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory 'frontend.stdout.log') -RedirectStandardError $frontendErrorLog -PassThru
    Write-Host "Starting frontend (PID $($frontendProcess.Id))..."
    Wait-ForService 'Frontend' { Test-FrontendReady } $frontendProcess $frontendErrorLog
}

if ((Get-ApiStatus 'http://localhost:5173/api/health') -ne 'ready') {
    throw "The backend is healthy but the frontend API proxy is failing. Check the frontend logs in $logDirectory"
}
Write-Host 'Ready: http://localhost:5173'
Write-Host "Servers run in the background. Logs: $logDirectory"
