Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    $code = $LASTEXITCODE
    if ($code -ne 0) { throw "Command failed (exit $code): $Exe $($Arguments -join ' ')" }
}

$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
$WebDir = Join-Path $Root 'web'
if (-not (Test-Path $VenvPy)) { throw 'Missing .venv. Run scripts/setup.ps1 first.' }

$env:NEXT_TELEMETRY_DISABLED = '1'
Push-Location $WebDir
try {
    Invoke-Checked 'npm' @('run', 'typecheck')
    Invoke-Checked 'npm' @('run', 'build')
} finally {
    Pop-Location
}

$OutIndex = Join-Path $WebDir 'out\index.html'
if (-not (Test-Path $OutIndex)) {
    throw 'Frontend static export missing web/out/index.html after build.'
}
Write-Output 'Build succeeded: web/out/ static bundle ready.'
