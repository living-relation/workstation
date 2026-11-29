# Health check Caches section: sizes of the uv cache, npm cache and Claude Desktop logs, and the
# Workstation-PruneCaches task (WARN when missing or disabled). Temp folders and a faked task only.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-health-caches.ps1
$ErrorActionPreference = 'Stop'
$common = Join-Path (Split-Path -Parent $PSScriptRoot) 'workstation-common.ps1'
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
$saved = @{}
foreach ($k in 'USERPROFILE', 'LOCALAPPDATA', 'UV_CACHE_DIR', 'npm_config_cache', 'WORKSTATION_FAKE_PRUNE_TASK') { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('hcc-' + [guid]::NewGuid().ToString('N'))
try {
    $local = Join-Path $tmp 'local'
    $uv = Join-Path $tmp 'uv'
    New-Item -ItemType Directory -Path $local, $uv, (Join-Path $tmp 'home') -Force | Out-Null
    [IO.File]::WriteAllBytes((Join-Path $uv 'blob'), (New-Object byte[] 2048))
    $logs = Join-Path (Join-Path $local 'Claude') 'Logs'
    New-Item -ItemType Directory -Path $logs -Force | Out-Null
    [IO.File]::WriteAllBytes((Join-Path $logs 'main.log'), (New-Object byte[] 3072))
    $env:USERPROFILE = Join-Path $tmp 'home'; $env:LOCALAPPDATA = $local
    $env:UV_CACHE_DIR = $uv; $env:npm_config_cache = Join-Path $tmp 'no-npm-cache'
    . $common
    function Run-Caches { return ((Show-Caches 6>&1 | ForEach-Object { "$_" }) -join "`n") }

    $env:WORKSTATION_FAKE_PRUNE_TASK = 'none'
    $out = Run-Caches
    Check 'uv size shown' ($out -match 'uv cache: 2 KB') True
    Check 'npm missing shown' ($out -match 'npm cache: none') True
    Check 'Claude logs size shown' ($out -match 'Claude Desktop logs: 3 KB') True
    Check 'missing task warns' ($out -match '\[WARN\] scheduled task Workstation-PruneCaches is missing') True

    $env:WORKSTATION_FAKE_PRUNE_TASK = '{"State":"Ready","LastRunTime":"2026-11-22T12:00:00","LastTaskResult":0,"Action":"powershell.exe -File C:\\w\\prune-caches.ps1"}'
    $out = Run-Caches
    Check 'present task ok' ($out -match '\[ OK \] scheduled task Workstation-PruneCaches: Ready, last run 2026-11-22 12:00') True
    Check 'present task no warn' ($out -match '\[WARN\]') False

    $env:WORKSTATION_FAKE_PRUNE_TASK = '{"State":"Ready","LastRunTime":"1999-11-30T00:00:00","Action":"powershell.exe -File prune-caches.ps1"}'
    Check 'never run' ((Run-Caches) -match 'last run never') True

    $env:WORKSTATION_FAKE_PRUNE_TASK = '{"State":"Disabled","LastRunTime":null,"Action":"powershell.exe -File prune-caches.ps1"}'
    Check 'disabled task warns' ((Run-Caches) -match '\[WARN\] scheduled task Workstation-PruneCaches is disabled') True

    $env:WORKSTATION_FAKE_PRUNE_TASK = '{"State":"Ready","Action":"cmd.exe /c other.bat"}'
    Check 'foreign task warns' ((Run-Caches) -match '\[WARN\] scheduled task Workstation-PruneCaches does not run prune-caches') True

    $logDir = Join-Path (Join-Path $local 'Workstation') 'logs'
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $logDir 'prune-caches.log') -Value @('old line', '2026-11-22T12:00:00 deleted 3 file(s)')
    $env:WORKSTATION_FAKE_PRUNE_TASK = 'none'
    Check 'last prune line shown' ((Run-Caches) -match 'last prune: 2026-11-22T12:00:00 deleted 3 file') True
} finally {
    foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
