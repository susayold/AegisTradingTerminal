$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'

Push-Location $projectRoot
try {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        $pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
        if (-not $pythonLauncher) { throw 'Python launcher (py) is required.' }
        & py -3.14 -m venv (Join-Path $projectRoot '.venv')
    }
    & $venvPython -m pip install --upgrade pip setuptools wheel
    & $venvPython -m pip install -e '.[dev]'

    New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot 'data\local') | Out-Null
    & $venvPython -m alembic upgrade head

    $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if (-not $npm) { throw 'npm.cmd is required.' }
    & npm.cmd install --prefix (Join-Path $projectRoot 'apps\web')

    Write-Host 'Aegis setup completed.' -ForegroundColor Green
    Write-Host 'Next: .\scripts\Start-Aegis.ps1'
}
finally {
    Pop-Location
}
