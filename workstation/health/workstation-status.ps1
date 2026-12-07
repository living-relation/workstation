#Requires -Version 5.1
# Health check (read-only): memory, hooks, skills, app locks, the phone remote,
# the manual Cursor worker, cache sizes (a leftover Workstation-PruneCaches task is a warning), and drift checks. [ RUN ] = running, [STOP] = off (normal for a manual tool),
# [ -- ] = not checked or info only, [WARN] / [FAIL] = needs a fix.
# -NoPause never prompts. -Locks runs only the app-lock check.
# Exit 1 if any app-lock item fails.
param([switch]$NoPause, [switch]$Locks)
. (Join-Path $PSScriptRoot 'workstation-common.ps1')

if ($Locks) {
    Write-Title 'App locks'
    $lockFails = Show-AppLocks
    if ($lockFails) { exit 1 }
    exit 0
}

Write-Title 'Health check'
Show-MemoryAndHooks
Show-Plugins
Show-DcRemote
Show-DcAutostart
Show-CursorWorker
Show-Orphans
Show-Caches
Show-Drift
Write-Host ''
$lockFails = Show-AppLocks
Wait-BridgeClose -NoPause:$NoPause
if ($lockFails) { exit 1 }
exit 0
