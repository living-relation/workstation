# Workstation-PruneCaches is manual: the helper does not register it, and preflight warns only when it is present.
# Temp home and a faked task list only. Does not read or change the real scheduled tasks.
# Usage: pwsh -NoProfile -File workstation/maintenance/tests/test-prune-task-manual.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$helper = Join-Path $repo 'workstation\maintenance\register-prune-task.ps1'
$pre = Join-Path $repo 'preflight.ps1'
$pwsh = @(Get-Command powershell, pwsh -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $pwsh) { 'FAIL powershell not found'; exit 1 }
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }

$helperText = Get-Content -LiteralPath $helper -Raw
Check 'helper does not register a task' ($helperText -match '(?<!Un)Register-ScheduledTask|New-ScheduledTaskTrigger|DaysOfWeek Sunday') False
Check 'helper can still remove' ($helperText -match 'Unregister-ScheduledTask') True

$o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $helper 2>&1
Check 'register call exits 1' $LASTEXITCODE 1
Check 'register call says manual' (($o -join "`n") -match 'FAIL cache pruning is manual') True

$saved = $env:WORKSTATION_FAKE_SCHEDULED_TASKS
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('prune-task-' + [guid]::NewGuid().ToString('N'))
try {
    $homeDir = Join-Path $tmp 'home'
    $proj = Join-Path $homeDir 'Projects'
    New-Item -ItemType Directory -Path $proj -Force | Out-Null
    $env:WORKSTATION_FAKE_SCHEDULED_TASKS = 'none'
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $pre -UserHome $homeDir -ProjectsRoot $proj -ReportDir $tmp 2>&1
    $out = $o -join "`n"
    Check 'missing task is ok' ($out -match '\[OK\s*\] tasks: Workstation-PruneCaches -- not registered \(cache pruning is manual\)') True
    Check 'missing task is not a warning' ($out -match '\[WARN\s*\].*Workstation-PruneCaches') False
    Check 'missing task is not described as something install registers' ($out -match 'install\.ps1 registers it') False

    $env:WORKSTATION_FAKE_SCHEDULED_TASKS = '[{"TaskName":"Workstation-PruneCaches","TaskPath":"\\","State":"Ready","Actions":[{"Execute":"powershell.exe","Arguments":"-File prune-caches.ps1"}]}]'
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $pre -UserHome $homeDir -ProjectsRoot $proj -ReportDir $tmp 2>&1
    $out = $o -join "`n"
    Check 'present task warns' ($out -match '\[WARN\s*\].*Workstation-PruneCaches -- cache pruning is manual') True
    Check 'present task is not already-installed' ($out -match '\[ALREADY-INSTALLED\s*\].*Workstation-PruneCaches') False
} finally {
    if ($null -eq $saved) { Remove-Item Env:WORKSTATION_FAKE_SCHEDULED_TASKS -ErrorAction SilentlyContinue }
    else { $env:WORKSTATION_FAKE_SCHEDULED_TASKS = $saved }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
