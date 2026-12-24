# Read-only drift checks for this PC (plugin versions, doubled hooks, broken links, git in OneDrive, Claude versions, skill names,
# state git hooks taken over in project repos).
# Dot-sourced by drift-check.ps1 (runner), health\workstation-common.ps1 and the tests. Decision D-2026-12-03-drift-checks.
# Every Test-Drift* function only reads; none fixes, deletes or changes anything. Each returns findings:
#   [pscustomobject]@{ Check = <id>; Level = 'WARN' | 'INFO'; Message = <text> }
# WARN = drift to look at; INFO = could not check or nothing to compare. Windows PowerShell 5.1 and PS 7, ASCII only.

# Check ids and their health-check labels, in run order.
$DriftChecks = @(
    @{ Id = 'plugins';  Label = 'plugin versions per Claude config folder' },
    @{ Id = 'hooks';    Label = 'hooks wired twice' },
    @{ Id = 'links';    Label = 'junctions and symlinks' },
    @{ Id = 'onedrive'; Label = 'git repos inside OneDrive' },
    @{ Id = 'claude';   Label = 'terminal vs Claude Desktop Claude Code version' },
    @{ Id = 'skills';   Label = 'plain skills and skillOverrides' },
    @{ Id = 'hookspath'; Label = 'state git hooks taken over in project repos' }
)

function New-DriftFinding([string]$Check, [string]$Level, [string]$Message) {
    return [pscustomobject]@{ Check = $Check; Level = $Level; Message = $Message }
}

