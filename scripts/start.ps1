param(
    [ValidateRange(1024, 65535)]
    [int]$Port = 8765,
    [switch]$NoBrowser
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
        if ($cmd -notmatch 'aether\.cli\s+serve') {
            return $false
        }
        return $true
    } catch {
        return $false
    }
}

$PidFile = Join-Path $RunDir 'api.pid.json'
if (Test-Path $PidFile) {
    try {
        $prev = Get-Content $PidFile -Raw | ConvertFrom-Json
        $prevPid = [int]$prev.pid
        $prevPort = [int]$prev.port
        $prevStart = if ($prev.PSObject.Properties.Name -contains 'start_time_utc') { [string]$prev.start_time_utc } else { '' }
        $prevExe = if ($prev.PSObject.Properties.Name -contains 'executable_path') { [string]$prev.executable_path } else { $VenvPyResolved }
        if ($prevPort -ge 1024 -and $prevPort -le 65535 -and (Test-OwnedAetherProcess -TargetPid $prevPid -ExpectedExe $prevExe -ExpectedStartTimeUtc $prevStart)) {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:$prevPort/api/v1/health" -TimeoutSec 2 -ErrorAction SilentlyContinue
            if ($health -and $health.instance_id) {
                Write-Output "AETHER already running at http://127.0.0.1:$prevPort/ (instance $($health.instance_id))"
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
            $ready = $true
            break
        }
    } catch { }
    Start-Sleep -Milliseconds 250
}

if (-not $ready) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    throw "Timed out waiting for AETHER API readiness on 127.0.0.1:$Port"
}

$procRefresh = Get-Process -Id $proc.Id -ErrorAction Stop
@{
    pid = $proc.Id
    port = $Port
    started_at = (Get-Date).ToUniversalTime().ToString('o')
    start_time_utc = $procRefresh.StartTime.ToUniversalTime().ToString('o')
    executable_path = $VenvPyResolved
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

$LaunchUrl = "http://127.0.0.1:$Port/"
Write-Output "AETHER ready at $LaunchUrl (PID $($proc.Id))."
if (-not $NoBrowser) {
    try {
        Start-Process $LaunchUrl
    } catch {
        Write-Output "Open your browser at: $LaunchUrl"
    }
}
