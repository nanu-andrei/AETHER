Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
$VenvPyResolved = if (Test-Path $VenvPy) { (Resolve-Path $VenvPy).Path } else { $VenvPy }
$RunDir = Join-Path $Root 'projects\.runtime'
$PidFile = Join-Path $RunDir 'api.pid.json'
$BootstrapFile = Join-Path $RunDir 'bootstrap.token'

if (-not (Test-Path $PidFile)) {
    Remove-Item -Path $BootstrapFile -Force -ErrorAction SilentlyContinue
    Write-Output 'No tracked AETHER runtime process found.'
    exit 0
}

$info = Get-Content $PidFile -Raw | ConvertFrom-Json
$targetPid = [int]$info.pid
$proc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue

if ($proc) {
    $expectedExe = if ($info.PSObject.Properties.Name -contains 'executable_path' -and $info.executable_path) {
        [string]$info.executable_path
    } else {
        $VenvPyResolved
    }
    $expectedStart = if ($info.PSObject.Properties.Name -contains 'start_time_utc' -and $info.start_time_utc) {
        [string]$info.start_time_utc
    } else {
        ''
    }
    $exeOk = $false
    $cmdOk = $false
    $startOk = $false
    try {
        $actualStart = $proc.StartTime.ToUniversalTime().ToString('o')
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $targetPid" -ErrorAction SilentlyContinue
        $exeOk = [bool]($cim -and $cim.ExecutablePath -and ([System.StringComparer]::OrdinalIgnoreCase.Compare([string]$cim.ExecutablePath, $expectedExe) -eq 0))
        $cmdOk = [bool]($cim -and ([string]$cim.CommandLine -match 'aether\.cli\s+serve'))
        $startOk = (-not $expectedStart) -or ($actualStart -eq $expectedStart)
    } catch {
        $exeOk = $false
        $cmdOk = $false
        $startOk = $false
    }

    if (-not ($exeOk -and $cmdOk -and $startOk)) {
        Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
        Remove-Item -Path $BootstrapFile -Force -ErrorAction SilentlyContinue
        throw "Refusing to terminate PID ${targetPid}: process ownership verification failed (PID may have been recycled)."
    }

    Stop-Process -Id $targetPid -ErrorAction Stop
    Write-Output "Stopped owned AETHER process PID $targetPid."
} else {
    Write-Output "Tracked PID $targetPid already exited."
}

Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
Remove-Item -Path $BootstrapFile -Force -ErrorAction SilentlyContinue