function Get-DriftHome {
    if ($env:USERPROFILE) { return $env:USERPROFILE.TrimEnd('\', '/') }
    return ([string]$HOME).TrimEnd('\', '/')
}

function Read-DriftJson([string]$Path) {
    if (-not $Path -or -not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    try { return ([IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8) | ConvertFrom-Json) } catch { return $null }
}

# Every Claude Code config folder on this PC: CLAUDE_CONFIG_DIR, <home>\.claude, and any <home>\.claude-* folder that
# has plugins\installed_plugins.json. Existing folders only, no duplicates.
function Get-DriftConfigDirs([string]$UserHome) {
    if (-not $UserHome) { $UserHome = Get-DriftHome }
    $found = New-Object System.Collections.Generic.List[string]
    $seen = @{}
    $add = {
        param([string]$d)
        if (-not $d -or -not (Test-Path -LiteralPath $d -PathType Container)) { return }
        $key = ([IO.Path]::GetFullPath($d)).TrimEnd('\', '/').ToLowerInvariant()
        if ($seen.ContainsKey($key)) { return }
        $seen[$key] = $true
        [void]$found.Add(([IO.Path]::GetFullPath($d)).TrimEnd('\', '/'))
    }
    if ("$env:CLAUDE_CONFIG_DIR".Trim()) { & $add ("$env:CLAUDE_CONFIG_DIR".Trim()) }
    & $add (Join-Path $UserHome '.claude')
    foreach ($d in @(Get-ChildItem -LiteralPath $UserHome -Directory -Force -Filter '.claude-*' -ErrorAction SilentlyContinue)) {
        if (Test-Path -LiteralPath (Join-Path (Join-Path $d.FullName 'plugins') 'installed_plugins.json') -PathType Leaf) { & $add $d.FullName }
    }
    return @($found)
}

function Get-DriftConfigLabel([string]$ConfigDir) { return (Split-Path -Leaf $ConfigDir) }

# Plugin entries of one config folder: key (name@marketplace) -> list of entries. Marketplaces synced and builtin are skipped.
function Get-DriftInstalledPlugins([string]$ConfigDir) {
    $out = @{}
    $j = Read-DriftJson (Join-Path (Join-Path $ConfigDir 'plugins') 'installed_plugins.json')
    if (-not $j -or -not $j.PSObject.Properties['plugins'] -or -not $j.plugins) { return $out }
    foreach ($p in $j.plugins.PSObject.Properties) {
        $at = $p.Name.LastIndexOf('@')
        $market = ''
        if ($at -ge 0) { $market = $p.Name.Substring($at + 1) }
        if ($market -eq 'synced' -or $market -eq 'builtin') { continue }
        $out[$p.Name] = @($p.Value)
    }
    return $out
}

function Format-DriftPluginEntry($Entry) {
    $v = ''; $sha = ''
    if ($Entry.PSObject.Properties['version'] -and $Entry.version) { $v = [string]$Entry.version }
    if ($Entry.PSObject.Properties['gitCommitSha'] -and $Entry.gitCommitSha) { $sha = ([string]$Entry.gitCommitSha); if ($sha.Length -gt 7) { $sha = $sha.Substring(0, 7) } }
    if (-not $v) { $v = 'unknown' }
    if ($sha) { return "$v ($sha)" }
    return $v
}

# 1. A plugin installed in more than one config folder with different versions or commit SHAs.
function Test-DriftPluginVersions([string[]]$ConfigDirs) {
    $findings = New-Object System.Collections.Generic.List[object]
    $byKey = @{}
    foreach ($cfg in @($ConfigDirs)) {
        $plugins = Get-DriftInstalledPlugins $cfg
        foreach ($key in $plugins.Keys) {
            $entries = @($plugins[$key])
            $user = @($entries | Where-Object { $_.PSObject.Properties['scope'] -and $_.scope -eq 'user' })
            if ($user.Count) { $entries = $user }
            $forms = @($entries | ForEach-Object { Format-DriftPluginEntry $_ } | Sort-Object -Unique)
            if (-not $byKey.ContainsKey($key)) { $byKey[$key] = New-Object System.Collections.Generic.List[object] }
            [void]$byKey[$key].Add([pscustomobject]@{ Config = (Get-DriftConfigLabel $cfg); Forms = ($forms -join ' + ') })
        }
    }
    foreach ($key in @($byKey.Keys | Sort-Object)) {
        $rows = $byKey[$key].ToArray()
        if ($rows.Count -lt 2) { continue }
        if (@($rows | ForEach-Object { $_.Forms } | Sort-Object -Unique).Count -le 1) { continue }
        $detail = (@($rows | ForEach-Object { "$($_.Config) $($_.Forms)" }) -join ', ')
        [void]$findings.Add((New-DriftFinding 'plugins' 'WARN' "plugin $key differs between Claude config folders: $detail"))
    }
    return $findings.ToArray()
}

# Script file names in a hook command line, without the run-ps.sh launcher.
function Get-DriftHookScripts([string]$Command) {
    $names = New-Object System.Collections.Generic.List[string]
    if (-not $Command) { return @() }
    foreach ($m in [regex]::Matches($Command, '([^\s"''\\/]+\.(?:ps1|sh|py|cmd|bat|js|mjs))(?=["''\s]|$)', 'IgnoreCase')) {
        $n = $m.Groups[1].Value
        if ($n -ieq 'run-ps.sh') { continue }
        [void]$names.Add($n.ToLowerInvariant())
    }
    return @($names)
}

# Hook commands of a hooks object ({ Event = [ { matcher, hooks = [ { command } ] } ] }) as event/command rows.
function Get-DriftHookCommands($Hooks) {
    $rows = New-Object System.Collections.Generic.List[object]
    if (-not $Hooks) { return @() }
    foreach ($ev in $Hooks.PSObject.Properties) {
        foreach ($group in @($ev.Value)) {
            if (-not $group) { continue }
            $inner = @()
            if ($group.PSObject.Properties['hooks']) { $inner = @($group.hooks) } else { $inner = @($group) }
            foreach ($h in $inner) {
                if ($h -and $h.PSObject.Properties['command'] -and $h.command) {
                    [void]$rows.Add([pscustomobject]@{ Event = $ev.Name; Command = [string]$h.command })
                }
            }
        }
    }
    return $rows.ToArray()
}

# 2. A hook script wired by hand in settings.json and by an enabled plugin, or the same command twice for one event.
function Test-DriftDuplicateHooks([string[]]$ConfigDirs) {
    $findings = New-Object System.Collections.Generic.List[object]
    foreach ($cfg in @($ConfigDirs)) {
        $label = Get-DriftConfigLabel $cfg
        $settings = Read-DriftJson (Join-Path $cfg 'settings.json')
        if (-not $settings) { continue }
        $hand = @()
        if ($settings.PSObject.Properties['hooks']) { $hand = @(Get-DriftHookCommands $settings.hooks) }
        # Same command twice for one event.
        $seenCmd = @{}
        foreach ($h in $hand) {
            $norm = (($h.Command -replace '\s+', ' ').Trim())
            $k = $h.Event + '|' + $norm.ToLowerInvariant()
            if ($seenCmd.ContainsKey($k)) {
                if ($seenCmd[$k] -eq 1) {
                    $short = $norm; if ($short.Length -gt 90) { $short = $short.Substring(0, 87) + '...' }
                    [void]$findings.Add((New-DriftFinding 'hooks' 'WARN' "$label settings.json wires the same $($h.Event) command more than once: $short"))
                }
                $seenCmd[$k]++
            } else { $seenCmd[$k] = 1 }
        }
        if (-not $hand.Count) { continue }
        # Hand-wired script names -> events.
        $handScripts = @{}
        foreach ($h in $hand) {
            foreach ($s in @(Get-DriftHookScripts $h.Command)) {
                if (-not $handScripts.ContainsKey($s)) { $handScripts[$s] = New-Object System.Collections.Generic.List[string] }
                if (-not $handScripts[$s].Contains($h.Event)) { [void]$handScripts[$s].Add($h.Event) }
            }
        }
        if (-not $handScripts.Count) { continue }
        $enabled = @{}
        if ($settings.PSObject.Properties['enabledPlugins'] -and $settings.enabledPlugins) {
            foreach ($e in $settings.enabledPlugins.PSObject.Properties) { if ($e.Value -eq $true) { $enabled[$e.Name] = $true } }
        }
        $plugins = Get-DriftInstalledPlugins $cfg
        foreach ($key in @($plugins.Keys | Sort-Object)) {
            if (-not $enabled.ContainsKey($key)) { continue }
            $entry = @($plugins[$key])[0]
            if (-not $entry -or -not $entry.PSObject.Properties['installPath'] -or -not $entry.installPath) { continue }
            $hj = Read-DriftJson (Join-Path (Join-Path ([string]$entry.installPath) 'hooks') 'hooks.json')
            if (-not $hj) { continue }
            $hooksObj = $hj
            if ($hj.PSObject.Properties['hooks']) { $hooksObj = $hj.hooks }
            $pluginScripts = @{}
            foreach ($h in @(Get-DriftHookCommands $hooksObj)) {
                foreach ($s in @(Get-DriftHookScripts $h.Command)) {
                    if (-not $pluginScripts.ContainsKey($s)) { $pluginScripts[$s] = New-Object System.Collections.Generic.List[string] }
                    if (-not $pluginScripts[$s].Contains($h.Event)) { [void]$pluginScripts[$s].Add($h.Event) }
                }
            }
            foreach ($s in @($handScripts.Keys | Sort-Object)) {
                if (-not $pluginScripts.ContainsKey($s)) { continue }
                [void]$findings.Add((New-DriftFinding 'hooks' 'WARN' ("hook $s is wired by hand in $label settings.json (" + ($handScripts[$s] -join ', ') + ") and by plugin $key (" + ($pluginScripts[$s] -join ', ') + ')')))
            }
        }
    }
    return $findings.ToArray()
}

# A junction or symlink whose target does not exist: returns the target text, else $null. $Item is a FileSystemInfo.
function Get-DriftLinkProblem($Item) {
    if (-not $Item) { return $null }
    if (-not ($Item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $null }
    $lt = "$($Item.LinkType)"
    if ($lt -ne 'Junction' -and $lt -ne 'SymbolicLink') { return $null }
    $t = @($Item.Target) | Select-Object -First 1
    if (-not $t) { return $null }
    $t = [string]$t
    if ($t.StartsWith('\??\')) { $t = $t.Substring(4) }
    if (-not [IO.Path]::IsPathRooted($t)) { $t = Join-Path (Split-Path -Parent $Item.FullName) $t }
    if (Test-Path -LiteralPath $t) { return $null }
    return $t
}

# 3. Broken junctions/symlinks in a bounded set of places.
function Test-DriftBrokenLinks([string[]]$ConfigDirs, [string]$UserHome, [string]$ProjectsRoot) {
    if (-not $UserHome) { $UserHome = Get-DriftHome }
    $findings = New-Object System.Collections.Generic.List[object]
    $items = New-Object System.Collections.Generic.List[object]
    foreach ($cfg in @($ConfigDirs)) {
        $proj = Join-Path $cfg 'projects'
        foreach ($d in @(Get-ChildItem -LiteralPath $proj -Directory -Force -ErrorAction SilentlyContinue)) {
            foreach ($m in @(Get-ChildItem -LiteralPath $d.FullName -Force -Filter 'memory' -ErrorAction SilentlyContinue)) { [void]$items.Add($m) }
        }
    }
    foreach ($i in @(Get-ChildItem -LiteralPath $UserHome -Force -Filter '.desktop-commander-device*' -ErrorAction SilentlyContinue)) { [void]$items.Add($i) }
    if ($ProjectsRoot -and (Test-Path -LiteralPath $ProjectsRoot -PathType Container)) {
        foreach ($i in @(Get-ChildItem -LiteralPath $ProjectsRoot -Force -ErrorAction SilentlyContinue)) { [void]$items.Add($i) }
        $active = Join-Path $ProjectsRoot 'active'
        foreach ($i in @(Get-ChildItem -LiteralPath $active -Force -ErrorAction SilentlyContinue)) { [void]$items.Add($i) }
    }
    $seen = @{}
    foreach ($i in $items) {
        $k = $i.FullName.ToLowerInvariant()
        if ($seen.ContainsKey($k)) { continue }
        $seen[$k] = $true
        $bad = Get-DriftLinkProblem $i
        if ($bad) { [void]$findings.Add((New-DriftFinding 'links' 'WARN' "broken link $($i.FullName) -> $bad (target missing)")) }
    }
    return $findings.ToArray()
}

# OneDrive folders from OneDrive, OneDriveConsumer and OneDriveCommercial (existing, no duplicates).
function Get-DriftOneDriveRoots {
    $roots = New-Object System.Collections.Generic.List[string]
    $seen = @{}
    foreach ($v in @($env:OneDrive, $env:OneDriveConsumer, $env:OneDriveCommercial)) {
        if (-not $v -or -not (Test-Path -LiteralPath $v -PathType Container)) { continue }
        $k = $v.TrimEnd('\', '/').ToLowerInvariant()
        if ($seen.ContainsKey($k)) { continue }
        $seen[$k] = $true
        [void]$roots.Add($v.TrimEnd('\', '/'))
    }
    return @($roots)
}

# 4. A .git folder under a OneDrive root. Folders only (never reads file contents, so nothing is downloaded), links
# are not followed, depth and folder count are capped, and a repo is not searched further.
function Test-DriftGitInOneDrive([string[]]$Roots, [int]$MaxDepth = 4, [int]$MaxFolders = 20000) {
    $findings = New-Object System.Collections.Generic.List[object]
    $count = 0
    foreach ($root in @($Roots)) {
        if (-not $root -or -not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        $stack = New-Object System.Collections.Generic.Stack[object]
        $stack.Push(@($root, 0))
        while ($stack.Count -gt 0) {
            $cur = $stack.Pop()
            $dir = [string]$cur[0]; $depth = [int]$cur[1]
            $subs = @()
            try { $subs = @([IO.Directory]::GetDirectories($dir)) } catch { continue }
            $hasGit = $false
            foreach ($s in $subs) { if ((Split-Path -Leaf $s) -eq '.git') { $hasGit = $true; break } }
            if ($hasGit) {
                [void]$findings.Add((New-DriftFinding 'onedrive' 'WARN' "git repo inside OneDrive: $dir"))
                continue
            }
            if ($depth -ge $MaxDepth) { continue }
            foreach ($s in $subs) {
                $count++
                if ($count -gt $MaxFolders) { break }
                $attr = [IO.FileAttributes]0
                try { $attr = [IO.File]::GetAttributes($s) } catch { continue }
                if ($attr -band [IO.FileAttributes]::ReparsePoint) {
                    # Cloud placeholder folders are reparse points too; skip only real junctions and symlinks.
                    $li = Get-Item -LiteralPath $s -Force -ErrorAction SilentlyContinue
                    if (-not $li -or "$($li.LinkType)" -eq 'Junction' -or "$($li.LinkType)" -eq 'SymbolicLink') { continue }
                }
                $leaf = Split-Path -Leaf $s
                if ($leaf -eq 'node_modules') { continue }
                $stack.Push(@($s, ($depth + 1)))
            }
            if ($count -gt $MaxFolders) { break }
        }
    }
    return $findings.ToArray()
}

function Get-DriftVersionText([string]$Text) {
    if ($Text -match '(\d+\.\d+\.\d+)') { return $Matches[1] }
    return $null
}

# `claude --version` on PATH, or $null when claude is not on PATH or prints no version.
function Get-DriftTerminalClaudeVersion {
    $cmd = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { return $null }
    try {
        $out = & $cmd.Source --version 2>&1 | Out-String
        return (Get-DriftVersionText $out)
    } catch { return $null }
}

# Folders where Claude Desktop may keep its data: %APPDATA%\Claude, %LOCALAPPDATA%\Claude*, and the folders under
# %LOCALAPPDATA%\Claude-Data*.
function Get-DriftDesktopRoots {
    $roots = New-Object System.Collections.Generic.List[string]
    if ($env:APPDATA) { [void]$roots.Add((Join-Path $env:APPDATA 'Claude')) }
    if ($env:LOCALAPPDATA) {
        foreach ($d in @(Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Directory -Force -Filter 'Claude*' -ErrorAction SilentlyContinue)) {
            [void]$roots.Add($d.FullName)
            if ($d.Name -like 'Claude-Data*') {
                foreach ($c in @(Get-ChildItem -LiteralPath $d.FullName -Directory -Force -ErrorAction SilentlyContinue)) { [void]$roots.Add($c.FullName) }
            }
        }
    }
    return @($roots | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } | Select-Object -Unique)
}

# The newest Claude Code version Desktop keeps: a folder named like 2.1.330 inside a claude-code folder (up to two
# levels below a root). Returns @{ Version; Path } or $null.
function Get-DriftBundledClaudeVersion([string[]]$Roots) {
    $best = $null
    foreach ($root in @($Roots)) {
        $cc = New-Object System.Collections.Generic.List[string]
        if (-not $root -or -not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        if ((Split-Path -Leaf $root) -eq 'claude-code') { [void]$cc.Add($root) }
        if (Test-Path -LiteralPath (Join-Path $root 'claude-code') -PathType Container) { [void]$cc.Add((Join-Path $root 'claude-code')) }
        foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue)) {
            $c = Join-Path $d.FullName 'claude-code'
            if (Test-Path -LiteralPath $c -PathType Container) { [void]$cc.Add($c) }
        }
        foreach ($c in @($cc | Select-Object -Unique)) {
            foreach ($v in @(Get-ChildItem -LiteralPath $c -Directory -Force -ErrorAction SilentlyContinue)) {
                if ($v.Name -notmatch '^\d+\.\d+\.\d+$') { continue }
                try { $ver = [version]$v.Name } catch { continue }
                if (-not $best -or $ver -gt $best.Parsed) { $best = [pscustomobject]@{ Version = $v.Name; Path = $v.FullName; Parsed = $ver } }
            }
        }
    }
    if ($best) { return @{ Version = $best.Version; Path = $best.Path } }
    return $null
}

# 5. `claude --version` on PATH vs the Claude Code bundled with Claude Desktop.
function Test-DriftClaudeVersions([string]$TerminalVersion, $Bundled) {
    $findings = New-Object System.Collections.Generic.List[object]
    if (-not $TerminalVersion) {
        [void]$findings.Add((New-DriftFinding 'claude' 'INFO' 'terminal claude not found on PATH (nothing to compare)'))
        return $findings.ToArray()
    }
    if (-not $Bundled) {
        [void]$findings.Add((New-DriftFinding 'claude' 'INFO' "Claude Desktop's bundled Claude Code: not found (terminal is $TerminalVersion)"))
        return $findings.ToArray()
    }
    if ($TerminalVersion -ne $Bundled.Version) {
        [void]$findings.Add((New-DriftFinding 'claude' 'WARN' "terminal Claude Code is $TerminalVersion but the one bundled with Claude Desktop is $($Bundled.Version)"))
    }
    return $findings.ToArray()
}

# Skill folder names under one installed workstation-core plugin copy (a directory that holds SKILL.md).
function Get-DriftPluginSkillNames([string]$InstallPath) {
    $names = @{}
    if (-not $InstallPath) { return $names }
    $root = Join-Path $InstallPath 'skills'
    foreach ($d in @(Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue)) {
        if (-not $d) { continue }
        if (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md') -PathType Leaf) { $names[$d.Name.ToLowerInvariant()] = $d.Name }
    }
    # A bare hashtable return is unrolled into entries. Keep it one object.
    return ,$names
}

# 6. A plain skill in a Claude config skills folder (CLAUDE_CONFIG_DIR, ~\.claude, and the other config folders)
# has the same name as a skill in an installed workstation-core plugin, or a skillOverrides key names one of those
# plugin skills. skillOverrides only affects plain skills in ~\.claude\skills or .claude\skills, so a key that names
# a plugin skill does nothing. Report only: this never deletes or changes a skill or a settings file.
function Test-DriftSkillShadow([string[]]$ConfigDirs) {
    $findings = New-Object System.Collections.Generic.List[object]
    $pluginSkills = @{}
    foreach ($cfg in @($ConfigDirs)) {
        if (-not $cfg) { continue }
        $plugins = Get-DriftInstalledPlugins $cfg
        foreach ($key in @($plugins.Keys)) {
            if ($key -notmatch '(?i)^workstation-core@') { continue }
            $entry = @($plugins[$key])[0]
            if (-not $entry -or -not $entry.PSObject.Properties['installPath'] -or -not $entry.installPath) { continue }
            foreach ($n in (Get-DriftPluginSkillNames ([string]$entry.installPath)).GetEnumerator()) {
                if (-not $pluginSkills.ContainsKey($n.Key)) { $pluginSkills[$n.Key] = $n.Value }
            }
        }
    }
    if ($pluginSkills.Count -eq 0) { return $findings.ToArray() }
    foreach ($cfg in @($ConfigDirs)) {
        if (-not $cfg) { continue }
        $label = Get-DriftConfigLabel $cfg
        $skillsRoot = Join-Path $cfg 'skills'
        foreach ($d in @(Get-ChildItem -LiteralPath $skillsRoot -Directory -Force -ErrorAction SilentlyContinue)) {
            if (-not $d) { continue }
            if (-not (Test-Path -LiteralPath (Join-Path $d.FullName 'SKILL.md') -PathType Leaf)) { continue }
            $k = $d.Name.ToLowerInvariant()
            if (-not $pluginSkills.ContainsKey($k)) { continue }
            [void]$findings.Add((New-DriftFinding 'skills' 'WARN' "plain skill '$($d.Name)' in $label/skills has the same name as a skill in the installed workstation-core plugin"))
        }
        foreach ($settingsName in @('settings.json', 'settings.local.json')) {
            $settings = Read-DriftJson (Join-Path $cfg $settingsName)
            if (-not $settings -or -not $settings.PSObject.Properties['skillOverrides'] -or -not $settings.skillOverrides) { continue }
            foreach ($prop in @($settings.skillOverrides.PSObject.Properties)) {
                if (-not $prop) { continue }
                $keyName = [string]$prop.Name
                $bare = $keyName
                $colon = $bare.LastIndexOf(':')
                if ($colon -ge 0) { $bare = $bare.Substring($colon + 1) }
                $id = $bare.ToLowerInvariant()
                if (-not $pluginSkills.ContainsKey($id)) { continue }
                [void]$findings.Add((New-DriftFinding 'skills' 'WARN' "skillOverrides key '$keyName' in $label $settingsName names a workstation-core plugin skill; skillOverrides only affects plain skills in ~/.claude/skills or .claude/skills, so this key does nothing"))
            }
        }
    }
    return $findings.ToArray()
}

# The core.hooksPath of a repo (git config, local scope), or '' when unset or git is missing. Read-only.
function Get-DriftRepoHooksPath([string]$Repo) {
    try { return [string](& git -C $Repo config --local --get core.hooksPath 2>$null) } catch { return '' }
}

# 7. A migrated project repo (STATE.md at its root, or a workstation.stateDir setting) whose core.hooksPath was taken
# over by another tool's dispatcher (Cursor's agent-hooks folder), so the workstation state git hooks no longer run.
# Repos are the folders directly under <ProjectsRoot>\active that hold .git. Report only (D-2026-12-12-state-fresh-gate):
# the session-start hook hooks/cloud-git-hooks.py repairs it (D-2026-12-23-git-checks-on-pcs), so a warning here means a
# Cursor worker took it over since the last session, or that hook did not run.
function Test-DriftHooksPath([string]$ProjectsRoot, [scriptblock]$ReadHooksPath = { param($r) Get-DriftRepoHooksPath $r }, [scriptblock]$ReadStateDir = { param($r) try { [string](& git -C $r config --local --get workstation.stateDir 2>$null) } catch { '' } }) {
    $findings = New-Object System.Collections.Generic.List[object]
    if (-not $ProjectsRoot) { return $findings.ToArray() }
    $active = Join-Path $ProjectsRoot 'active'
    foreach ($d in @(Get-ChildItem -LiteralPath $active -Directory -Force -ErrorAction SilentlyContinue)) {
        if (-not $d) { continue }
        if (-not (Test-Path -LiteralPath (Join-Path $d.FullName '.git'))) { continue }
        $stateDir = [string](& $ReadStateDir $d.FullName)
        $migrated = (Test-Path -LiteralPath (Join-Path $d.FullName 'STATE.md') -PathType Leaf) -or $stateDir.Trim()
        if (-not $migrated) { continue }
        $hp = ([string](& $ReadHooksPath $d.FullName)).Trim()
        if (-not $hp) { continue }
        $norm = $hp -replace '\\', '/'
        $dispatcher = $false
        if ($norm -match '(?i)/\.cursor/agent-hooks/') { $dispatcher = $true }
        else {
            # String join, not Join-Path: Join-Path throws on a drive this OS does not have.
            $marker = $norm.TrimEnd('/') + '/.cursor-original-hooks-path'
            try { if (Test-Path -LiteralPath $marker -PathType Leaf) { $dispatcher = $true } } catch { }
        }
        if (-not $dispatcher) { continue }
        [void]$findings.Add((New-DriftFinding 'hookspath' 'WARN' "$($d.Name): core.hooksPath is another tool's hook dispatcher ($hp), so the workstation state hooks do not run. The next Claude Code or Cursor session on this PC puts it back by itself; to do it now, run python hooks/cloud-git-hooks.py run `"$($d.FullName)`" in the workstation folder."))
    }
    return $findings.ToArray()
}

# Runs all seven checks. Returns @{ Findings = @(...); Checks = @(ids run) }. A check that throws becomes an INFO finding.
function Invoke-DriftChecks([string]$ProjectsRoot, [string]$UserHome) {
    if (-not $UserHome) { $UserHome = Get-DriftHome }
    $findings = New-Object System.Collections.Generic.List[object]
    $cfgs = @(Get-DriftConfigDirs $UserHome)
    $steps = [ordered]@{
        plugins  = { Test-DriftPluginVersions $cfgs }
        hooks    = { Test-DriftDuplicateHooks $cfgs }
        links    = { Test-DriftBrokenLinks $cfgs $UserHome $ProjectsRoot }
        onedrive = { Test-DriftGitInOneDrive @(Get-DriftOneDriveRoots) }
        claude   = { Test-DriftClaudeVersions (Get-DriftTerminalClaudeVersion) (Get-DriftBundledClaudeVersion @(Get-DriftDesktopRoots)) }
        skills   = { Test-DriftSkillShadow $cfgs }
        hookspath = { Test-DriftHooksPath $ProjectsRoot }
    }
    foreach ($id in $steps.Keys) {
        try { foreach ($f in @(& $steps[$id])) { if ($f) { [void]$findings.Add($f) } } }
        catch { [void]$findings.Add((New-DriftFinding $id 'INFO' "check could not run: $(($_.Exception.Message -replace '[\r\n]+', ' ').Trim())")) }
    }
    return @{ Findings = $findings.ToArray(); Checks = @($steps.Keys) }
}

function Get-DriftStateDir {
    $local = $env:LOCALAPPDATA
    if (-not $local) { $local = Join-Path (Join-Path (Get-DriftHome) 'AppData') 'Local' }
    return (Join-Path $local 'Workstation')
}
