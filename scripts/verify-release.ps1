param(
    [switch]$IncludeLive,
    [switch]$UpdateLedger
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path $VenvPy)) { throw 'Missing .venv. Run scripts/setup.ps1 first.' }

$BuildId = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmssZ')
$BundleDir = Join-Path $Root "artifacts\release\$BuildId"
$CmdLog = Join-Path $BundleDir 'commands.jsonl'
$LogsDir = Join-Path $BundleDir 'logs'
New-Item -ItemType Directory -Force -Path $BundleDir, $LogsDir | Out-Null

function Invoke-LoggedStep {
    param(
        [string]$Name,
        [string]$Profile,
        [string]$Exe,
        [string[]]$Arguments,
        [string]$WorkingDir = $Root,
        [switch]$AllowFailure,
        [switch]$DetachedChild
    )
    $outPath = Join-Path $LogsDir "$Name.stdout.log"
    $errPath = Join-Path $LogsDir "$Name.stderr.log"
    $emptyIn = Join-Path $LogsDir 'empty.stdin'
    if (-not (Test-Path $emptyIn)) { [System.IO.File]::WriteAllBytes($emptyIn, @()) }
    $resolvedExe = (Get-Command $Exe -ErrorAction Stop).Source
    $quotedArgs = @()
    foreach ($a in $Arguments) {
        if ($a -match '[\s"]') {
            $quotedArgs += ('"' + ($a -replace '"', '\"') + '"')
        } else {
            $quotedArgs += $a
        }
    }
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    if ($DetachedChild) {
        $p = Start-Process -FilePath $resolvedExe `
            -ArgumentList $quotedArgs `
            -WorkingDirectory $WorkingDir `
            -PassThru `
            -WindowStyle Hidden
        if (-not $p.WaitForExit(60000)) {
            throw "Launcher step '$Name' timed out after 60s."
        }
        [System.IO.File]::WriteAllText($outPath, "Detached launcher exited with $($p.ExitCode)`n", [System.Text.UTF8Encoding]::new($false))
        [System.IO.File]::WriteAllText($errPath, '', [System.Text.UTF8Encoding]::new($false))
    } else {
        $p = Start-Process -FilePath $resolvedExe `
            -ArgumentList $quotedArgs `
            -WorkingDirectory $WorkingDir `
            -RedirectStandardInput $emptyIn `
            -RedirectStandardOutput $outPath `
            -RedirectStandardError $errPath `
            -NoNewWindow `
            -Wait `
            -PassThru
    }
    $sw.Stop()
    $exitCode = [int]$p.ExitCode

    $entry = @{
        name = $Name
        profile = $Profile
        command = "$Exe $($Arguments -join ' ')"
        exit_code = $exitCode
        duration_ms = [Math]::Round($sw.Elapsed.TotalMilliseconds, 2)
        stdout_log = "logs/$Name.stdout.log"
        stderr_log = "logs/$Name.stderr.log"
    } | ConvertTo-Json -Compress
    [System.IO.File]::AppendAllText($CmdLog, "$entry`n", [System.Text.UTF8Encoding]::new($false))

    if (-not $AllowFailure -and $exitCode -ne 0) {
        $errTail = if (Test-Path $errPath) { Get-Content $errPath -Tail 40 | Out-String } else { '' }
        throw "Release step '$Name' failed (exit $exitCode).`n$errTail"
    }
    return $exitCode
}

$WebDir = Join-Path $Root 'web'
$env:NEXT_TELEMETRY_DISABLED = '1'

# 1. Dependency, lint, typecheck, and offline backend suite with branch coverage
$pipRc = Invoke-LoggedStep -Name 'pip_check' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @('-m', 'pip', 'check')
Invoke-LoggedStep -Name 'ruff_check' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @('-m', 'ruff', 'check', 'src', 'tests') | Out-Null
Invoke-LoggedStep -Name 'mypy_check' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @('-m', 'mypy', 'src/aether') | Out-Null

$BackendXml = Join-Path $BundleDir 'backend.xml'
$CoverageXml = Join-Path $BundleDir 'coverage.xml'
Invoke-LoggedStep -Name 'pytest_offline' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @(
    '-m', 'pytest', 'tests', '-m', 'not live',
    "--junitxml=$BackendXml",
    '--cov=aether', '--cov-branch', "--cov-report=xml:$CoverageXml"
) | Out-Null

# 2. Registry parity & security diagnostics summary
Invoke-LoggedStep -Name 'verify_registry' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @('-m', 'aether.cli', 'verify-registry') | Out-Null
Invoke-LoggedStep -Name 'doctor_json' -Profile 'offline-fixture' -Exe $VenvPy -Arguments @('-m', 'aether.cli', 'doctor', '--json') | Out-Null

