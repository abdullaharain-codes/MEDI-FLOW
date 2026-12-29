# Starts MediFlow local development infrastructure, API, web app, Celery worker and beat with one command.
# Run from the repo root:
#   powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1
# Or, if local scripts are allowed by your execution policy:
#   .\scripts\dev.ps1
$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envFile = Join-Path $root '.env'
$dockerRedisPort = 6380
$startedPids = @()

function Remove-StartedDevProcesses {
    if ($startedPids.Count -eq 0) { return }

    # stop.ps1 removes the MediFlow-owned child trees (uvicorn reloader, Next.js, pnpm, worker, beat).
    $stopScript = Join-Path $PSScriptRoot 'stop.ps1'
    if (Test-Path $stopScript) {
        powershell -NoProfile -ExecutionPolicy Bypass -File $stopScript | Out-Null
    }

    # Also stop the exact processes launched here and any descendants.
    $processes = @(Get-CimInstance Win32_Process)
    $toKill = [System.Collections.Generic.HashSet[int]]::new()
    foreach ($startedPid in $startedPids) { [void]$toKill.Add([int]$startedPid) }
    $added = $true
    while ($added) {
        $added = $false
        foreach ($proc in $processes) {
            $pidValue = [int]$proc.ProcessId
            if ($toKill.Contains($pidValue)) { continue }
            if ($toKill.Contains([int]$proc.ParentProcessId)) {
                if ($proc.Name -in @('redis-server.exe', 'mysqld.exe')) { continue }
                [void]$toKill.Add($pidValue)
                $added = $true
            }
        }
    }
    foreach ($targetPid in @($toKill | Sort-Object -Descending)) {
        if ($targetPid -le 100 -or $targetPid -eq $PID) { continue }
        Stop-Process -Id $targetPid -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
}

function Stop-Dev([string]$Message) {
    if ($startedPids.Count -gt 0) {
        [Console]::Error.WriteLine('Stopping MediFlow processes started by this script...')
        Remove-StartedDevProcesses
    }
    [Console]::Error.WriteLine($Message)
    exit 1
}

function Assert-PortFree([int]$Port, [string]$Service) {
    $listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($listeners) {
        $owners = foreach ($listener in $listeners) {
            $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" -ErrorAction SilentlyContinue
            "PID $($listener.OwningProcess) ($($proc.Name))"
        }
        Stop-Dev "Port $Port required by $Service is already in use: $($owners -join ', '). Stop that process and run this script again."
    }
}

if (-not (Test-Path $envFile)) {
    Stop-Dev "Missing .env. Copy .env.example to .env and fill in local values first."
}

Assert-PortFree 8000 'the API'
Assert-PortFree 3000 'the web app'

$envLines = Get-Content $envFile
$redisUrlLine = ($envLines | Select-String -Pattern '^\s*REDIS_URL\s*=' | Select-Object -First 1).LineNumber
$redisPasswordLine = ($envLines | Select-String -Pattern '^\s*REDIS_PASSWORD\s*=' | Select-Object -First 1).LineNumber

foreach ($line in $envLines) {
    if ($line -match '^\s*#' -or $line -match '^\s*$') { continue }
    if ($line -notmatch '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') { continue }
    $name = $Matches[1]
    $value = $Matches[2].Trim().Trim('"', "'")
    [Environment]::SetEnvironmentVariable($name, $value, 'Process')
}
$env:UV_PYTHON_PREFERENCE = 'only-system'

try {
    $redisUri = [Uri]$env:REDIS_URL
} catch {
    Stop-Dev "REDIS_URL in .env line $redisUrlLine is not a valid URL."
}
$passwordInUrl = [Uri]::UnescapeDataString($redisUri.UserInfo.Split(':')[-1])
if ($redisUri.Port -ne $dockerRedisPort) {
    Stop-Dev "REDIS_URL in .env line $redisUrlLine uses port $($redisUri.Port), but Docker Redis is published on 127.0.0.1:$dockerRedisPort. Change only the port in that line to $dockerRedisPort."
}
if ($passwordInUrl -cne $env:REDIS_PASSWORD) {
    Stop-Dev "REDIS_URL in .env line $redisUrlLine disagrees with REDIS_PASSWORD in .env line $redisPasswordLine. Update the password inside REDIS_URL to match REDIS_PASSWORD."
}

Write-Host 'Starting Docker Compose infrastructure...'
docker compose --env-file .env up -d
if ($LASTEXITCODE -ne 0) {
    Stop-Dev 'docker compose up -d failed.'
}
docker compose --env-file .env up -d --wait --wait-timeout 300 mysql redis
if ($LASTEXITCODE -ne 0) {
    Stop-Dev 'docker compose up -d --wait --wait-timeout 300 mysql redis failed.'
}

Write-Host 'Applying migrations and grants...'
Push-Location (Join-Path $root 'apps/api')
try {
    uv run --no-sync python -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        Stop-Dev 'alembic upgrade head failed.'
    }
    uv run --no-sync python -m mediflow.core.grants
    if ($LASTEXITCODE -ne 0) {
        Stop-Dev 'python -m mediflow.core.grants failed.'
    }
} finally {
    Pop-Location
}

