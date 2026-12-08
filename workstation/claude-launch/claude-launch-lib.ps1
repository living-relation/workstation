# Path and launch plan for the Claude Code shortcuts. Dot-sourced. Does not start a process.
# ASCII only. Windows PowerShell 5.1 and PowerShell 7.
# No Startup item, no Run key, no scheduled task.

function ConvertTo-WslPath([string]$WindowsPath) {
    if (-not $WindowsPath) { return $null }
    $p = $WindowsPath.Trim().TrimEnd('\', '/')
    if ($p -match '^([A-Za-z]):[\\/](.*)$') {
        $drive = $Matches[1].ToLower()
        $rest = ($Matches[2] -replace '\\', '/').Trim('/')
        if ($rest) { return "/mnt/$drive/$rest" }
        return "/mnt/$drive"
    }
    if ($p -match '^([A-Za-z]):$') { return ('/mnt/' + $Matches[1].ToLower()) }
    return $null
}

# A string must not be piped (PowerShell would walk its characters). Always return a real array.
function ConvertTo-NameList($Value) {
    $out = New-Object System.Collections.Generic.List[string]
    if ($null -eq $Value) { return ,$out.ToArray() }
    $items = @()
    if ($Value -is [string]) { $items = @($Value) }
    else { $items = @($Value) }
    foreach ($item in $items) {
        if ($null -eq $item) { continue }
        $text = "$item".Trim()
        if ($text) { [void]$out.Add($text) }
    }
    return ,$out.ToArray()
}

function Get-WorkstationProjectsRoot {
    param([string]$PackageDir)
    $stateName = 'Workstation'
    $configName = 'workstation.json'
    if ($PackageDir) {
        $tkFile = Join-Path $PackageDir 'toolkit.psd1'
        if (Test-Path -LiteralPath $tkFile) {
            try {
                $tk = Import-PowerShellDataFile -LiteralPath $tkFile
                if ($tk.StateFolder) { $stateName = [string]$tk.StateFolder }
                if ($tk.ConfigFile) { $configName = [string]$tk.ConfigFile }
            } catch { }
        }
    }
    $local = $env:LOCALAPPDATA
    if (-not $local) {
        $homeDir = $env:USERPROFILE
        if (-not $homeDir) { $homeDir = $HOME }
        if ($homeDir) { $local = Join-Path $homeDir 'AppData\Local' }
    }
    $root = $null
    if ($local) {
        $cfg = Join-Path (Join-Path $local $stateName) $configName
        if (Test-Path -LiteralPath $cfg) {
            try { $root = [string](Get-Content -LiteralPath $cfg -Raw | ConvertFrom-Json).projectsRoot } catch { }
        }
    }
    if ($root) { $root = $root.Trim().TrimEnd('\', '/') }
    if ($root -and (Test-Path -LiteralPath $root)) { return $root }
    # Same fallback as paths.ps1: <Projects>\active\<repo> -> <Projects>, else the clone's parent.
    if (-not $PackageDir) { return $null }
    $up = Split-Path -Parent $PackageDir
    if ($up -and ((Split-Path -Leaf $up) -ieq 'active')) {
        $grand = Split-Path -Parent $up
        if ($grand) { return $grand.TrimEnd('\', '/') }
    }
    if ($up) { return $up.TrimEnd('\', '/') }
    return $null
}

function Read-WslQuietList([string]$Exe, [Text.Encoding]$Encoding) {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = '-l -q'
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    $psi.StandardOutputEncoding = $Encoding
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    $text = $proc.StandardOutput.ReadToEnd()
    if (-not $proc.WaitForExit(8000)) {
        try { $proc.Kill() } catch { }
        return ''
    }
    if ($null -eq $text) { return '' }
    return ($text -replace [char]0, '')
}

function ConvertTo-WslDistroNames([string]$Text) {
    $names = New-Object System.Collections.Generic.List[string]
    if (-not $Text) { return ,$names.ToArray() }
    foreach ($line in ($Text -split "`r?`n")) {
        $n = $line.Trim()
        $n = $n -replace '\s*\(Default\)\s*$', ''
        $n = $n.Trim()
        # wsl -l -q prints an error sentence when nothing is installed. Keep names only.
        if ($n -match '^[A-Za-z0-9][A-Za-z0-9._ -]*$') { [void]$names.Add($n) }
    }
    return ,$names.ToArray()
}

# Distro names from `wsl -l -q` (the default is first). Empty when wsl is missing or lists none.
# WORKSTATION_WSL_DISTROS, when set, is the list (one name per line, or empty) and wsl is not run.
function Get-WslDistroNames {
    if (Test-Path Env:WORKSTATION_WSL_DISTROS) {
        $fromEnv = ConvertTo-NameList ($env:WORKSTATION_WSL_DISTROS -split "`r?`n")
        return ,$fromEnv
    }
    $exe = $null
    foreach ($n in @('wsl.exe', 'wsl')) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source) { $exe = $c.Source; break }
    }
    if (-not $exe) { return ,@() }
    $text = ''
    try { $text = Read-WslQuietList $exe ([Text.Encoding]::Unicode) } catch { $text = '' }
    $names = ConvertTo-WslDistroNames $text
    if (@($names).Count -eq 0) {
        try { $text = Read-WslQuietList $exe ([Text.Encoding]::UTF8) } catch { $text = '' }
        $names = ConvertTo-WslDistroNames $text
    }
    return ,$names
}

function Test-ShortcutNeedsWsl($Shortcut) {
    if (-not $Shortcut) { return $false }
    return [bool]([string]$Shortcut.Args -match '(?i)(^|\s)-Wsl(\s|$)')
}

function Select-ToolkitShortcuts($Shortcuts, $WslDistros) {
    $have = ConvertTo-NameList $WslDistros
    $out = New-Object System.Collections.Generic.List[object]
    foreach ($sc in @($Shortcuts)) {
        if (-not $sc) { continue }
        # Do not wrap $have in @(): an empty array on the pipeline becomes one $null.
        if ((Test-ShortcutNeedsWsl $sc) -and (-not $have -or $have.Length -eq 0)) { continue }
        [void]$out.Add($sc)
    }
    return ,$out.ToArray()
}

function Resolve-ShortcutIconLocation($Icon, [string]$Shell32, [string]$UserProfile) {
    if (-not $UserProfile) {
        $UserProfile = $env:USERPROFILE
        if (-not $UserProfile) { $UserProfile = $HOME }
    }
    $fallback = $null
    if ($Shell32) { $fallback = "$Shell32,13" }
    if ($null -eq $Icon -or "$Icon" -eq '') { return $fallback }
    $text = "$Icon".Trim()
    if ($text -match '^\d+$') {
        if ($Shell32) { return "$Shell32,$text" }
        return $null
    }
    $path = $text.Replace('${HOME}', [string]$UserProfile).Replace('$HOME', [string]$UserProfile)
    if ($path -eq '~') { $path = $UserProfile }
    elseif ($path.StartsWith('~\') -or $path.StartsWith('~/')) { $path = Join-Path $UserProfile $path.Substring(2) }
    $path = [Environment]::ExpandEnvironmentVariables($path)
    if ($path -and (Test-Path -LiteralPath $path -PathType Leaf)) { return ($path + ',0') }
    return $fallback
}

function Get-ClaudeShellCommand([string]$Account, [bool]$Wsl) {
    # Single-quoted on purpose. $HOME here is for bash (the WSL home, ~/.claude-personal), not this process.
    # Do not move these strings into double quotes: PowerShell would expand $HOME before WSL sees it.
    if ($Wsl) {
        if ($Account -eq 'personal') {
            return 'mkdir -p "$HOME/.claude-personal" && export CLAUDE_CONFIG_DIR="$HOME/.claude-personal"; claude; exec bash'
        }
        return 'unset CLAUDE_CONFIG_DIR; claude; exec bash'
    }
    if ($Account -eq 'personal') {
        return '$env:CLAUDE_CONFIG_DIR = Join-Path $HOME ''.claude-personal''; claude'
    }
    return 'Remove-Item Env:CLAUDE_CONFIG_DIR -ErrorAction SilentlyContinue; claude'
}

function Get-ClaudeLaunchPlan {
    param(
        [Parameter(Mandatory = $true)][ValidateSet('personal', 'work')][string]$Account,
        [switch]$Wsl,
        [string]$ProjectsRoot,
        $WslDistros
    )
    $label = if ($Account -eq 'personal') { 'Personal' } else { 'Work' }
    $title = if ($Wsl) { "Claude Code WSL ($label)" } else { "Claude Code ($label)" }
    $plan = [pscustomobject]@{
        Account       = $Account
        Wsl           = [bool]$Wsl
        Title         = $title
        ProjectsRoot  = $ProjectsRoot
        WslPath       = $null
        Distro        = $null
        ShellCommand  = (Get-ClaudeShellCommand $Account ([bool]$Wsl))
        Ok            = $false
        Message       = $null
    }
    if (-not $ProjectsRoot) {
        $plan.Message = 'No projects root. install.ps1 writes projectsRoot in %LOCALAPPDATA%\Workstation\workstation.json.'
        return $plan
    }
    if ($Wsl) {
        $names = ConvertTo-NameList $WslDistros
        if (-not $names -or $names.Length -eq 0) {
            $plan.Message = 'No WSL distro is installed (wsl -l -q listed none). Claude Code was not started.'
            return $plan
        }
        $plan.Distro = [string]$names[0]
        $plan.WslPath = ConvertTo-WslPath $ProjectsRoot
        if (-not $plan.WslPath) {
            $plan.Message = "Could not turn the projects root into a WSL path: $ProjectsRoot"
            return $plan
        }
    }
    $plan.Ok = $true
    return $plan
}

function Format-ClaudeWindowsTerminalArgs($Plan) {
    $title = ([string]$Plan.Title) -replace '"', ''
    if ($Plan.Wsl) {
        # Keep $HOME literal (single-quoted -f). Bash expands it to the WSL home.
        $bash = ([string]$Plan.ShellCommand) -replace '"', '\"'
        $distro = ([string]$Plan.Distro) -replace '"', ''
        $path = ([string]$Plan.WslPath) -replace '"', ''
        $line = '--title "{0}" wsl.exe -d "{1}" --cd "{2}" -- bash -lc "{3}"' -f $title, $distro, $path, $bash
    } else {
        $root = ([string]$Plan.ProjectsRoot) -replace '"', ''
        $cmd = [string]$Plan.ShellCommand
        $line = '--title "{0}" -d "{1}" powershell.exe -NoExit -Command "{2}"' -f $title, $root, $cmd
    }
    # Windows Terminal splits on ';' even inside quotes, and drops the rest. Its escape is '\;'.
    return ([regex]::Replace([string]$line, '(?<!\\);', '\;'))
}

function Find-WindowsTerminal {
    foreach ($n in @('wt.exe', 'wt')) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source -and (Test-Path -LiteralPath $c.Source)) { return $c.Source }
    }
    if ($env:LOCALAPPDATA) {
        $candidate = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\wt.exe'
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    return $null
}

# True when the .lnk already runs this toolkit script. No Shell object: not generated (caller treats it as hand-made).
function Test-GeneratedDesktopLink($Shell, [string]$LnkPath, [string]$ScriptPath) {
    if (-not $Shell -or -not $LnkPath -or -not (Test-Path -LiteralPath $LnkPath)) { return $false }
    try {
        $s = $Shell.CreateShortcut($LnkPath)
        $blob = "$($s.TargetPath) $($s.Arguments)"
        if ($ScriptPath -and ($blob -match [regex]::Escape($ScriptPath))) { return $true }
    } catch { }
    return $false
}

function Get-HandMadeDesktopLinks {
    param(
        [string]$DesktopDir,
        $Shortcuts,
        [string]$ToolkitDir
    )
    $hits = New-Object System.Collections.Generic.List[string]
    if (-not $DesktopDir -or -not (Test-Path -LiteralPath $DesktopDir)) { return ,$hits.ToArray() }
    $wsh = $null
    try { $wsh = New-Object -ComObject WScript.Shell } catch { }
    foreach ($sc in @($Shortcuts)) {
        if (-not $sc -or $sc.Desktop -ne $true) { continue }
        $lp = Join-Path $DesktopDir ($sc.Name + '.lnk')
        if (-not (Test-Path -LiteralPath $lp -PathType Leaf)) { continue }
        $script = Join-Path $ToolkitDir ([string]$sc.Script)
        if (Test-GeneratedDesktopLink -Shell $wsh -LnkPath $lp -ScriptPath $script) { continue }
        [void]$hits.Add($lp)
    }
    return ,$hits.ToArray()
}
