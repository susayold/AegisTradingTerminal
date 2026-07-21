param([Parameter(Mandatory=$true)][string]$BackupPath)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = (Resolve-Path (Split-Path -Parent $PSScriptRoot)).Path
$backupRoot = Join-Path $projectRoot 'data\local\backups'
$resolvedBackup = (Resolve-Path -LiteralPath $BackupPath).Path
$resolvedBackupRoot = if (Test-Path -LiteralPath $backupRoot) { (Resolve-Path -LiteralPath $backupRoot).Path } else { throw 'Backup directory does not exist.' }
if (-not $resolvedBackup.StartsWith($resolvedBackupRoot, [System.StringComparison]::OrdinalIgnoreCase)) { throw 'Backup must be inside data\local\backups.' }
if ([IO.Path]::GetExtension($resolvedBackup) -ne '.db') { throw 'Backup must be a .db file.' }

& (Join-Path $PSScriptRoot 'Stop-Aegis.ps1')
$database = Join-Path $projectRoot 'data\local\aegis.db'
Copy-Item -LiteralPath $resolvedBackup -Destination $database -Force
Write-Host "Database restored from: $resolvedBackup" -ForegroundColor Green

