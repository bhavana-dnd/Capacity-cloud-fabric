$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$ProjectPrefix = $ProjectRoot.TrimEnd('\') + '\'
$Python = Join-Path $ProjectRoot "venv\Scripts\python.exe"
$LogDir = Join-Path $ProjectRoot "logs"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Project virtualenv Python was not found at '$Python'."
}
if (-not (Test-Path -LiteralPath $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir | Out-Null
}

$env:ROBONEXUS_DEMO_MODE = "true"
$env:REDIS_HOST = "127.0.0.1"
$env:REDIS_PORT = "6379"

# Redis does not read ROBONEXUS_DEMO_MODE. Keep it running when present; if it
# has stopped, start the repository's in-memory fakeredis TCP server.
$redis = Test-NetConnection -ComputerName 127.0.0.1 -Port 6379 -InformationLevel Quiet
if (-not $redis) {
    Start-Process -FilePath $Python -ArgumentList @("run_redis.py") `
      -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
      -RedirectStandardOutput (Join-Path $LogDir "redis-demo.log") `
      -RedirectStandardError (Join-Path $LogDir "redis-demo-error.log") | Out-Null

    $redisReady = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 500
        if (Test-NetConnection -ComputerName 127.0.0.1 -Port 6379 -InformationLevel Quiet) {
            $redisReady = $true
            break
        }
    }
    if (-not $redisReady) {
        throw "Could not start the fakeredis server. Check logs\redis-demo-error.log."
    }
}

# Stop only Python app processes launched from this checkout and matching one
# of its service entry points. This avoids terminating unrelated Python work.
try {
    $processes = Get-CimInstance Win32_Process -ErrorAction Stop
} catch {
    throw "Windows did not allow process inspection, so no processes were stopped. Run this script in a PowerShell session that can inspect Win32_Process, or stop the RoboNexus gateway, worker, and dashboard with Ctrl+C in their own terminals."
}

$servicePattern = '(?:worker\.py|dashboard\.py|uvicorn\s+server:app)'
$serviceProcesses = @($processes | Where-Object {
    $_.Name -match '^pythonw?\.exe$' -and
    $_.ExecutablePath -and
    $_.ExecutablePath.StartsWith($ProjectPrefix, [System.StringComparison]::OrdinalIgnoreCase) -and
    $_.CommandLine -match $servicePattern
})

foreach ($serviceProcess in $serviceProcesses) {
    Stop-Process -Id $serviceProcess.ProcessId -Force -ErrorAction SilentlyContinue
}

Start-Sleep -Seconds 2

# Refuse to start duplicate services if an unrelated process still owns a port.
foreach ($port in @(8000, 8501)) {
    if (Test-NetConnection -ComputerName 127.0.0.1 -Port $port -InformationLevel Quiet) {
        throw "Port $port is still in use after stopping RoboNexus processes. No replacement was started on that port."
    }
}

Start-Process -FilePath $Python -ArgumentList @(
    "-m", "uvicorn", "server:app", "--host", "127.0.0.1", "--port", "8000"
) -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $LogDir "gateway-demo.log") `
  -RedirectStandardError (Join-Path $LogDir "gateway-demo-error.log") | Out-Null

Start-Process -FilePath $Python -ArgumentList @("worker.py") `
  -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $LogDir "worker-demo.log") `
  -RedirectStandardError (Join-Path $LogDir "worker-demo-error.log") | Out-Null

Start-Process -FilePath $Python -ArgumentList @(
    "-m", "streamlit", "run", "dashboard.py", "--server.port", "8501"
) -WorkingDirectory $ProjectRoot -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $LogDir "dashboard-demo.log") `
  -RedirectStandardError (Join-Path $LogDir "dashboard-demo-error.log") | Out-Null

$health = $null
for ($attempt = 0; $attempt -lt 20; $attempt++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        break
    } catch {
        # Give Uvicorn time to import the app and connect to Redis.
    }
}

if (-not $health) {
    throw "Services were started, but the gateway health check did not answer. Check logs\gateway-demo-error.log, logs\worker-demo-error.log, and logs\redis-demo-error.log."
}
if ($health.demo_mode -ne $true) {
    throw "Gateway is responding, but demo_mode is not true. Check ROBONEXUS_ENV and logs\gateway-demo-error.log."
}

Write-Host "RoboNexus restarted with demo mode enabled."
Write-Host "Gateway:   http://127.0.0.1:8000/dashboard/"
Write-Host "Streamlit: http://127.0.0.1:8501"
Write-Host "Logs:      $LogDir\*-demo*.log"
