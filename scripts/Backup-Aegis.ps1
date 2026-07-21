$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
$database = Join-Path $projectRoot 'data\local\aegis.db'
$backupDir = Join-Path $projectRoot 'data\local\backups'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$destination = Join-Path $backupDir "aegis-$stamp.db"
if (-not (Test-Path -LiteralPath $venvPython)) { throw 'Run setup first.' }
& $venvPython (Join-Path $PSScriptRoot 'backup_db.py') $database $destination
Write-Host "Backup created: $destination" -ForegroundColor Green

