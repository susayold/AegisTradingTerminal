$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeDir = Join-Path $projectRoot 'data\local\runtime'
$logDir = Join-Path $projectRoot 'data\local\logs'
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$apiPidFile = Join-Path $runtimeDir 'api.pid'
$webPidFile = Join-Path $runtimeDir 'web.pid'
$apiPort = 8010
$webPort = 3000

if (-not (Test-Path -LiteralPath $venvPython)) { throw 'Run .\scripts\Setup-Aegis.ps1 first.' }
New-Item -ItemType Directory -Force -Path $runtimeDir, $logDir | Out-Null

# Apply forward-only schema changes before either process starts. Alembic is
# idempotent at head and preserves existing local decision data.
Push-Location $projectRoot
try { & $venvPython -m alembic upgrade head }
finally { Pop-Location }

function Test-AegisPid([string]$pidFile) {
    if (-not (Test-Path -LiteralPath $pidFile)) { return $false }
    $savedPid = [int](Get-Content -Raw -LiteralPath $pidFile)
    return [bool](Get-Process -Id $savedPid -ErrorAction SilentlyContinue)
}

function Get-AegisListenerPid([int]$port) {
    $connection = Get-NetTCPConnection -State Listen -LocalAddress '127.0.0.1' -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $connection) { return $null }
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($connection.OwningProcess)" -ErrorAction SilentlyContinue
    if ($process -and $process.CommandLine -like "*$projectRoot*") { return [int]$connection.OwningProcess }
    throw "Port $port is already used by another application (PID $($connection.OwningProcess))."
}

if (-not (Test-AegisPid $apiPidFile)) {
    $existingApiPid = Get-AegisListenerPid $apiPort
    if ($existingApiPid) { Set-Content -LiteralPath $apiPidFile -Value $existingApiPid }
    else {
    $api = Start-Process -FilePath $venvPython `
        -ArgumentList @('-m','uvicorn','app.main:app','--app-dir','services/api','--host','127.0.0.1','--port',"$apiPort") `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'api.out.log') `
        -RedirectStandardError (Join-Path $logDir 'api.err.log')
    Set-Content -LiteralPath $apiPidFile -Value $api.Id
    }
}

if (-not (Test-AegisPid $webPidFile)) {
    $existingWebPid = Get-AegisListenerPid $webPort
    if ($existingWebPid) { Set-Content -LiteralPath $webPidFile -Value $existingWebPid }
    else {
    $env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:$apiPort/api/v1"
    $web = Start-Process -FilePath 'npm.cmd' `
        -ArgumentList @('run','dev','--prefix',(Join-Path $projectRoot 'apps\web')) `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDir 'web.out.log') `
        -RedirectStandardError (Join-Path $logDir 'web.err.log')
    Set-Content -LiteralPath $webPidFile -Value $web.Id
    }
}

$deadline = (Get-Date).AddSeconds(60)
$ready = $false
while ((Get-Date) -lt $deadline) {
    try {
        $response = Invoke-RestMethod -Uri "http://127.0.0.1:$apiPort/api/v1/health" -TimeoutSec 2
        if ($response.status -eq 'ok') { $ready = $true; break }
    }
    catch { Start-Sleep -Milliseconds 500 }
}
if (-not $ready) { throw "API did not become ready. Check $logDir\api.err.log" }

$apiListenerPid = Get-AegisListenerPid $apiPort
if ($apiListenerPid) { Set-Content -LiteralPath $apiPidFile -Value $apiListenerPid }
$webDeadline = (Get-Date).AddSeconds(60)
do {
    try { $webResponse = Invoke-WebRequest -Uri "http://127.0.0.1:$webPort" -TimeoutSec 2; $webReady = $webResponse.StatusCode -eq 200 }
    catch { $webReady = $false; Start-Sleep -Milliseconds 500 }
} while (-not $webReady -and (Get-Date) -lt $webDeadline)
if (-not $webReady) { throw "Web UI did not become ready. Check $logDir\web.err.log" }
$webListenerPid = Get-AegisListenerPid $webPort
if ($webListenerPid) { Set-Content -LiteralPath $webPidFile -Value $webListenerPid }

Start-Process "http://127.0.0.1:$webPort"
Write-Host "Aegis is running at http://127.0.0.1:$webPort" -ForegroundColor Green
Write-Host "API docs: http://127.0.0.1:$apiPort/docs"
