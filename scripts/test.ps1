param(
    [switch]$IncludeLive
)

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
if (-not (Test-Path $VenvPy)) { throw 'Missing .venv. Run scripts/setup.ps1 first.' }

New-Item -ItemType Directory -Force -Path (Join-Path $Root 'artifacts') | Out-Null

Push-Location $Root
try {
    Invoke-Checked $VenvPy @('-m', 'pip', 'check')
    Invoke-Checked $VenvPy @('-m', 'ruff', 'check', 'src', 'tests')
    Invoke-Checked $VenvPy @('-m', 'mypy', 'src/aether')
    Invoke-Checked $VenvPy @('-m', 'pytest', 'tests', '-m', 'not live', '--junitxml=artifacts/backend.xml')
    if ($IncludeLive) {
        Invoke-Checked $VenvPy @('-m', 'pytest', 'tests', '-m', 'live', '--junitxml=artifacts/live.xml')
    }

    $env:NEXT_TELEMETRY_DISABLED = '1'
    $WebDir = Join-Path $Root 'web'
    Push-Location $WebDir
    try {
        Invoke-Checked 'npm' @('run', 'lint')
        Invoke-Checked 'npm' @('run', 'typecheck')
        Invoke-Checked 'npm' @('run', 'test:unit')
        Invoke-Checked 'npm' @('run', 'build')
    } finally {
        Pop-Location
    }
} finally {
    Pop-Location
}