$logDir = Join-Path $env:TEMP 'mediflow-dev'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$apiOut = Join-Path $logDir 'api.log'
$apiErr = Join-Path $logDir 'api.err.log'
$webOut = Join-Path $logDir 'web.log'
$webErr = Join-Path $logDir 'web.err.log'
$workerOut = Join-Path $logDir 'worker.log'
$workerErr = Join-Path $logDir 'worker.err.log'
$beatOut = Join-Path $logDir 'beat.log'
$beatErr = Join-Path $logDir 'beat.err.log'

$uv = (Get-Command uv -ErrorAction Stop).Source
# Start-Process cannot run pnpm.ps1; use the cmd shim so PowerShell's execution policy does not block it.
$pnpm = (Get-Command pnpm.cmd -ErrorAction Stop).Source
$apiDir = Join-Path $root 'apps/api'

Write-Host 'Starting API (hot reload), web app (hot reload), Celery worker and beat...'
try {
    $api = Start-Process -FilePath $uv `
        -ArgumentList @('run', '--no-sync', 'python', '-m', 'uvicorn', '--factory', 'mediflow.main:create_app', '--reload', '--no-proxy-headers', '--host', '127.0.0.1', '--port', '8000') `
        -WorkingDirectory $apiDir `
        -RedirectStandardOutput $apiOut -RedirectStandardError $apiErr -WindowStyle Hidden -PassThru
    $startedPids += [int]$api.Id
    $web = Start-Process -FilePath $pnpm `
        -ArgumentList @('dev') `
        -WorkingDirectory (Join-Path $root 'apps/web') `
        -RedirectStandardOutput $webOut -RedirectStandardError $webErr -WindowStyle Hidden -PassThru
    $startedPids += [int]$web.Id
    $worker = Start-Process -FilePath $uv `
        -ArgumentList @('run', '--no-sync', 'python', '-m', 'celery', '-A', 'mediflow.celery_app', 'worker', '--pool=solo', '--loglevel=INFO') `
        -WorkingDirectory $apiDir `
        -RedirectStandardOutput $workerOut -RedirectStandardError $workerErr -WindowStyle Hidden -PassThru
    $startedPids += [int]$worker.Id
    $beat = Start-Process -FilePath $uv `
        -ArgumentList @('run', '--no-sync', 'python', '-m', 'celery', '-A', 'mediflow.celery_app', 'beat', '--loglevel=INFO') `
        -WorkingDirectory $apiDir `
        -RedirectStandardOutput $beatOut -RedirectStandardError $beatErr -WindowStyle Hidden -PassThru
    $startedPids += [int]$beat.Id
} catch {
    Stop-Dev "Failed to start API/web/worker/beat: $($_.Exception.Message)"
}

$ready = $false
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    Start-Sleep -Seconds 1
    if ($api.HasExited -or $web.HasExited -or $worker.HasExited -or $beat.HasExited) {
        Stop-Dev "A MediFlow process exited before becoming healthy. Check logs: $apiErr, $webErr, $workerErr, $beatErr"
    }
    try {
        $apiHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 10
        $proxyHealth = Invoke-WebRequest -Uri 'http://localhost:3000/api/v1/health' -UseBasicParsing -TimeoutSec 10
        $page = Invoke-WebRequest -Uri 'http://localhost:3000' -UseBasicParsing -TimeoutSec 10
        if ($apiHealth.status -eq 'ok' -and $proxyHealth.StatusCode -eq 200 -and $page.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        # Wait for API/web to finish starting.
    }
}

Write-Host "API process PID: $($api.Id)  (logs: $apiOut, $apiErr)"
Write-Host "Web process PID: $($web.Id)  (logs: $webOut, $webErr)"
Write-Host "Worker process PID: $($worker.Id)  (logs: $workerOut, $workerErr)"
Write-Host "Beat process PID: $($beat.Id)  (logs: $beatOut, $beatErr)"
Write-Host 'API health: http://127.0.0.1:8000/api/v1/health'
Write-Host 'Web health page: http://localhost:3000'

if (-not $ready) {
    Stop-Dev "API/web did not become healthy within 60s. Check logs: $apiErr, $webErr, $workerErr, $beatErr"
}
Write-Host 'MediFlow dev environment is ready.'
