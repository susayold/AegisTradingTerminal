$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) { throw 'Run .\scripts\Setup-Aegis.ps1 first.' }

Push-Location $projectRoot
try {
    & $venvPython -m pytest --cov=aegis_domain --cov-report=term-missing --cov-report=html --cov-fail-under=90
    & npm.cmd run typecheck --prefix (Join-Path $projectRoot 'apps\web')
    & npm.cmd run build --prefix (Join-Path $projectRoot 'apps\web')
    Write-Host 'All Aegis checks passed.' -ForegroundColor Green
}
finally {
    Pop-Location
}

