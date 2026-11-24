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

Push-Location $Root
try {
    if (-not (Test-Path $VenvPy)) {
        $Py312 = Get-Command py -ErrorAction SilentlyContinue
        if ($Py312) {
            Invoke-Checked 'py' @('-3.12', '-m', 'venv', '.venv')
        } else {
            Invoke-Checked 'python' @('-m', 'venv', '.venv')
        }
    }

    Invoke-Checked $VenvPy @('-m', 'pip', 'install', '--upgrade', 'pip')
    $LockFile = Join-Path $Root 'requirements.lock'
    if (Test-Path $LockFile) {
        Invoke-Checked $VenvPy @('-m', 'pip', 'install', '--extra-index-url', 'https://download.pytorch.org/whl/cpu', '-r', $LockFile)
        Invoke-Checked $VenvPy @('-m', 'pip', 'install', '--no-deps', '--no-build-isolation', '-e', '.')
    } else {
        Invoke-Checked $VenvPy @('-m', 'pip', 'install', '--index-url', 'https://download.pytorch.org/whl/cpu', 'torch', 'torchvision')
        Invoke-Checked $VenvPy @('-m', 'pip', 'install', '-e', '.[dev]')
    }
    Invoke-Checked $VenvPy @('-m', 'pip', 'check')

    $WebDir = Join-Path $Root 'web'
    if (Test-Path (Join-Path $WebDir 'package-lock.json')) {
        Push-Location $WebDir
        try {
            Invoke-Checked 'npm' @('ci')
        } finally {
            Pop-Location
        }
    }
    Invoke-Checked $VenvPy @('-m', 'aether.cli', 'doctor')
} finally {
    Pop-Location
}
