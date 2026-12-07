# Removes the Workstation-PruneCaches scheduled task. It does not register one.
# Cache pruning is manual (decision D-2026-12-07-prune-caches-manual). install.ps1 and uninstall.ps1 call this
# with -Remove. Some PCs refuse to delete a scheduled task from a normal window ("Access is denied"); then the
# caller runs this file once more as admin (one UAC prompt). -ResultFile gets one line: REMOVED, ABSENT or
# FAIL <reason>. The exit code is 0 for REMOVED or ABSENT, else 1.
param(
  [string]$ResultFile,
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$TaskName = 'Workstation-PruneCaches'

function Write-Result([string]$Line) {
  if ($ResultFile) { try { [IO.File]::WriteAllText($ResultFile, $Line) } catch { } }
  Write-Output $Line
}

try {
  if (-not $Remove) {
    Write-Result 'FAIL cache pruning is manual; this script does not register Workstation-PruneCaches'
    exit 1
  }
  $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if (-not $t) { Write-Result 'ABSENT'; exit 0 }
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
  Write-Result 'REMOVED'
  exit 0
} catch {
  Write-Result ("FAIL " + $_.Exception.Message.Trim())
  exit 1
}
