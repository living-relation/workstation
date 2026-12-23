# Runs the read-only drift checks and saves the result; also run at the end of a manual prune-caches.ps1.
# Decision D-2026-12-03-drift-checks. Also safe to run by hand. Checks report only: they never fix, delete or change anything.
# Windows PowerShell 5.1 compatible (also runs under pwsh), ASCII only.
#   1 plugin versions per Claude config folder   2 hooks wired twice   3 broken junctions and symlinks
#   4 git repos inside OneDrive                  5 terminal vs Claude Desktop Claude Code version
#   6 plain skills that share a name with a workstation-core plugin skill, and skillOverrides keys that name one
# Writes the latest result to %LOCALAPPDATA%\Workstation\drift.json (timestamp, recheck command, findings) and appends
# one summary line to %LOCALAPPDATA%\Workstation\logs\drift.log (last 200 lines kept). The health check runs the same
# checks live and shows this file's age; no session banner reads it any more (D-2026-12-22-dead-pieces-out). -NoWrite prints the findings and writes nothing. Always exits 0.
#   powershell -NoProfile -ExecutionPolicy Bypass -File drift-check.ps1 [-NoWrite] [-ProjectsRoot <folder>]
[CmdletBinding()]
param(
    [switch]$NoWrite,
    [string]$ProjectsRoot
)
$ErrorActionPreference = 'Continue'
$utf8 = New-Object System.Text.UTF8Encoding $false
try {
    . (Join-Path $PSScriptRoot 'drift-lib.ps1')
    if (-not $ProjectsRoot) {
        try { . (Join-Path (Split-Path -Parent $PSScriptRoot) 'paths.ps1'); $ProjectsRoot = $WsProjectsRoot } catch { $ProjectsRoot = $null }
    }
    $r = Invoke-DriftChecks -ProjectsRoot $ProjectsRoot
    $findings = @($r.Findings)
    $warn = @($findings | Where-Object { $_.Level -eq 'WARN' })
    $info = @($findings | Where-Object { $_.Level -eq 'INFO' })
    foreach ($f in $findings) { Write-Output ("[{0}] {1}: {2}" -f $f.Level, $f.Check, $f.Message) }
    $line = ('{0} drift: {1} warning(s), {2} info' -f (Get-Date -Format 's'), $warn.Count, $info.Count)
    if ($warn.Count) { $line += ' (' + ((@($warn | ForEach-Object { $_.Check }) | Group-Object | ForEach-Object { "$($_.Name):$($_.Count)" }) -join ', ') + ')' }
    Write-Output $line
    if (-not $NoWrite) {
        $dir = Get-DriftStateDir
        New-Item -ItemType Directory -Path (Join-Path $dir 'logs') -Force -ErrorAction Stop | Out-Null
        $self = Join-Path $PSScriptRoot 'drift-check.ps1'
        $result = [ordered]@{
            timestamp = (Get-Date).ToString('o')
            warnCount = $warn.Count
            recheck   = ('powershell -NoProfile -ExecutionPolicy Bypass -File "{0}"' -f $self)
            findings  = @($findings | ForEach-Object { [ordered]@{ check = $_.Check; level = $_.Level; message = $_.Message } })
        }
        [IO.File]::WriteAllText((Join-Path $dir 'drift.json'), ($result | ConvertTo-Json -Depth 5), $utf8)
        $logFile = Join-Path (Join-Path $dir 'logs') 'drift.log'
        $old = @(); if (Test-Path -LiteralPath $logFile) { $old = @(Get-Content -LiteralPath $logFile -Encoding UTF8 -ErrorAction SilentlyContinue) }
        [IO.File]::WriteAllLines($logFile, [string[]]@($old + $line | Select-Object -Last 200), $utf8)
    }
} catch { Write-Output "drift-check: could not finish: $($_.Exception.Message)" }
exit 0
