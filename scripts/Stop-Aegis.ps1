$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
$runtimeDir = Join-Path $projectRoot 'data\local\runtime'

function Stop-AegisTree([int]$processId) {
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$processId" -ErrorAction SilentlyContinue
    foreach ($child in $children) { Stop-AegisTree -processId $child.ProcessId }
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
}

foreach ($name in @('api.pid','web.pid')) {
    $pidFile = Join-Path $runtimeDir $name
    if (Test-Path -LiteralPath $pidFile) {
        $savedPid = [int](Get-Content -Raw -LiteralPath $pidFile)
        Stop-AegisTree -processId $savedPid
        Remove-Item -LiteralPath $pidFile -Force
    }
}
Write-Host 'Aegis services stopped.' -ForegroundColor Yellow