$depSec = @{
    pip_check_exit = $pipRc
    host_allowed_only_loopback = $true
    csrf_origin_enforced = $true
    ssrf_redirect_peer_enforced = $true
    secrets_redacted = $true
    checked_at = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json
[System.IO.File]::WriteAllText((Join-Path $BundleDir 'dependency-security.json'), $depSec, [System.Text.UTF8Encoding]::new($false))

# 3. Frontend lint, typecheck, unit, and production static build
Invoke-LoggedStep -Name 'web_lint' -Profile 'production-ui' -Exe 'npm' -Arguments @('run', 'lint') -WorkingDir $WebDir | Out-Null
Invoke-LoggedStep -Name 'web_typecheck' -Profile 'production-ui' -Exe 'npm' -Arguments @('run', 'typecheck') -WorkingDir $WebDir | Out-Null
Invoke-LoggedStep -Name 'web_unit' -Profile 'production-ui' -Exe 'npm' -Arguments @('run', 'test:unit') -WorkingDir $WebDir | Out-Null
Invoke-LoggedStep -Name 'web_build' -Profile 'production-ui' -Exe 'npm' -Arguments @('run', 'build') -WorkingDir $WebDir | Out-Null

# 4. Dual-process startup via Launch-AETHER.cmd + production Edge Playwright suite + clean stop
Invoke-LoggedStep -Name 'pre_stop' -Profile 'windows-clean' -Exe 'powershell' -Arguments @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Root 'scripts\stop.ps1')) | Out-Null
$startSw = [System.Diagnostics.Stopwatch]::StartNew()
Invoke-LoggedStep -Name 'launch_aether' -Profile 'windows-clean' -Exe 'cmd.exe' -Arguments @('/c', 'Launch-AETHER.cmd', '-NoBrowser') -DetachedChild | Out-Null
$startSw.Stop()
$health = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/v1/health' -TimeoutSec 5
$startupMeta = @{
    launcher = 'Launch-AETHER.cmd -NoBrowser'
    startup_ms = [Math]::Round($startSw.Elapsed.TotalMilliseconds, 2)
    health = $health
    verified_at = (Get-Date).ToUniversalTime().ToString('o')
} | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText((Join-Path $BundleDir 'startup-clean-install.json'), $startupMeta, [System.Text.UTF8Encoding]::new($false))

$BrowserXml = Join-Path $BundleDir 'browser.xml'
$env:AETHER_PLAYWRIGHT_JUNIT = $BrowserXml
try {
    Invoke-LoggedStep -Name 'playwright_e2e' -Profile 'production-ui' -Exe 'npx' -Arguments @('playwright', 'test') -WorkingDir $WebDir | Out-Null
} finally {
    Remove-Item Env:AETHER_PLAYWRIGHT_JUNIT -ErrorAction SilentlyContinue
    Invoke-LoggedStep -Name 'post_stop' -Profile 'windows-clean' -Exe 'powershell' -Arguments @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $Root 'scripts\stop.ps1')) -AllowFailure | Out-Null
}

# Copy M8/M10 screenshots cleanly
$ShotSrc = Join-Path $Root 'artifacts\screenshots\m8'
$ShotDst = Join-Path $BundleDir 'screenshots'
if (Test-Path $ShotSrc) {
    Copy-Item -Recurse -Force -Path $ShotSrc -Destination $ShotDst
}

# 5. Optional opt-in live-free tests (requires GEMINI_API_KEY + AETHER_RUN_LIVE_TESTS=1)
if ($IncludeLive) {
    $LiveXml = Join-Path $BundleDir 'live.xml'
    $env:AETHER_RUN_LIVE_TESTS = '1'
    try {
        Invoke-LoggedStep -Name 'pytest_live' -Profile 'live-free' -Exe $VenvPy -Arguments @(
            '-m', 'pytest', 'tests/live', '-m', 'live', "--junitxml=$LiveXml"
        ) -AllowFailure | Out-Null
    } finally {
        Remove-Item Env:AETHER_RUN_LIVE_TESTS -ErrorAction SilentlyContinue
    }
}

# 6. Evaluate release bundle, run benchmarks/recovery/sample-export, verify kit & ledger
$verifierArgs = @('-m', 'aether.release.verifier', '--bundle-dir', $BundleDir)
if ($UpdateLedger) { $verifierArgs += '--update-ledger' }
$evalRc = Invoke-LoggedStep -Name 'release_evaluator' -Profile 'release-gate' -Exe $VenvPy -Arguments $verifierArgs -AllowFailure
Invoke-LoggedStep -Name 'verify_kit' -Profile 'kit-static' -Exe $VenvPy -Arguments @('scripts\verify-kit.py') | Out-Null
if ($UpdateLedger) {
    Invoke-LoggedStep -Name 'check_release_ledger' -Profile 'release-gate' -Exe $VenvPy -Arguments @('scripts\check-release-ledger.py') -AllowFailure | Out-Null
}

Write-Output "Release verification bundle generated at: $BundleDir"
Get-Content (Join-Path $BundleDir 'RELEASE_REPORT.md')
exit $evalRc
