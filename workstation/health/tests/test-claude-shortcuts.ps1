# Claude Code shortcuts: path building, no-WSL skip, Desktop output, and hand-made Desktop links.
# Temp folders only. Does not start Claude, Windows Terminal, or WSL.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-claude-shortcuts.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$lib = Join-Path $repo 'workstation\claude-launch\claude-launch-lib.ps1'
$maker = Join-Path $repo 'workstation\make-shortcuts.ps1'
$start = Join-Path $repo 'workstation\claude-launch\start-claude-code.ps1'
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
. $lib

Check 'win path keeps the drive and the rest' (ConvertTo-WslPath 'C:\Projects\active') '/mnt/c/Projects/active'
Check 'win path trims a trailing slash' (ConvertTo-WslPath 'C:\Projects\') '/mnt/c/Projects'
Check 'another drive' (ConvertTo-WslPath 'D:\Work') '/mnt/d/Work'
Check 'forward slashes' (ConvertTo-WslPath 'C:/Projects/active/') '/mnt/c/Projects/active'
Check 'a UNC path is not a WSL mount' ($null -eq (ConvertTo-WslPath '\\server\share')) True

$personal = Get-ClaudeShellCommand 'personal' $false
$work = Get-ClaudeShellCommand 'work' $false
Check 'personal sets CLAUDE_CONFIG_DIR' ($personal -match 'CLAUDE_CONFIG_DIR' -and $personal -match '\.claude-personal' -and $personal -match 'claude') True
Check 'work clears CLAUDE_CONFIG_DIR' ($work -match 'Remove-Item Env:CLAUDE_CONFIG_DIR' -and $work -notmatch '\.claude-personal') True
$wslP = Get-ClaudeShellCommand 'personal' $true
$wslW = Get-ClaudeShellCommand 'work' $true
Check 'wsl personal creates the config dir then runs claude' ($wslP -match 'mkdir -p "\$HOME/.claude-personal"' -and $wslP -match 'export CLAUDE_CONFIG_DIR="\$HOME/.claude-personal"' -and $wslP -match 'claude; exec bash') True
Check 'wsl work unsets CLAUDE_CONFIG_DIR then runs claude' ($wslW -match 'unset CLAUDE_CONFIG_DIR' -and $wslW -match 'claude; exec bash' -and $wslW -notmatch 'export CLAUDE_CONFIG_DIR') True

function Test-WtSemicolonsEscaped([string]$Text) { return -not [regex]::IsMatch($Text, '(?<!\\);') }
function Expand-WtSemicolon([string]$Text) { return ($Text -replace '\\;', ';') }

$plan = Get-ClaudeLaunchPlan -Account personal -ProjectsRoot 'C:\Projects'
Check 'personal title' $plan.Title 'Claude Code (Personal)'
Check 'personal plan is ready' $plan.Ok True
$wt = Format-ClaudeWindowsTerminalArgs $plan
Check 'windows terminal runs powershell -NoExit' ($wt -match '--title "Claude Code \(Personal\)"' -and $wt -match '-d "C:\\Projects"' -and $wt -match 'powershell.exe -NoExit -Command') True
Check 'personal wt has no bare semicolon' (Test-WtSemicolonsEscaped $wt) True
Check 'personal wt keeps claude after the config dir' ((Expand-WtSemicolon $wt) -match "\.claude-personal'; claude") True
Check 'personal wt leaves `$HOME for the child PowerShell' ($wt.Contains('$HOME')) True

$none = Get-ClaudeLaunchPlan -Account work -Wsl -ProjectsRoot 'C:\Projects' -WslDistros @()
Check 'no distro does not start' $none.Ok False
Check 'no distro message names wsl -l -q' ($none.Message -match 'wsl -l -q' -and $none.Message -match 'not started') True
$wslPlan = Get-ClaudeLaunchPlan -Account personal -Wsl -ProjectsRoot 'D:\Work' -WslDistros @('Ubuntu', 'Debian')
Check 'default distro is the first' $wslPlan.Distro 'Ubuntu'
Check 'wsl title' $wslPlan.Title 'Claude Code WSL (Personal)'
Check 'wsl cd path' $wslPlan.WslPath '/mnt/d/Work'
$wslArgs = Format-ClaudeWindowsTerminalArgs $wslPlan
Check 'wsl args use --cd and bash' ($wslArgs -match 'wsl.exe -d "Ubuntu" --cd "/mnt/d/Work"' -and $wslArgs -match 'bash -lc' -and $wslArgs -match 'claude\\; exec bash') True
Check 'wsl personal wt has no bare semicolon' (Test-WtSemicolonsEscaped $wslArgs) True
Check 'wsl personal full command survives' ((Expand-WtSemicolon $wslArgs).Contains('mkdir -p \"$HOME/.claude-personal\" && export CLAUDE_CONFIG_DIR=\"$HOME/.claude-personal\"; claude; exec bash')) True
Check 'wsl personal leaves literal $HOME for bash' ($wslArgs.Contains('$HOME/.claude-personal')) True
Check 'wsl personal is not this process home' ($wslArgs.Contains([string]$HOME)) False

$workPlan = Get-ClaudeLaunchPlan -Account work -ProjectsRoot 'C:\Projects'
$workWt = Format-ClaudeWindowsTerminalArgs $workPlan
Check 'work wt has no bare semicolon' (Test-WtSemicolonsEscaped $workWt) True
Check 'work wt keeps claude after the clear' ((Expand-WtSemicolon $workWt) -match 'SilentlyContinue; claude') True
$workWsl = Get-ClaudeLaunchPlan -Account work -Wsl -ProjectsRoot 'D:\Work' -WslDistros @('Ubuntu')
$workWslWt = Format-ClaudeWindowsTerminalArgs $workWsl
Check 'wsl work wt has no bare semicolon' (Test-WtSemicolonsEscaped $workWslWt) True
Check 'wsl work full command survives' ((Expand-WtSemicolon $workWslWt) -match 'unset CLAUDE_CONFIG_DIR; claude; exec bash') True
Check 'wsl work does not export the personal config dir' ($workWslWt -notmatch 'export CLAUDE_CONFIG_DIR') True

$tk = Import-PowerShellDataFile -LiteralPath (Join-Path $repo 'toolkit.psd1')
$picked = Select-ToolkitShortcuts $tk.Shortcuts @()
$pickedNames = @($picked | ForEach-Object { $_.Name })
Check 'no WSL list drops both WSL shortcuts' (@($pickedNames | Where-Object { $_ -like 'Claude Code WSL*' }).Count) 0
Check 'no WSL list still keeps the Windows shortcuts' (@($pickedNames | Where-Object { $_ -eq 'Claude Code (Personal)' -or $_ -eq 'Claude Code (Work)' }).Count) 2
$picked = Select-ToolkitShortcuts $tk.Shortcuts @('Ubuntu')
Check 'a distro keeps all four Claude shortcuts' (@($picked | Where-Object { $_.Name -like 'Claude Code*' }).Count) 4
foreach ($name in @('Claude Code (Personal)', 'Claude Code (Work)', 'Claude Code WSL (Personal)', 'Claude Code WSL (Work)')) {
    $row = @($tk.Shortcuts | Where-Object { $_.Name -eq $name })
    Check "one $name" $row.Count 1
    Check "$name is a desktop link" ($row[0].Desktop -eq $true) True
    Check "$name icon is claude.exe" $row[0].Icon '$HOME\.local\bin\claude.exe'
    Check "$name script exists" (Test-Path -LiteralPath (Join-Path $repo ('workstation\' + $row[0].Script))) True
}
Check 'personal args' (@($tk.Shortcuts | Where-Object { $_.Name -eq 'Claude Code (Personal)' }).Args) '-Account personal'
Check 'work args' (@($tk.Shortcuts | Where-Object { $_.Name -eq 'Claude Code (Work)' }).Args) '-Account work'
Check 'wsl personal args' (@($tk.Shortcuts | Where-Object { $_.Name -eq 'Claude Code WSL (Personal)' }).Args) '-Account personal -Wsl'
Check 'launcher schedules nothing' ((Get-Content -LiteralPath $start -Raw) -match 'Register-ScheduledTask|schtasks|New-ScheduledTask') False

$tmp = Join-Path ([IO.Path]::GetTempPath()) ('claude-sc-' + [guid]::NewGuid().ToString('N'))
$saved = @{
    USERPROFILE = $env:USERPROFILE
    LOCALAPPDATA = $env:LOCALAPPDATA
    WORKSTATION_WSL_DISTROS = $env:WORKSTATION_WSL_DISTROS
}
try {
    $home_ = Join-Path $tmp 'home'
    $local = Join-Path $home_ 'AppData\Local'
    $projects = Join-Path $home_ 'Projects'
    New-Item -ItemType Directory -Path $local, $projects -Force | Out-Null
    $env:USERPROFILE = $home_
    $env:LOCALAPPDATA = $local
    $env:WORKSTATION_WSL_DISTROS = ''
    New-Item -ItemType Directory -Path (Join-Path $local 'Workstation') -Force | Out-Null
    [IO.File]::WriteAllText((Join-Path (Join-Path $local 'Workstation') 'workstation.json'), ((@{ projectsRoot = $projects } | ConvertTo-Json) + "`n"))
    Check 'projects root comes from workstation.json' (Get-WorkstationProjectsRoot -PackageDir $repo) $projects

    $shell32 = $null
    if ($env:SystemRoot) { $shell32 = Join-Path $env:SystemRoot 'System32\shell32.dll' }
    Check 'a number icon stays a shell32 index' (Resolve-ShortcutIconLocation 23 $shell32 $home_) $(if ($shell32) { "$shell32,23" } else { $null })
    $missing = Resolve-ShortcutIconLocation '$HOME\.local\bin\claude.exe' $shell32 $home_
    Check 'a missing file icon falls back to shell32,13' $missing $(if ($shell32) { "$shell32,13" } else { $null })
    $exe = Join-Path $home_ '.local\bin\claude.exe'
    New-Item -ItemType Directory -Path (Split-Path $exe) -Force | Out-Null
    [IO.File]::WriteAllText($exe, '')
    $iconGot = (Resolve-ShortcutIconLocation '$HOME\.local\bin\claude.exe' $shell32 $home_) -replace '\\', '/'
    Check 'a file icon uses that file' $iconGot (($exe -replace '\\', '/') + ',0')

    $shell = @(Get-Command pwsh, powershell -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $shell) { 'FAIL powershell not found'; $fail++ }
    else {
        $linkDir = Join-Path $tmp 'links'
        $desk = Join-Path $tmp 'Desktop'
        New-Item -ItemType Directory -Path $desk -Force | Out-Null
        $hand = Join-Path $desk 'Claude Code (Personal).lnk'
        [IO.File]::WriteAllText($hand, 'hand-made')
        $handHash = (Get-FileHash -LiteralPath $hand -Algorithm SHA256).Hash
        & $shell -NoProfile -ExecutionPolicy Bypass -File $maker -LinkDir $linkDir -DesktopDir $desk -NoPause -WhatIf | Out-Null
        Check 'WhatIf exits 0' $LASTEXITCODE 0
        Check 'WhatIf does not change the hand-made link' (Get-FileHash -LiteralPath $hand -Algorithm SHA256).Hash $handHash
        $backupRoot = Join-Path $local 'Workstation\backups'
        Check 'WhatIf writes no backup' (Test-Path -LiteralPath $backupRoot) False

        $wsh = $null
        try { $wsh = New-Object -ComObject WScript.Shell } catch { }
        if (-not $wsh) { 'SKIP desktop .lnk files (Windows only)' }
        else {
            & $shell -NoProfile -ExecutionPolicy Bypass -File $maker -LinkDir $linkDir -DesktopDir $desk -NoPause | Out-Null
            Check 'maker exits 0' $LASTEXITCODE 0
            Check 'desktop personal link written' (Test-Path -LiteralPath (Join-Path $desk 'Claude Code (Personal).lnk')) True
            Check 'desktop work link written' (Test-Path -LiteralPath (Join-Path $desk 'Claude Code (Work).lnk')) True
            Check 'no WSL desktop link' (Test-Path -LiteralPath (Join-Path $desk 'Claude Code WSL (Personal).lnk')) False
            Check 'shortcuts folder has the personal link too' (Test-Path -LiteralPath (Join-Path $linkDir 'Claude Code (Personal).lnk')) True
            $made = $wsh.CreateShortcut((Join-Path $desk 'Claude Code (Personal).lnk'))
            Check 'desktop link runs the launcher' ($made.Arguments -match 'start-claude-code\.ps1' -and $made.Arguments -match '-Account personal' -and $made.Arguments -notmatch '-Wsl') True
            Check 'desktop link icon is claude.exe' ($made.IconLocation -like ($exe + '*')) True
            $backups = @(Get-ChildItem -LiteralPath $backupRoot -Directory -ErrorAction SilentlyContinue)
            Check 'hand-made link was backed up once' $backups.Count 1
            $hashFile = Join-Path $backups[0].FullName 'HASHES.txt'
            Check 'backup hash file names the old link' ((Test-Path -LiteralPath $hashFile) -and ((Get-Content -LiteralPath $hashFile -Raw) -match [regex]::Escape($hand))) True
            & $shell -NoProfile -ExecutionPolicy Bypass -File $maker -LinkDir $linkDir -DesktopDir $desk -NoPause | Out-Null
            $backups2 = @(Get-ChildItem -LiteralPath $backupRoot -Directory -ErrorAction SilentlyContinue)
            Check 'second run does not back up the generated link' $backups2.Count 1
            Check 'second run keeps one personal desktop link' @(Get-ChildItem -LiteralPath $desk -Filter 'Claude Code (Personal).lnk').Count 1

            $env:WORKSTATION_WSL_DISTROS = 'Ubuntu'
            & $shell -NoProfile -ExecutionPolicy Bypass -File $maker -LinkDir $linkDir -DesktopDir $desk -NoPause | Out-Null
            Check 'WSL desktop link when a distro is listed' (Test-Path -LiteralPath (Join-Path $desk 'Claude Code WSL (Work).lnk')) True
            $wslLnk = $wsh.CreateShortcut((Join-Path $desk 'Claude Code WSL (Work).lnk'))
            Check 'WSL link passes -Wsl' ($wslLnk.Arguments -match '-Account work -Wsl') True
        }
    }

    # preflight and install -WhatIf report the hand-made name and change nothing.
    $user = Join-Path $tmp 'user'
    $userDesk = Join-Path $user 'Desktop'
    $userProjects = Join-Path $user 'Projects'
    New-Item -ItemType Directory -Path $userDesk, $userProjects -Force | Out-Null
    $fake = Join-Path $userDesk 'Claude Code (Work).lnk'
    [IO.File]::WriteAllText($fake, 'hand-made-work')
    $fakeHash = (Get-FileHash -LiteralPath $fake -Algorithm SHA256).Hash
    $pre = & (Join-Path $repo 'preflight.ps1') -UserHome $user -ProjectsRoot $userProjects -ReportDir $tmp -PassThru
    $replace = @($pre.Findings | Where-Object { $_.Detail -match '^replace:' -and $_.Item -eq $fake })
    Check 'preflight reports the hand-made desktop link as replace' $replace.Count 1
    $out = & $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'install.ps1') -WhatIf -UserHome $user -ProjectsRoot $userProjects -NoPopup 2>&1 | Out-String
    Check 'install WhatIf exits 0' $LASTEXITCODE 0
    Check 'install WhatIf reports replace' ($out -match 'replace' -and $out -match [regex]::Escape($fake)) True
    Check 'install WhatIf leaves the hand-made link' (Get-FileHash -LiteralPath $fake -Algorithm SHA256).Hash $fakeHash
    Check 'install WhatIf writes no desktop-shortcut backup' (@(Get-ChildItem -LiteralPath (Join-Path $user 'AppData\Local\Workstation\backups') -ErrorAction SilentlyContinue).Count) 0
} finally {
    if ($null -eq $saved.USERPROFILE) { Remove-Item Env:USERPROFILE -ErrorAction SilentlyContinue } else { $env:USERPROFILE = $saved.USERPROFILE }
    if ($null -eq $saved.LOCALAPPDATA) { Remove-Item Env:LOCALAPPDATA -ErrorAction SilentlyContinue } else { $env:LOCALAPPDATA = $saved.LOCALAPPDATA }
    if ($null -eq $saved.WORKSTATION_WSL_DISTROS) { Remove-Item Env:WORKSTATION_WSL_DISTROS -ErrorAction SilentlyContinue } else { $env:WORKSTATION_WSL_DISTROS = $saved.WORKSTATION_WSL_DISTROS }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
