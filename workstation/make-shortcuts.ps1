#Requires -Version 5.1
# Creates the manual shortcuts in -LinkDir. No Startup item, no Run key, no scheduled task.
# Desktop = $true entries are also written to -DesktopDir (default: the real Desktop folder).
# A WSL entry (Args contains -Wsl) is created only when wsl -l -q lists a distro.
# A hand-made Desktop link with the same name is copied into %LOCALAPPDATA%\Workstation\backups
# (SHA256 in HASHES.txt) before it is replaced. -WhatIf changes nothing.
# Also removes an old "Desktop Commander Remote" Startup link when it still runs start-dc-remote.ps1 (no backup kept),
# and each RetiredShortcuts link in -LinkDir that still runs its listed script (no backup kept).
param(
    [Parameter(Mandatory = $true)][string]$LinkDir,
    [string]$StartupDir,
    [string]$DesktopDir,
    [switch]$NoPause,
    [switch]$WhatIf
)
$ErrorActionPreference = 'Continue'
$toolkit = $PSScriptRoot
$pkg = Split-Path -Parent $toolkit
$tkFile = Join-Path $pkg 'toolkit.psd1'
try { $TK = Import-PowerShellDataFile -LiteralPath $tkFile } catch { Write-Host "cannot read $tkFile"; exit 1 }
. (Join-Path $toolkit 'claude-launch\claude-launch-lib.ps1')
$linkDir = [IO.Path]::GetFullPath($LinkDir).TrimEnd('\')
$writeDesktop = $true
if ($PSBoundParameters.ContainsKey('DesktopDir')) {
    if (-not $DesktopDir) { $writeDesktop = $false }
    else { $DesktopDir = [IO.Path]::GetFullPath($DesktopDir).TrimEnd('\') }
} else {
    try { $DesktopDir = [Environment]::GetFolderPath('Desktop') } catch { $DesktopDir = $null }
    if ($DesktopDir) { $DesktopDir = [IO.Path]::GetFullPath($DesktopDir).TrimEnd('\') }
    else { $writeDesktop = $false }
}
# Old installs left shortcuts\rc behind after the per-project remote links were removed.
# Remove that folder only when it is empty and is not a link.
$rcDir = Join-Path $linkDir 'rc'
if (Test-Path -LiteralPath $rcDir -PathType Container) {
    $rcItem = Get-Item -LiteralPath $rcDir -Force
    $rcLink = [bool]($rcItem.Attributes -band [IO.FileAttributes]::ReparsePoint)
    # Windows PowerShell 5.1: @($null).Count is 1, so test the result itself.
    $rcKids = Get-ChildItem -LiteralPath $rcDir -Force -ErrorAction SilentlyContinue
    if ($rcLink) { Write-Host "left $rcDir alone (it is a link)" }
    elseif (-not $rcKids) {
        if ($WhatIf) { Write-Host "WOULD remove empty folder $rcDir" }
        else {
            Remove-Item -LiteralPath $rcDir -Force -ErrorAction SilentlyContinue
            Write-Host "removed empty folder $rcDir"
        }
    } else { Write-Host "left $rcDir alone (it still has files)" }
}
if (-not $StartupDir) {
    $StartupDir = [Environment]::GetFolderPath('Startup')
}
$psExe = $null
if ($env:SystemRoot) { $psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }
if (-not $psExe -or -not (Test-Path -LiteralPath $psExe)) {
    $self = Get-Process -Id $PID -ErrorAction SilentlyContinue
    if ($self -and $self.Path) { $psExe = $self.Path }
}
$shell32 = $null
if ($env:SystemRoot) { $shell32 = Join-Path $env:SystemRoot 'System32\shell32.dll' }
$userProfile = $env:USERPROFILE
if (-not $userProfile) { $userProfile = $HOME }
$stateName = 'Workstation'
if ($TK.StateFolder) { $stateName = [string]$TK.StateFolder }
$localApp = $env:LOCALAPPDATA
if (-not $localApp -and $userProfile) { $localApp = Join-Path $userProfile 'AppData\Local' }
$backupRoot = $null
if ($localApp) { $backupRoot = Join-Path (Join-Path $localApp $stateName) 'backups' }
$script:WsDesktopBackupDir = $null
function Backup-HandMadeDesktopLink([string]$LnkPath, [string]$Root) {
    if (-not $script:WsDesktopBackupDir) {
        $script:WsDesktopBackupDir = Join-Path $Root ('desktop-shortcuts-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
        New-Item -ItemType Directory -Path $script:WsDesktopBackupDir -Force -ErrorAction Stop | Out-Null
    }
    $dest = Join-Path $script:WsDesktopBackupDir (Split-Path -Leaf $LnkPath)
    Copy-Item -LiteralPath $LnkPath -Destination $dest -Force -ErrorAction Stop
    $hash = (Get-FileHash -LiteralPath $LnkPath -Algorithm SHA256).Hash.ToLower()
    $line = '{0}  {1}' -f $hash, $LnkPath
    $hashesPath = Join-Path $script:WsDesktopBackupDir 'HASHES.txt'
    $prev = ''
    if (Test-Path -LiteralPath $hashesPath) { $prev = [IO.File]::ReadAllText($hashesPath) }
    if ($prev -and -not $prev.EndsWith("`n")) { $prev += "`r`n" }
    [IO.File]::WriteAllText($hashesPath, ($prev + $line + "`r`n"), (New-Object Text.UTF8Encoding $false))
    Write-Host "backed up $LnkPath -> $dest"
}
$wsh = $null
try { $wsh = New-Object -ComObject WScript.Shell } catch {
    Write-Host 'Shortcut links need Windows. Nothing was created.'
    exit 0
}
if (-not $WhatIf) {
    if (-not (Test-Path -LiteralPath $linkDir)) { New-Item -ItemType Directory -Path $linkDir -Force | Out-Null }
}
$distros = Get-WslDistroNames
$failed = 0
foreach ($sc in @($TK.Shortcuts)) {
    if (-not $sc) { continue }
    $script = Join-Path $toolkit $sc.Script
    if ((Test-ShortcutNeedsWsl $sc) -and (-not $distros -or $distros.Length -eq 0)) {
        Write-Host "skipped $($sc.Name) (no WSL distro)"
        continue
    }
    if (-not (Test-Path -LiteralPath $script)) { Write-Host "missing $script"; $failed++; continue }
    $iconLoc = Resolve-ShortcutIconLocation $sc.Icon $shell32 $userProfile
    $places = New-Object System.Collections.Generic.List[string]
    [void]$places.Add($linkDir)
    if ($writeDesktop -and $sc.Desktop -eq $true -and $DesktopDir -and ($DesktopDir.TrimEnd('\') -ine $linkDir)) {
        [void]$places.Add($DesktopDir)
    }
    foreach ($place in $places) {
        $lnk = Join-Path $place ($sc.Name + '.lnk')
        $onDesktop = ($DesktopDir -and ($place.TrimEnd('\') -ieq $DesktopDir.TrimEnd('\')))
        if ($onDesktop -and (Test-Path -LiteralPath $lnk) -and -not (Test-GeneratedDesktopLink $wsh $lnk $script)) {
            if ($WhatIf) { Write-Host "WOULD back up hand-made Desktop link $lnk then replace it" }
            elseif (-not $backupRoot) { Write-Host "could not back up $lnk (no local app data folder); left it and skipped the new link"; $failed++; continue }
            else {
                try { Backup-HandMadeDesktopLink $lnk $backupRoot }
                catch { Write-Host "could not back up $lnk ($($_.Exception.Message)); left it and skipped the new link"; $failed++; continue }
            }
        }
        if ($WhatIf) { Write-Host "WOULD shortcut $($sc.Name) -> $lnk"; continue }
        if (-not (Test-Path -LiteralPath $place)) { New-Item -ItemType Directory -Path $place -Force | Out-Null }
        $s = $wsh.CreateShortcut($lnk)
        $s.TargetPath = $psExe
        $s.Arguments = ("-NoProfile -ExecutionPolicy Bypass -File `"$script`" " + [string]$sc.Args).TrimEnd()
        $s.WorkingDirectory = Split-Path $script -Parent
        $s.WindowStyle = 1
        $s.Description = "$($sc.Name) (manual; does not start at sign-in)"
        if ($iconLoc) { $s.IconLocation = $iconLoc }
        $s.Save()
        Write-Host "shortcut $($sc.Name)"
    }
}
# Retired shortcuts: removed by exact name, and only while they still run their listed script.
foreach ($r in @($TK.RetiredShortcuts)) {
    if (-not $r) { continue }
    $lp = Join-Path $linkDir ($r.Name + '.lnk')
    if (-not (Test-Path -LiteralPath $lp)) { continue }
    $old = $wsh.CreateShortcut($lp)
    if ("$($old.TargetPath) $($old.Arguments)" -notmatch [regex]::Escape([string]$r.Script)) { Write-Host "left $lp alone (it no longer runs $($r.Script))"; continue }
    if ($WhatIf) { Write-Host "WOULD remove retired shortcut $($r.Name)"; continue }
    Remove-Item -LiteralPath $lp -Force
    Write-Host "removed retired shortcut $($r.Name)"
}
if ($StartupDir -and (Test-Path -LiteralPath $StartupDir)) {
    foreach ($r in @($TK.RetiredStartupLinks)) {
        if (-not $r) { continue }
        $lp = Join-Path $StartupDir ($r.Name + '.lnk')
        if (-not (Test-Path -LiteralPath $lp)) { continue }
        $old = $wsh.CreateShortcut($lp)
        if ("$($old.TargetPath) $($old.Arguments)" -notmatch [regex]::Escape([string]$r.Script)) { continue }
        if ($WhatIf) { Write-Host "WOULD remove Startup link $($r.Name)"; continue }
        Remove-Item -LiteralPath $lp -Force
        Write-Host "removed Startup link $($r.Name)"
    }
}
if (-not $NoPause -and -not $WhatIf) {
    Write-Host 'Press any key to close...'
    try { [void]$Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown') } catch { [void](Read-Host) }
}
if ($failed) { exit 1 }
exit 0
