#Requires -Version 5.1
# Health check (read-only): memory, hooks, skills, the phone remote,
# the manual Cursor worker, cache sizes (a leftover Workstation-PruneCaches task is a warning), and drift checks. [ RUN ] = running, [STOP] = off (normal for a manual tool),
# [ -- ] = not checked or info only, [WARN] / [FAIL] = needs a fix.
# -NoPause never prompts.
param([switch]$NoPause)
. (Join-Path $PSScriptRoot 'workstation-common.ps1')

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
Wait-BridgeClose -NoPause:$NoPause
exit 0
