param(
    [ValidateSet('backup', 'restore')]
    [string]$Action = 'backup',
    [string]$Archive = '',
    [string]$TargetDir = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPy)) { throw 'Missing .venv. Run scripts/setup.ps1 first.' }

Push-Location $Root
try {
    if ($Action -eq 'backup') {
        $dest = if ($Archive) { $Archive } else {
            $stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmssZ')
            Join-Path $Root "artifacts\backups\aether-backup-$stamp.zip"
        }
        & $VenvPy -m aether.cli backup --output $dest --json
        if ($LASTEXITCODE -ne 0) { throw "Backup failed (exit $LASTEXITCODE)" }
    } else {
        if (-not $Archive) { throw 'Specify -Archive <path-to-backup.zip> for restore.' }
        if (-not $TargetDir) { throw 'Specify -TargetDir <empty-restore-dir> for restore.' }
        & $VenvPy -m aether.cli restore --archive $Archive --target-dir $TargetDir --json
        if ($LASTEXITCODE -ne 0) { throw "Restore failed (exit $LASTEXITCODE)" }
    }
} finally {
    Pop-Location
}
