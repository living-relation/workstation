# prune-caches.ps1: age-based pruning in temp folders only (USERPROFILE, LOCALAPPDATA, UV_CACHE_DIR, npm_config_cache and
# PATH point at a temp tree with fake uv and npm). The real caches and logs are never touched.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File workstation/maintenance/tests/test-prune-caches.ps1
$ErrorActionPreference = 'Stop'
$script = Join-Path (Split-Path -Parent $PSScriptRoot) 'prune-caches.ps1'
$pwsh = @(Get-Command powershell, pwsh -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $pwsh) { 'FAIL powershell not found'; exit 1 }
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
function J { $p = $args[0]; foreach ($a in $args[1..($args.Count - 1)]) { $p = Join-Path $p $a }; return $p }
function New-File([string]$Path, [int]$AgeDays) {
    New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
    Set-Content -LiteralPath $Path -Value 'x'
    (Get-Item -LiteralPath $Path).LastWriteTime = (Get-Date).AddDays(-$AgeDays)
}

$saved = @{}
foreach ($k in 'USERPROFILE', 'LOCALAPPDATA', 'UV_CACHE_DIR', 'npm_config_cache', 'PATH', 'FAKE_TOOL_LOG', 'FAKE_UV_EXIT', 'WORKSTATION_SKIP_DRIFT', 'APPDATA', 'OneDrive', 'OneDriveConsumer', 'OneDriveCommercial', 'CLAUDE_CONFIG_DIR', 'WORKSTATION_WSL_DISTROS', 'WORKSTATION_WSL_EXE', 'UV_NO_CONFIG') { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('prune-test-' + [guid]::NewGuid().ToString('N'))
try {
    $home_ = J $tmp 'home'; $local = J $home_ 'AppData' 'Local'; $bin = J $tmp 'bin'
    New-Item -ItemType Directory -Path $home_, $local, $bin -Force | Out-Null
    $toolLog = J $tmp 'tools.log'
    # The fake uv exits 2 when a parent pyproject.toml pins required-version and --no-config is absent.
    # That is what an older uv does in this repo (checked with uv 0.12.0). --no-config, or a directory
    # outside the repo, makes it exit 0. The script must do both.
    if ($env:OS -eq 'Windows_NT') {
        Set-Content -LiteralPath (J $bin 'uv.cmd') -Value @'
@echo off
echo cwd=%CD% args=%*>>"%FAKE_TOOL_LOG%"
if defined FAKE_UV_EXIT exit /b %FAKE_UV_EXIT%
echo %*| findstr /C:"--no-config" >nul
if errorlevel 1 goto walk
goto version
:walk
set "D=%CD%"
:walk2
if exist "%D%\pyproject.toml" (
  findstr /C:"required-version" "%D%\pyproject.toml" >nul
  if not errorlevel 1 (
    echo refused required-version>>"%FAKE_TOOL_LOG%"
    exit /b 2
  )
)
for %%I in ("%D%\..") do set "NEXT=%%~fI"
if /I "%NEXT%"=="%D%" goto version
set "D=%NEXT%"
goto walk2
:version
echo %*| findstr /C:"--version" >nul
if not errorlevel 1 (
  echo uv 0.12.5 ^(fake^)
  exit /b 0
)
exit /b 0
'@
        Set-Content -LiteralPath (J $bin 'npm.cmd') -Value "@echo off`r`necho npm %*>> `"%FAKE_TOOL_LOG%`"`r`nexit /b 0"
    } else {
        $uvSh = @'
#!/bin/sh
cwd=$(pwd)
echo "cwd=$cwd args=$*" >> "$FAKE_TOOL_LOG"
if [ -n "${FAKE_UV_EXIT:-}" ]; then
  exit "$FAKE_UV_EXIT"
fi
no_config=0
for a in "$@"; do
  if [ "$a" = "--no-config" ]; then
    no_config=1
  fi
done
if [ "$no_config" -eq 0 ]; then
  d=$cwd
  while [ -n "$d" ] && [ "$d" != "/" ]; do
    if [ -f "$d/pyproject.toml" ] && grep -q required-version "$d/pyproject.toml"; then
      echo "refused required-version" >> "$FAKE_TOOL_LOG"
      exit 2
    fi
    d=$(dirname "$d")
  done
fi
for a in "$@"; do
  if [ "$a" = "--version" ]; then
    echo "uv 0.12.5 (fake)"
    exit 0
  fi
done
exit 0
'@
        [IO.File]::WriteAllText((J $bin 'uv'), ($uvSh.Replace("`r", '') + "`n"))
        [IO.File]::WriteAllText((J $bin 'npm'), "#!/bin/sh`necho `"npm `$*`" >> `"`$FAKE_TOOL_LOG`"`nexit 0`n")
        & chmod +x (J $bin 'uv') (J $bin 'npm')
    }
    if ($env:OS -eq 'Windows_NT') { $uvExe = J $bin 'uv.cmd' } else { $uvExe = J $bin 'uv' }
    $env:USERPROFILE = $home_; $env:LOCALAPPDATA = $local
    $env:UV_CACHE_DIR = J $tmp 'uvcache'; $env:npm_config_cache = J $tmp 'npmcache'
    $env:PATH = $bin + [IO.Path]::PathSeparator + $saved['PATH']
    $env:FAKE_TOOL_LOG = $toolLog
    $env:WORKSTATION_SKIP_DRIFT = '1'   # drift runs are tested in workstation/health/tests/test-drift.ps1
    # '-' means no distro. An empty value does not reach a child process on Windows.
    $env:WORKSTATION_WSL_DISTROS = '-'
    Remove-Item Env:WORKSTATION_WSL_EXE -ErrorAction SilentlyContinue

    $logs = J $local 'Claude' 'Logs'
    $cb = J $home_ '.claude' 'compaction-backups'
    New-File (J $logs 'main.log') 40                     # current log: kept even when old
    New-File (J $logs 'main.old.log') 40                 # rotated, old: deleted
    New-File (J $logs 'mcp-server-x.1.log') 40           # rotated, old: deleted
    New-File (J $logs 'mcp.log.1') 2                     # rotated, new: kept
    New-File (J $logs 'notes.txt') 40                    # not a log: kept
    New-File (J $cb '20260101-aaaa-auto' 'transcript.jsonl') 40   # old: deleted, folder removed
    New-File (J $cb '20261127-bbbb-auto' 'transcript.jsonl') 1    # new: kept
    New-File (J $cb '.state' 'old.fired') 40             # old: deleted, .state kept
    New-File (J $home_ '.claude' 'plugins' '.trash' 'old.txt') 40  # never touched
    New-File (J $local 'Other' 'old.old.log') 40         # outside the folders: never touched
    New-File (J $env:UV_CACHE_DIR 'old.bin') 40          # only uv prunes its cache
    $pruneLog = J $local 'Workstation' 'logs' 'prune-caches.log'

    # -WhatIf: lists counts and size, deletes nothing, runs no tool, writes no log. -KeepDays skips the question.
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -WhatIf 2>&1
    $out = $o -join "`n"
    Check 'whatif exits 0' $LASTEXITCODE 0
    Check 'whatif lists main.old.log' ($out -match 'WOULD delete .*main\.old\.log') True
    Check 'whatif lists uv' ($out -match 'WOULD run: uv --no-config cache prune') True
    Check 'whatif says uv has no age option' ($out -match 'cache prune from a neutral directory \(no age option') True
    Check 'whatif names the uv path' ($out -match [regex]::Escape($uvExe)) True
    Check 'whatif says WSL has no distro' ($out -match 'WSL: no distro') True
    Check 'whatif says npm has no age option' ($out -match 'npm cache verify \(no age option') True
    Check 'whatif shows a log count' ($out -match 'Claude Desktop logs: \d+ file\(s\), .+ older than 30 day') True
    Check 'whatif does not list main.log' ($out -match 'main\.log(\s|$)') False
    Check 'whatif keeps main.old.log' (Test-Path (J $logs 'main.old.log')) True
    Check 'whatif keeps old transcript' (Test-Path (J $cb '20260101-aaaa-auto' 'transcript.jsonl')) True
    Check 'whatif runs no tool' (Test-Path $toolLog) False
    Check 'whatif writes no log' (Test-Path $pruneLog) False

    # No means nothing is cleaned. The days question is not asked when -KeepDays is passed.
    $o = 'n' | & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 2>&1
    $out = $o -join "`n"
    Check 'decline exits 0' $LASTEXITCODE 0
    Check 'decline says nothing changed' ($out -match 'Nothing was changed') True
    Check 'decline asks y/N' ($out -match 'Clean these\? \[y/N\]') True
    Check 'decline does not ask days' ($out -match 'How many days of data to keep\?') False
    Check 'decline keeps main.old.log' (Test-Path (J $logs 'main.old.log')) True
    Check 'decline runs no tool' (Test-Path $toolLog) False

    # A negative -KeepDays is refused and deletes nothing.
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays -1 -Yes 2>&1
    Check 'negative keepdays exits 1' $LASTEXITCODE 1
    Check 'negative keepdays deletes nothing' (Test-Path (J $logs 'main.old.log')) True

    # The pin is what exits 2. This does not go through prune-caches.ps1.
    $repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
    Push-Location $repoRoot
    try {
        & $uvExe cache prune
        Check 'older uv in this repo without --no-config exits 2' $LASTEXITCODE 2
    } finally { Pop-Location }
    Remove-Item -LiteralPath $toolLog -Force -ErrorAction SilentlyContinue

    # No -KeepDays: bad answers are asked again, then y cleans. This is the real delete.
    $o = @('nope', '-4', '30', 'y') | & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script 2>&1
    $out = $o -join "`n"
    Check 'prompt asks the days question' ($out -match 'How many days of data to keep\?') True
    Check 'prompt rejects a bad answer' ($out -match 'Enter a whole number, 0 or more') True
    Check 'run exits 0' $LASTEXITCODE 0
    Check 'current main.log kept' (Test-Path (J $logs 'main.log')) True
    Check 'main.old.log deleted' (Test-Path (J $logs 'main.old.log')) False
    Check 'mcp-server-x.1.log deleted' (Test-Path (J $logs 'mcp-server-x.1.log')) False
    Check 'new rotated log kept' (Test-Path (J $logs 'mcp.log.1')) True
    Check 'non-log kept' (Test-Path (J $logs 'notes.txt')) True
    Check 'old compaction folder removed' (Test-Path (J $cb '20260101-aaaa-auto')) False
    Check 'new compaction backup kept' (Test-Path (J $cb '20261127-bbbb-auto' 'transcript.jsonl')) True
    Check 'old .state file deleted' (Test-Path (J $cb '.state' 'old.fired')) False
    Check '.state folder kept' (Test-Path (J $cb '.state')) True
    Check 'plugins .trash untouched' (Test-Path (J $home_ '.claude' 'plugins' '.trash' 'old.txt')) True
    Check 'outside folder untouched' (Test-Path (J $local 'Other' 'old.old.log')) True
    Check 'uv cache file untouched by delete' (Test-Path (J $env:UV_CACHE_DIR 'old.bin')) True
    $tl = ''; if (Test-Path $toolLog) { $tl = (Get-Content -LiteralPath $toolLog) -join "`n" }
    Check 'uv cache prune ran with --no-config' ($tl -match '--no-config cache prune') True
    Check 'uv prune cwd is outside this repo' ($tl -notmatch ('cwd=' + [regex]::Escape($repoRoot))) True
    Check 'npm cache verify ran' ($tl -match 'npm cache verify') True
    Check 'summary log written' (Test-Path $pruneLog) True
    $ll = @(Get-Content -LiteralPath $pruneLog)
    Check 'one summary line' $ll.Count 1
    Check 'summary counts 4 files' ($ll[0] -match 'deleted 4 file\(s\)') True
    Check 'summary uv ok' ($ll[0] -match 'uv: ok') True
    Check 'summary names the uv path' ($ll[0] -match [regex]::Escape($uvExe)) True
    Check 'summary names the uv version' ($ll[0] -match 'uv 0\.12\.5') True
    Check 'summary says wsl skipped' ($ll[0] -match 'wsl: skipped \(no distro\)') True

    # -KeepDays larger than every file's age: nothing more is deleted; log grows by one line.
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 1000 -Yes 2>&1
    Check 'keepdays exits 0' $LASTEXITCODE 0
    Check 'keepdays keeps main.log' (Test-Path (J $logs 'main.log')) True
    Check 'second summary line' @(Get-Content -LiteralPath $pruneLog).Count 2
    Check 'second run deleted 0' (@(Get-Content -LiteralPath $pruneLog)[1] -match 'deleted 0 file') True

    # KeepDays 0 deletes every rotated log and old backup, and still keeps the current log.
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 0 -Yes 2>&1
    Check 'keep 0 exits 0' $LASTEXITCODE 0
    Check 'keep 0 deletes the young rotated log' (Test-Path (J $logs 'mcp.log.1')) False
    Check 'keep 0 keeps the current log' (Test-Path (J $logs 'main.log')) True
    Check 'keep 0 keeps plugins .trash' (Test-Path (J $home_ '.claude' 'plugins' '.trash' 'old.txt')) True

    # A failing tool is reported and the script exits non-zero.
    $env:FAKE_UV_EXIT = '3'
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    Check 'uv failure exits 1' $LASTEXITCODE 1
    Check 'uv failure logged' (@(Get-Content -LiteralPath $pruneLog)[-1] -match 'uv: exit 3') True
    Remove-Item Env:FAKE_UV_EXIT

    # Drift checks run after pruning (all env in the temp tree; no OneDrive; the projects root is a temp folder).
    $env:LOCALAPPDATA = $local
    $env:APPDATA = J $home_ 'AppData' 'Roaming'
    foreach ($k in 'OneDrive', 'OneDriveConsumer', 'OneDriveCommercial', 'CLAUDE_CONFIG_DIR') { Remove-Item "Env:$k" -ErrorAction SilentlyContinue }
    $projRoot = J $tmp 'projects'
    New-Item -ItemType Directory -Path (J $projRoot 'active') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $local 'Workstation') -Force | Out-Null
    [IO.File]::WriteAllText((J $local 'Workstation' 'workstation.json'), ('{"projectsRoot": ' + (ConvertTo-Json $projRoot) + '}'))
    Remove-Item Env:WORKSTATION_SKIP_DRIFT
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -WhatIf 2>&1
    Check 'whatif says it would run drift' (($o -join "`n") -match 'WOULD run: drift checks') True
    Check 'whatif writes no drift.json' (Test-Path (J $local 'Workstation' 'drift.json')) False
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    Check 'run with drift exits 0' $LASTEXITCODE 0
    Check 'drift.json written' (Test-Path (J $local 'Workstation' 'drift.json')) True
    Check 'drift.log written' (Test-Path (J $local 'Workstation' 'logs' 'drift.log')) True
    Check 'drift summary line printed' (($o -join "`n") -match 'drift: \d+ warning\(s\)') True
    $env:WORKSTATION_SKIP_DRIFT = '1'
    Remove-Item (J $local 'Workstation' 'drift.json')
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    Check 'skip env var skips drift' (Test-Path (J $local 'Workstation' 'drift.json')) False

    # The log folder cannot be made (LOCALAPPDATA is a file): that step fails, so the exit code is not 0.
    $blocker = J $tmp 'blocker'
    Set-Content -LiteralPath $blocker -Value 'x'
    $env:LOCALAPPDATA = $blocker
    $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    Check 'unwritable log exits 1' $LASTEXITCODE 1
} finally {
    foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
