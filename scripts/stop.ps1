# Stops only the MediFlow API, web, Celery worker and beat dev process trees.
# Never stops local redis-server or MySQL 8.0.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$protectedNames = @('redis-server', 'redis-server.exe', 'mysqld', 'mysqld.exe')
$launcherNames = @('cmd.exe', 'node.exe', 'uv.exe', 'python.exe')

$processMap = @{}
foreach ($proc in (Get-CimInstance Win32_Process)) {
    $processMap[[int]$proc.ProcessId] = $proc
}

function Test-MediFlowOwned([object]$proc, [string]$port) {
    if ($null -eq $proc) { return $false }
    $cmd = [string]$proc.CommandLine
    if ([string]::IsNullOrWhiteSpace($cmd)) { return $false }
    if ($port -eq 8000) {
        return ($cmd -match 'mediflow\.main:create_app')
    }
    if ($port -eq 3000) {
        return ($cmd -like "*$root*" -and ($cmd -match 'next' -or $cmd -match 'pnpm.*dev'))
    }
    return $false
}

function Test-MediFlowCelery([object]$proc) {
    if ($null -eq $proc) { return $false }
    $cmd = [string]$proc.CommandLine
    if ([string]::IsNullOrWhiteSpace($cmd)) { return $false }
    return ($cmd -match 'celery' -and $cmd -match 'mediflow\.celery_app' -and $cmd -match '\b(worker|beat)\b')
}

function Get-Ancestry([int]$startPid) {
    $chain = @()
    $current = $startPid
    $seen = @{}
    while ($processMap.ContainsKey($current) -and -not $seen.ContainsKey($current) -and $chain.Count -lt 6) {
        $seen[$current] = $true
        $proc = $processMap[$current]
        $chain += $proc
        $parent = [int]$proc.ParentProcessId
        if ($parent -le 100 -or $parent -eq $PID -or $parent -eq $PPID) { break }
        $parentProc = $processMap[$parent]
        if ($null -eq $parentProc) { break }
        if ($parentProc.Name -notin $launcherNames) { break }
        $current = $parent
    }
    return ,$chain
}

$targets = @{}
foreach ($entry in @(@(8000, 'API'), @(3000, 'web'))) {
    $port = [int]$entry[0]
    $label = [string]$entry[1]

    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    foreach ($listener in $listeners) {
        $ownerPid = [int]$listener.OwningProcess
        $chain = Get-Ancestry $ownerPid
        $owned = @($chain | Where-Object { Test-MediFlowOwned $_ "$port" })
        if ($owned.Count -eq 0) {
            [Console]::Error.WriteLine("Refusing to stop PID ${ownerPid} on port ${port}: it is not a MediFlow ${label} process.")
            exit 1
        }
        foreach ($proc in $chain) {
            $pidValue = [int]$proc.ProcessId
            if ($pidValue -gt 100 -and (Test-MediFlowOwned $proc "$port")) {
                $targets[$pidValue] = $true
            }
        }
        Write-Host "Found MediFlow ${label} process(es) on port ${port}."
    }

    # Include all MediFlow-owned processes for this service (e.g. uvicorn's reloader child
    # and Next.js/pnpm launcher), but only strict allow-listed command lines.
    foreach ($proc in $processMap.Values) {
        $pidValue = [int]$proc.ProcessId
        if ($pidValue -gt 100 -and (Test-MediFlowOwned $proc "$port")) {
            $targets[$pidValue] = $true
        }
    }
}

# Include MediFlow Celery worker and beat trees (they do not listen on a local port).
$celeryCount = 0
foreach ($proc in $processMap.Values) {
    $pidValue = [int]$proc.ProcessId
    if ($pidValue -gt 100 -and (Test-MediFlowCelery $proc)) {
        $targets[$pidValue] = $true
        $celeryCount++
    }
}
if ($celeryCount -gt 0) {
    Write-Host "Found MediFlow Celery worker/beat process(es)."
}

# Include uvicorn multiprocessing spawn children whose parent is a confirmed API target.
$apiTargetPids = @($targets.Keys | Where-Object {
    $proc = $processMap[[int]$_]
    $null -ne $proc -and ([string]$proc.CommandLine -match 'mediflow\.main:create_app')
} | ForEach-Object { [int]$_ })
foreach ($proc in $processMap.Values) {
    $pidValue = [int]$proc.ProcessId
    if ($pidValue -le 100 -or $targets.ContainsKey($pidValue)) { continue }
    $cmd = [string]$proc.CommandLine
    if ($cmd -match 'multiprocessing\.spawn.*parent_pid=(\d+)' -and $apiTargetPids -contains [int]$Matches[1]) {
        $targets[$pidValue] = $true
    }
}

if ($targets.Count -eq 0) {
    Write-Host 'No MediFlow API, web, worker or beat dev processes are running.'
    exit 0
}

foreach ($targetPid in @($targets.Keys | Sort-Object -Descending)) {
    $targetPid = [int]$targetPid
    if ($targetPid -le 100 -or $targetPid -eq $PID -or $targetPid -eq $PPID) { continue }
    $proc = $processMap[$targetPid]
    if ($proc -and $proc.Name -in $protectedNames) {
        Write-Host "Skipping protected process PID $targetPid ($($proc.Name))."
        continue
    }
    try {
        Stop-Process -Id $targetPid -Force -ErrorAction Stop
        Write-Host "Stopped PID $targetPid ($($proc.Name))."
    } catch {
        Write-Host "Already stopped PID $targetPid."
    }
}

Start-Sleep -Seconds 2
foreach ($port in @(8000, 3000)) {
    $remaining = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($remaining.Count -gt 0) {
        [Console]::Error.WriteLine("Port $port is still listening (PID $($remaining[0].OwningProcess)).")
        exit 1
    }
    Write-Host "Port $port is free."
}
Write-Host 'MediFlow dev processes stopped (local Redis and MySQL untouched).'
