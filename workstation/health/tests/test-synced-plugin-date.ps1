# Tests for Get-SyncedWorkstationCore's LastSync and folder pick (claude-ai-plugin.ps1).
# Synced files can all carry the zip default date 1980-01-01; an old copy can sit beside the current one.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-synced-plugin-date.ps1
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot '..\claude-ai-plugin.ps1')

$fail = 0
function Check([string]$What, $Got, $Want) {
    if ($Got -eq $Want) { "PASS $What" }
    else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ }
}

$zipDate = Get-Date '1980-01-01 00:00:00'
function New-SyncedCopy([string]$Synced, [string]$Name, $FileTime, $FolderTime) {
    $dir = Join-Path $Synced $Name
    $meta = Join-Path $dir '.claude-plugin'
    New-Item -ItemType Directory -Path $meta -Force | Out-Null
    $pj = Join-Path $meta 'plugin.json'
    Set-Content -LiteralPath $pj -Value '{"name":"workstation-core"}' -Encoding Ascii
    $readme = Join-Path $dir 'README.md'
    Set-Content -LiteralPath $readme -Value 'x' -Encoding Ascii
    foreach ($p in @($pj, $readme)) { (Get-Item -LiteralPath $p -Force).LastWriteTime = $FileTime }
    (Get-Item -LiteralPath $meta -Force).LastWriteTime = $FileTime
    (Get-Item -LiteralPath $dir -Force).LastWriteTime = $FolderTime
    return $dir
}

$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("ws-synced-date-" + [guid]::NewGuid().ToString('N'))
try {
    $home1 = Join-Path $tmp 'a'
    $synced = Join-Path $home1 '.claude\plugins\synced'
    $old = Get-Date '2026-12-15 09:00:00'
    $cur = Get-Date '2026-12-21 15:56:00'

    # Case 1: every file is dated 1980: use the folder's own time.
    $only = New-SyncedCopy $synced 'workstation-core' $zipDate $cur
    $s = Get-SyncedWorkstationCore -UserRoot $home1 -PluginsDir (Join-Path $home1 '.claude\plugins')
    Check 'found' $s.Found $true
    Check '1980 files use folder time' $s.LastSync $cur

    # Case 2: an old copy (12/15) and the current copy (~g2, 12/21): pick the newest folder.
    $null = New-SyncedCopy $synced 'workstation-core' $zipDate $old
    $g2 = New-SyncedCopy $synced 'workstation-core~g2' $zipDate $cur
    $s = Get-SyncedWorkstationCore -UserRoot $home1 -PluginsDir (Join-Path $home1 '.claude\plugins')
    Check 'newest folder picked' $s.Path $g2
    Check 'newest folder time' $s.LastSync $cur

    # Same, with the old copy the newer one on disk: the pick follows the date, not the name order.
    $null = New-SyncedCopy $synced 'workstation-core' $zipDate $cur
    $null = New-SyncedCopy $synced 'workstation-core~g2' $zipDate $old
    $s = Get-SyncedWorkstationCore -UserRoot $home1 -PluginsDir (Join-Path $home1 '.claude\plugins')
    Check 'pick follows date' $s.Path $only

    # Case 3: real file dates win over the folder time.
    $home2 = Join-Path $tmp 'b'
    $synced2 = Join-Path $home2 '.claude\plugins\synced'
    $null = New-SyncedCopy $synced2 'workstation-core' $cur $old
    $s = Get-SyncedWorkstationCore -UserRoot $home2 -PluginsDir (Join-Path $home2 '.claude\plugins')
    Check 'real file time kept' $s.LastSync $cur

    # Case 4: folder and files all 1980: unknown (null), never 1980.
    $home3 = Join-Path $tmp 'c'
    $synced3 = Join-Path $home3 '.claude\plugins\synced'
    $null = New-SyncedCopy $synced3 'workstation-core' $zipDate $zipDate
    $s = Get-SyncedWorkstationCore -UserRoot $home3 -PluginsDir (Join-Path $home3 '.claude\plugins')
    Check 'all 1980 still found' $s.Found $true
    Check 'all 1980 is unknown' ($null -eq $s.LastSync) $true
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

if ($fail -gt 0) { Write-Error "$fail test(s) failed"; exit 1 }
'OK'
exit 0
