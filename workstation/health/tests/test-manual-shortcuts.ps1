# Health check shortcut is manual, and an empty shortcuts\rc folder is removed.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-manual-shortcuts.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$tk = Import-PowerShellDataFile -LiteralPath (Join-Path $repo 'toolkit.psd1')
$maker = Join-Path $repo 'workstation\make-shortcuts.ps1'
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }

$hc = @($tk.Shortcuts | Where-Object { $_.Name -eq 'Health check' })
Check 'one health shortcut' $hc.Count 1
Check 'health script path' $hc[0].Script 'health\workstation-status.ps1'
Check 'health script exists' (Test-Path -LiteralPath (Join-Path $repo ('workstation\' + $hc[0].Script))) True
$prune = @($tk.Shortcuts | Where-Object { $_.Name -eq 'Prune caches' })
Check 'one prune shortcut' $prune.Count 1
Check 'prune script path' $prune[0].Script 'maintenance\prune-caches.ps1'
Check 'prune script exists' (Test-Path -LiteralPath (Join-Path $repo ('workstation\' + $prune[0].Script))) True
Check 'prune shortcut is not a desktop link' ($prune[0].Desktop -eq $true) False
foreach ($pair in @(
    @{ Name = 'Start Cursor worker'; Script = 'cursor-worker\start-cursor-worker.ps1' },
    @{ Name = 'Stop Cursor worker'; Script = 'cursor-worker\stop-cursor-worker.ps1' }
)) {
    $row = @($tk.Shortcuts | Where-Object { $_.Name -eq $pair.Name })
    Check ("one " + $pair.Name) $row.Count 1
    Check ($pair.Name + ' script') $row[0].Script $pair.Script
    Check ($pair.Name + ' exists') (Test-Path -LiteralPath (Join-Path $repo ('workstation\' + $pair.Script))) True
}
# One Start Desktop Commander shortcut per account; the single old one is retired.
foreach ($acct in @('Personal', 'Work')) {
    $row = @($tk.Shortcuts | Where-Object { $_.Name -eq "Start Desktop Commander - $acct" })
    Check "one DC start $acct" $row.Count 1
    Check "DC start $acct script" $row[0].Script 'desktop-commander-remote\start-dc-remote.ps1'
    Check "DC start $acct args" $row[0].Args ('-Show -Account ' + $acct.ToLower())
}
Check 'accounts run side by side (no one-at-a-time note)' ((Get-Content -LiteralPath (Join-Path $repo 'toolkit.psd1') -Raw) -match 'Starting one stops the other') False
Check 'one Stop shortcut for all accounts' @($tk.Shortcuts | Where-Object { $_.Name -eq 'Stop Desktop Commander' -and $_.Script -eq 'desktop-commander-remote\stop-dc-remote.ps1' -and -not $_.Args }).Count 1
Check 'old DC start not made' @($tk.Shortcuts | Where-Object { $_.Name -eq 'Start Desktop Commander' }).Count 0
Check 'old DC start retired' @($tk.RetiredShortcuts | Where-Object { $_.Name -eq 'Start Desktop Commander' -and $_.Script -eq 'start-dc-remote.ps1' }).Count 1

# Workstation setup is the one Always link (D-2026-12-22-setup-shortcut-always); -AlwaysOnly makes only it.
$always = @($tk.Shortcuts | Where-Object { $_.Always -eq $true })
Check 'one always shortcut' $always.Count 1
Check 'always shortcut is Workstation setup' $always[0].Name 'Workstation setup'
Check 'always shortcut is on the Desktop' ($always[0].Desktop -eq $true) True
$instText = Get-Content -LiteralPath (Join-Path $repo 'install.ps1') -Raw
Check 'install passes -AlwaysOnly when part shortcuts is off' $instText.Contains('if ($scAlwaysOnly) { $scArgs += ''-AlwaysOnly'' }') True
Check 'install no longer skips every shortcut' ($instText -match 'part shortcuts not chosen: no shortcuts made') False

$startup = 0
if ($tk.StartupLinks) { $startup = @($tk.StartupLinks).Count }
Check 'no startup links' $startup 0
Check 'no scheduled task in maker' ((Get-Content -LiteralPath $maker -Raw) -match 'Register-ScheduledTask|schtasks') False

$env:WORKSTATION_WSL_DISTROS = ''
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("sc-" + [guid]::NewGuid().ToString('N'))
$desk = Join-Path $tmp 'desk'
New-Item -ItemType Directory -Path (Join-Path $tmp 'rc') -Force | Out-Null
& pwsh -NoProfile -File $maker -LinkDir $tmp -DesktopDir $desk -NoPause | Out-Null
Check 'empty rc removed' (Test-Path -LiteralPath (Join-Path $tmp 'rc')) False

New-Item -ItemType Directory -Path (Join-Path $tmp 'rc') -Force | Out-Null
Set-Content (Join-Path $tmp 'rc\keep.txt') 'x'
& pwsh -NoProfile -File $maker -LinkDir $tmp -DesktopDir $desk -NoPause | Out-Null
Check 'rc with a file stays' (Test-Path -LiteralPath (Join-Path $tmp 'rc\keep.txt')) True

# Retired shortcut: removed only while it still runs start-dc-remote.ps1. Needs WScript.Shell (Windows).
$wsh = $null; try { $wsh = New-Object -ComObject WScript.Shell } catch { }
if ($wsh) {
    $oldLnk = Join-Path $tmp 'Start Desktop Commander.lnk'
    $s = $wsh.CreateShortcut($oldLnk); $s.TargetPath = 'C:\Windows\System32\cmd.exe'; $s.Arguments = '/c start-dc-remote.ps1 -Show'; $s.Save()
    & pwsh -NoProfile -File $maker -LinkDir $tmp -DesktopDir $desk -NoPause | Out-Null
    Check 'retired DC start removed' (Test-Path -LiteralPath $oldLnk) False
    Check 'personal DC start made' (Test-Path -LiteralPath (Join-Path $tmp 'Start Desktop Commander - Personal.lnk')) True
    Check 'prune shortcut made in the shortcuts folder' (Test-Path -LiteralPath (Join-Path $tmp 'Prune caches.lnk')) True
    Check 'prune shortcut not on the Desktop' (Test-Path -LiteralPath (Join-Path $desk 'Prune caches.lnk')) False
    $wl = $wsh.CreateShortcut((Join-Path $tmp 'Start Desktop Commander - Work.lnk'))
    Check 'work DC start args' ($wl.Arguments -match 'start-dc-remote\.ps1" -Show -Account work$') True
    $s = $wsh.CreateShortcut($oldLnk); $s.TargetPath = 'C:\Windows\System32\cmd.exe'; $s.Arguments = '/c my-own-script.cmd'; $s.Save()
    & pwsh -NoProfile -File $maker -LinkDir $tmp -DesktopDir $desk -NoPause | Out-Null
    Check 'changed old link stays' (Test-Path -LiteralPath $oldLnk) True
    # -AlwaysOnly: only Workstation setup (folder + Desktop), no other link, and an old retired link is left alone.
    $t2 = Join-Path $tmp 'always'; $d2 = Join-Path $tmp 'always-desk'
    New-Item -ItemType Directory -Path $t2 -Force | Out-Null
    $old2 = Join-Path $t2 'Start Desktop Commander.lnk'
    $s = $wsh.CreateShortcut($old2); $s.TargetPath = 'C:\Windows\System32\cmd.exe'; $s.Arguments = '/c start-dc-remote.ps1 -Show'; $s.Save()
    & pwsh -NoProfile -File $maker -LinkDir $t2 -DesktopDir $d2 -NoPause -AlwaysOnly | Out-Null
    Check 'always-only: setup link in folder' (Test-Path -LiteralPath (Join-Path $t2 'Workstation setup.lnk')) True
    Check 'always-only: setup link on Desktop' (Test-Path -LiteralPath (Join-Path $d2 'Workstation setup.lnk')) True
    Check 'always-only: no health link' (Test-Path -LiteralPath (Join-Path $t2 'Health check.lnk')) False
    Check 'always-only: no Claude Code Desktop link' (Test-Path -LiteralPath (Join-Path $d2 'Claude Code (Personal).lnk')) False
    Check 'always-only: retired link left alone' (Test-Path -LiteralPath $old2) True
} else { 'SKIP retired shortcut test (Windows only)' }
Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue

if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
