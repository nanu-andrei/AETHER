param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8765,
    [switch]$NoBrowser,
    [switch]$NoWorker
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPy)) { throw 'Missing .venv. Run scripts/setup.ps1 first.' }
$VenvPyResolved = (Resolve-Path $VenvPy).Path

$RunDir = Join-Path $Root 'projects\.runtime'
$LogsDir = Join-Path $RunDir 'logs'
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null

function Test-OwnedAetherProcess {
    param(
        [int]$TargetPid,
        [string]$ExpectedExe,
        [string]$CmdPattern,
        [string]$ExpectedStartTimeUtc = ''
    )
    $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if (-not $proc) { return $false }
    try {
        if ($ExpectedStartTimeUtc) {
            $actualStart = $proc.StartTime.ToUniversalTime().ToString('o')
            if ($actualStart -ne $ExpectedStartTimeUtc) { return $false }
        }
        $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $TargetPid" -ErrorAction SilentlyContinue
        if (-not $cim) { return $false }
        $exe = [string]$cim.ExecutablePath
        $cmd = [string]$cim.CommandLine
        if (-not $exe -or ([System.StringComparer]::OrdinalIgnoreCase.Compare($exe, $ExpectedExe) -ne 0)) {
            return $false
        }
        if ($cmd -notmatch $CmdPattern) {
            return $false
        }
        return $true
    } catch {
        return $false
    }
}

$ApiPidFile = Join-Path $RunDir 'api.pid.json'
$WorkerPidFile = Join-Path $RunDir 'worker.pid.json'

if (-not $NoWorker) {
    $workerRunning = $false
    if (Test-Path $WorkerPidFile) {
        try {
            $prevW = Get-Content $WorkerPidFile -Raw | ConvertFrom-Json
            $prevWPid = [int]$prevW.pid
            $prevWStart = if ($prevW.PSObject.Properties.Name -contains 'start_time_utc') { [string]$prevW.start_time_utc } else { '' }
            $prevWExe = if ($prevW.PSObject.Properties.Name -contains 'executable_path') { [string]$prevW.executable_path } else { $VenvPyResolved }
            if (Test-OwnedAetherProcess -TargetPid $prevWPid -ExpectedExe $prevWExe -CmdPattern 'aether\.cli\s+worker' -ExpectedStartTimeUtc $prevWStart) {
                $workerRunning = $true
            }
        } catch { }
    }
    if (-not $workerRunning) {
        $wStdout = Join-Path $LogsDir 'worker.stdout.log'
        $wStderr = Join-Path $LogsDir 'worker.stderr.log'
        $wProc = Start-Process -FilePath $VenvPyResolved `
            -ArgumentList @('-m', 'aether.cli', 'worker') `
            -WorkingDirectory $Root `
            -RedirectStandardOutput $wStdout `
            -RedirectStandardError $wStderr `
            -PassThru `
            -WindowStyle Hidden
        Start-Sleep -Milliseconds 350
        if ($wProc.HasExited) {
            $wErrText = if (Test-Path $wStderr) { Get-Content $wStderr -Tail 30 | Out-String } else { '' }
            throw "AETHER worker exited prematurely with code $($wProc.ExitCode).`n$wErrText"
        }
        $wRefresh = Get-Process -Id $wProc.Id -ErrorAction Stop
        @{
            pid = $wProc.Id
            started_at = (Get-Date).ToUniversalTime().ToString('o')
            start_time_utc = $wRefresh.StartTime.ToUniversalTime().ToString('o')
            executable_path = $VenvPyResolved
        } | ConvertTo-Json | Set-Content -Path $WorkerPidFile -Encoding UTF8
    }
}

if (Test-Path $ApiPidFile) {
    try {
        $prev = Get-Content $ApiPidFile -Raw | ConvertFrom-Json
        $prevPid = [int]$prev.pid
        $prevPort = [int]$prev.port
        $prevStart = if ($prev.PSObject.Properties.Name -contains 'start_time_utc') { [string]$prev.start_time_utc } else { '' }
        $prevExe = if ($prev.PSObject.Properties.Name -contains 'executable_path') { [string]$prev.executable_path } else { $VenvPyResolved }
        if ($prevPort -ge 1024 -and $prevPort -le 65535 -and (Test-OwnedAetherProcess -TargetPid $prevPid -ExpectedExe $prevExe -CmdPattern 'aether\.cli\s+serve' -ExpectedStartTimeUtc $prevStart)) {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$prevPort/api/v1/health" -TimeoutSec 2 -ErrorAction SilentlyContinue
            if ($health -and $health.instance_id) {
                Write-Output "AETHER already running at http://127.0.0.1:$prevPort/ (instance $($health.instance_id), worker=$($health.worker_status))"
                if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$prevPort/" }
                exit 0
            }
        }
    } catch { }
}

$BootstrapFile = Join-Path $RunDir 'bootstrap.token'
$StdoutLog = Join-Path $LogsDir 'api.stdout.log'
$StderrLog = Join-Path $LogsDir 'api.stderr.log'

$QuotedBootstrap = '"' + $BootstrapFile + '"'
$proc = Start-Process -FilePath $VenvPyResolved `
    -ArgumentList @('-m', 'aether.cli', 'serve', '--port', "$Port", '--bootstrap-file', $QuotedBootstrap) `
    -WorkingDirectory $Root `
    -RedirectStandardOutput $StdoutLog `
    -RedirectStandardError $StderrLog `
    -PassThru `
    -WindowStyle Hidden

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    if ($proc.HasExited) {
        $errText = if (Test-Path $StderrLog) { Get-Content $StderrLog -Tail 30 | Out-String } else { '' }
        throw "AETHER API exited prematurely with code $($proc.ExitCode).`n$errText"
    }
    try {
        $h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2 -ErrorAction Stop
        if ($h.status -eq 'ok' -and $h.instance_id) {
            if ($NoWorker -or $h.worker_status -eq 'online') {
                $ready = $true
                break
            }
        }
    } catch { }
    Start-Sleep -Milliseconds 250
}

if (-not $ready) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    throw "Timed out waiting for AETHER API/worker readiness on 127.0.0.1:$Port"
}

$procRefresh = Get-Process -Id $proc.Id -ErrorAction Stop
@{
    pid = $proc.Id
    port = $Port
    started_at = (Get-Date).ToUniversalTime().ToString('o')
    start_time_utc = $procRefresh.StartTime.ToUniversalTime().ToString('o')
    executable_path = $VenvPyResolved
} | ConvertTo-Json | Set-Content -Path $ApiPidFile -Encoding UTF8

$LaunchUrl = "http://127.0.0.1:$Port/"
Write-Output "AETHER ready at $LaunchUrl (API PID $($proc.Id))."
if (-not $NoBrowser) {
    try {
        Start-Process $LaunchUrl
    } catch {
        Write-Output "Open your browser at: $LaunchUrl"
    }
}
