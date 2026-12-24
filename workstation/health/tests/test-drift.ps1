# Drift checks (drift-lib.ps1, drift-check.ps1, the Health check Drift section) in temp folders only. Nothing real is read:
# USERPROFILE, HOME, APPDATA, LOCALAPPDATA, OneDrive* and CLAUDE_CONFIG_DIR point at a temp tree.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-drift.ps1
$ErrorActionPreference = 'Stop'
$healthDir = Split-Path -Parent $PSScriptRoot
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
function J { $p = $args[0]; foreach ($a in $args[1..($args.Count - 1)]) { $p = Join-Path $p $a }; return $p }
function Write-Utf8([string]$Path, [string]$Text) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $Path) -Force | Out-Null
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding $false))
}
function Write-Installed([string]$Cfg, $Plugins) {
    $o = [ordered]@{ version = 2; plugins = $Plugins }
    Write-Utf8 (J $Cfg 'plugins' 'installed_plugins.json') ($o | ConvertTo-Json -Depth 6)
}
function New-Entry([string]$Version, [string]$Sha, [string]$InstallPath, [string]$Scope = 'user') {
    return @([ordered]@{ scope = $Scope; installPath = $InstallPath; version = $Version; gitCommitSha = $Sha })
}
function Count-Level($F, [string]$Level) { return @($F | Where-Object { $_.Level -eq $Level }).Count }
function New-TestLink([string]$Link, [string]$Target) {
    try {
        if ($env:OS -eq 'Windows_NT') { New-Item -ItemType Junction -Path $Link -Target $Target -ErrorAction Stop | Out-Null }
        else { New-Item -ItemType SymbolicLink -Path $Link -Target $Target -ErrorAction Stop | Out-Null }
        return $true
    } catch { return $false }
}
function Remove-TestLinks([string]$Dir) {
    foreach ($i in @(Get-ChildItem -LiteralPath $Dir -Recurse -Force -ErrorAction SilentlyContinue)) {
        if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { try { $i.Delete() } catch { } }
    }
}

$saved = @{}
$names = 'USERPROFILE', 'HOME', 'APPDATA', 'LOCALAPPDATA', 'OneDrive', 'OneDriveConsumer', 'OneDriveCommercial', 'CLAUDE_CONFIG_DIR', 'WORKSTATION_SKIP_DRIFT'
foreach ($k in $names) { $saved[$k] = [Environment]::GetEnvironmentVariable($k) }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('drift-test-' + [guid]::NewGuid().ToString('N'))
try {
    $home_ = J $tmp 'home'; $local = J $home_ 'AppData' 'Local'; $roaming = J $home_ 'AppData' 'Roaming'
    New-Item -ItemType Directory -Path $home_, $local, $roaming -Force | Out-Null
    $env:USERPROFILE = $home_; $env:HOME = $home_; $env:LOCALAPPDATA = $local; $env:APPDATA = $roaming
    foreach ($k in 'OneDrive', 'OneDriveConsumer', 'OneDriveCommercial', 'CLAUDE_CONFIG_DIR', 'WORKSTATION_SKIP_DRIFT') { Remove-Item "Env:$k" -ErrorAction SilentlyContinue }
    . (J $healthDir 'drift-lib.ps1')

    # ---- config folders
    $cfgA = J $home_ '.claude'; $cfgB = J $home_ '.claude-work'; $cfgC = J $home_ '.claude-noplugins'
    New-Item -ItemType Directory -Path $cfgA, $cfgC -Force | Out-Null
    Write-Installed $cfgB @{}
    $d = @(Get-DriftConfigDirs $home_)
    Check 'config dirs: .claude and the .claude-* with installed_plugins' $d.Count 2
    Check 'config dirs: .claude-noplugins skipped' (@($d | Where-Object { $_ -like '*noplugins' }).Count) 0
    $extra = J $tmp 'elsewhere'; New-Item -ItemType Directory -Path $extra | Out-Null
    $env:CLAUDE_CONFIG_DIR = $extra
    Check 'config dirs: CLAUDE_CONFIG_DIR added' (@(Get-DriftConfigDirs $home_).Count) 3
    $env:CLAUDE_CONFIG_DIR = $cfgA
    Check 'config dirs: CLAUDE_CONFIG_DIR equal to .claude is not doubled' (@(Get-DriftConfigDirs $home_).Count) 2
    Remove-Item Env:CLAUDE_CONFIG_DIR

    # ---- 1. plugin versions
    Write-Installed $cfgA @{
        'same@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' (J $cfgA 'p' 'same'))
        'ver@mk' = (New-Entry '1.0.0' 'bbbbbbb1111' (J $cfgA 'p' 'ver'))
        'sha@mk' = (New-Entry '2.0.0' 'ccccccc1111' (J $cfgA 'p' 'sha'))
        'only-a@mk' = (New-Entry '1.0.0' 'ddddddd1111' (J $cfgA 'p' 'a'))
        'syn@synced' = (New-Entry '1.0.0' 'eeeeeee1111' (J $cfgA 'p' 'syn'))
        'bi@builtin' = (New-Entry '1.0.0' 'fffffff1111' (J $cfgA 'p' 'bi'))
    }
    Write-Installed $cfgB @{
        'same@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' (J $cfgB 'p' 'same'))
        'ver@mk' = (New-Entry '1.1.0' 'bbbbbbb2222' (J $cfgB 'p' 'ver'))
        'sha@mk' = (New-Entry '2.0.0' '9999999aaaa' (J $cfgB 'p' 'sha'))
        'syn@synced' = (New-Entry '9.9.9' '1111111aaaa' (J $cfgB 'p' 'syn'))
        'bi@builtin' = (New-Entry '9.9.9' '2222222aaaa' (J $cfgB 'p' 'bi'))
    }
    $f = @(Test-DriftPluginVersions @($cfgA, $cfgB))
    Check 'plugins: two differing plugins flagged' (Count-Level $f 'WARN') 2
    Check 'plugins: version difference message' (($f | Where-Object { $_.Message -match 'ver@mk' } | Select-Object -First 1).Message -match '\.claude 1\.0\.0 \(bbbbbbb\), \.claude-work 1\.1\.0 \(bbbbbbb\)') True
    Check 'plugins: same version, different commit flagged' (@($f | Where-Object { $_.Message -match 'sha@mk' }).Count) 1
    Check 'plugins: identical plugin not flagged' (@($f | Where-Object { $_.Message -match 'same@mk' }).Count) 0
    Check 'plugins: a plugin in one folder is not flagged' (@($f | Where-Object { $_.Message -match 'only-a' }).Count) 0
    Check 'plugins: synced and builtin marketplaces skipped' (@($f | Where-Object { $_.Message -match '@synced|@builtin' }).Count) 0
    Check 'plugins: one config folder alone is clean' (@(Test-DriftPluginVersions @($cfgA)).Count) 0

    # ---- 2. hooks wired twice
    $plug = J $tmp 'plugcache' 'core'
    Write-Utf8 (J $plug 'hooks' 'hooks.json') (@{ hooks = @{
        SessionStart = @(@{ hooks = @(@{ type = 'command'; command = 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run-ps.sh" "${CLAUDE_PLUGIN_ROOT}/memory/hooks/memory-link-guard.ps1" -FromPlugin' }) })
        Stop = @(@{ hooks = @(@{ type = 'command'; command = 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run-ps.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/state-lint-stop.ps1"' }) })
    } } | ConvertTo-Json -Depth 8)
    Write-Installed $cfgA @{ 'core@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' $plug) }
    $handCmd = 'powershell -NoProfile -File "C:\somewhere\hooks\memory-link-guard.ps1"'
    $settings = [ordered]@{
        enabledPlugins = @{ 'core@mk' = $true }
        hooks = @{
            SessionStart = @(@{ hooks = @(@{ type = 'command'; command = $handCmd }) })
            PreToolUse = @(@{ matcher = 'Write'; hooks = @(@{ type = 'command'; command = $handCmd }) })
            Stop = @(@{ hooks = @(@{ type = 'command'; command = 'sh run-ps.sh other-thing.ps1' }) })
        }
    }
    Write-Utf8 (J $cfgA 'settings.json') ($settings | ConvertTo-Json -Depth 8)
    $f = @(Test-DriftDuplicateHooks @($cfgA))
    Check 'hooks: hand-wired script also wired by an enabled plugin is flagged once' (@($f | Where-Object { $_.Message -match 'memory-link-guard\.ps1 is wired by hand' }).Count) 1
    $m = ($f | Where-Object { $_.Message -match 'memory-link-guard' } | Select-Object -First 1).Message
    Check 'hooks: message names the config folder, both events and the plugin' (($m -match '\.claude settings\.json \(' ) -and ($m -match 'PreToolUse') -and ($m -match 'and by plugin core@mk \(SessionStart\)')) True
    Check 'hooks: same command in two different events is not a duplicate' (@($f | Where-Object { $_.Message -match 'more than once' }).Count) 0
    Check 'hooks: run-ps.sh launcher alone never matches' (@($f | Where-Object { $_.Message -match 'run-ps' }).Count) 0
    Check 'hooks: scripts only wired by hand are fine' (@($f | Where-Object { $_.Message -match 'other-thing' }).Count) 0
    $settings.enabledPlugins = @{ 'core@mk' = $false }
    Write-Utf8 (J $cfgA 'settings.json') ($settings | ConvertTo-Json -Depth 8)
    Check 'hooks: a plugin that is not enabled is ignored' (@(Test-DriftDuplicateHooks @($cfgA)).Count) 0
    $settings.enabledPlugins = @{ 'core@mk' = $true }
    $settings.hooks.Stop = @(@{ hooks = @(@{ type = 'command'; command = 'sh run-ps.sh dup.ps1' }) }, @{ hooks = @(@{ type = 'command'; command = 'sh  run-ps.sh   dup.ps1 ' }) })
    Write-Utf8 (J $cfgA 'settings.json') ($settings | ConvertTo-Json -Depth 8)
    $f = @(Test-DriftDuplicateHooks @($cfgA))
    Check 'hooks: the same command twice for one event is flagged' (@($f | Where-Object { $_.Message -match 'same Stop command more than once' }).Count) 1
    Remove-Item (J $cfgA 'settings.json')
    Check 'hooks: no settings.json is clean' (@(Test-DriftDuplicateHooks @($cfgA)).Count) 0

    # ---- 3. broken links
    $proj = J $tmp 'projects'
    $tgtOk = J $tmp 'target-ok'; $tgtGone = J $tmp 'target-gone'
    New-Item -ItemType Directory -Path $tgtOk, $tgtGone, (J $proj 'active') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $cfgA 'projects' 'good'), (J $cfgA 'projects' 'bad') -Force | Out-Null
    $made = (New-TestLink (J $cfgA 'projects' 'good' 'memory') $tgtOk)
    $made = $made -and (New-TestLink (J $cfgA 'projects' 'bad' 'memory') $tgtGone)
    $made = $made -and (New-TestLink (J $home_ '.desktop-commander-device-x') $tgtGone)
    $made = $made -and (New-TestLink (J $proj 'brokenroot') $tgtGone)
    $made = $made -and (New-TestLink (J $proj 'active' 'brokenproj') $tgtGone)
    $made = $made -and (New-TestLink (J $proj 'active' 'goodproj') $tgtOk)
    New-Item -ItemType Directory -Path (J $proj 'active' 'plain') -Force | Out-Null
    if (-not $made) { 'SKIP links: this system cannot create junctions or symlinks here' }
    else {
        Remove-Item -LiteralPath $tgtGone -Recurse -Force
        $f = @(Test-DriftBrokenLinks @($cfgA) $home_ $proj)
        Check 'links: four broken links found' $f.Count 4
        Check 'links: memory link of a project' (@($f | Where-Object { $_.Message -like '*bad*memory*' }).Count) 1
        Check 'links: desktop-commander-device link' (@($f | Where-Object { $_.Message -like '*desktop-commander-device-x*' }).Count) 1
        Check 'links: projects root top level' (@($f | Where-Object { $_.Message -like '*brokenroot*' }).Count) 1
        Check 'links: active entry' (@($f | Where-Object { $_.Message -like '*brokenproj*' }).Count) 1
        Check 'links: working links and plain folders are not flagged' (@($f | Where-Object { $_.Message -match 'good|plain' }).Count) 0
        Check 'links: finding says the target is missing' (($f | Select-Object -First 1).Message -match 'target missing') True
        Check 'links: a missing projects root is skipped (only the home link is left)' (@(Test-DriftBrokenLinks @() $home_ (J $tmp 'nope')).Count) 1
        Remove-TestLinks $tmp
    }

    # ---- 4. git repos inside OneDrive
    $od = J $tmp 'OneDrive'
    New-Item -ItemType Directory -Path (J $od 'Documents' 'repo1' '.git'), (J $od 'Documents' 'repo1' 'src' 'inner' '.git') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $od 'a' 'b' 'c' 'd' 'e' '.git') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $od 'web' 'node_modules' 'pkg' '.git') -Force | Out-Null
    Write-Utf8 (J $od 'wt' '.git') 'gitdir: elsewhere'
    New-Item -ItemType Directory -Path (J $od 'plain' 'x') -Force | Out-Null
    $f = @(Test-DriftGitInOneDrive @($od))
    Check 'onedrive: one repo found (not searched further)' $f.Count 1
    Check 'onedrive: names the repo folder' ($f[0].Message -like '*repo1') True
    Check 'onedrive: deeper than the depth limit is not found' (@(Test-DriftGitInOneDrive @($od) -MaxDepth 6).Count) 2
    Check 'onedrive: missing root is skipped' (@(Test-DriftGitInOneDrive @((J $tmp 'no-onedrive'))).Count) 0
    $env:OneDrive = $od; $env:OneDriveConsumer = $od; $env:OneDriveCommercial = J $tmp 'not-there'
    Check 'onedrive roots: duplicates and missing folders dropped' (@(Get-DriftOneDriveRoots).Count) 1
    Remove-Item Env:OneDrive, Env:OneDriveConsumer, Env:OneDriveCommercial

    # ---- 5. Claude versions
    Check 'claude: same version is clean' (@(Test-DriftClaudeVersions '2.1.5' @{ Version = '2.1.5'; Path = 'x' }).Count) 0
    $f = @(Test-DriftClaudeVersions '2.1.5' @{ Version = '2.1.3'; Path = 'x' })
    Check 'claude: different versions warn' (Count-Level $f 'WARN') 1
    Check 'claude: message has both versions' ($f[0].Message -match '2\.1\.5.*2\.1\.3') True
    $f = @(Test-DriftClaudeVersions '2.1.5' $null)
    Check 'claude: bundled not found is INFO, not a warning' ((Count-Level $f 'INFO') -eq 1 -and (Count-Level $f 'WARN') -eq 0 -and $f[0].Message -match 'not found') True
    $f = @(Test-DriftClaudeVersions $null @{ Version = '2.1.3'; Path = 'x' })
    Check 'claude: no terminal claude is INFO' ((Count-Level $f 'INFO') -eq 1 -and (Count-Level $f 'WARN') -eq 0) True
    New-Item -ItemType Directory -Path (J $local 'Claude-Data' 'acct1' 'claude-code' '2.1.9' 'abc'), (J $local 'Claude-Data' 'acct1' 'claude-code' '2.1.10' 'abc'), (J $local 'Claude-Data' 'acct1' 'claude-code' 'not-a-version') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $roaming 'Claude' 'claude-code' '2.0.1') -Force | Out-Null
    New-Item -ItemType Directory -Path (J $local 'Claude' 'Logs') -Force | Out-Null
    $roots = @(Get-DriftDesktopRoots)
    Check 'claude desktop roots found' ($roots.Count -ge 3) True
    $b = Get-DriftBundledClaudeVersion $roots
    Check 'claude: newest bundled version wins (2.1.10 beats 2.1.9 and 2.0.1)' $b.Version '2.1.10'
    Check 'claude: none installed gives $null' ($null -eq (Get-DriftBundledClaudeVersion @((J $tmp 'empty-root')))) True

    # ---- 6. plain skills and skillOverrides (report only; nothing is deleted)
    $pluginRoot = J $tmp 'ws-core-plugin'
    Write-Utf8 (J $pluginRoot 'skills' 'concise' 'SKILL.md') "---\nname: concise\n---\n"
    Write-Utf8 (J $pluginRoot 'skills' 'other-skill' 'SKILL.md') "---\nname: other-skill\n---\n"
    Write-Utf8 (J $pluginRoot 'skills' 'not-a-skill' 'readme.txt') 'no'
    Write-Installed $cfgA @{ 'workstation-core@workstation-plugins' = (New-Entry '1.0.0' 'aaaaaaa1111' $pluginRoot) }
    Write-Utf8 (J $cfgA 'skills' 'concise' 'SKILL.md') "---\nname: concise\n---\n"
    Write-Utf8 (J $cfgA 'skills' 'concise' 'keep.txt') 'keep-me'
    Write-Utf8 (J $cfgA 'skills' 'local-only' 'SKILL.md') "---\nname: local-only\n---\n"
    Write-Utf8 (J $cfgA 'skills' 'notes-only' 'readme.txt') 'not a skill'
    $settings = [ordered]@{ skillOverrides = [ordered]@{ concise = 'off'; 'local-only' = 'off'; 'workstation-core:other-skill' = 'off'; 'other-plugin:unrelated' = 'off' } }
    Write-Utf8 (J $cfgA 'settings.json') ($settings | ConvertTo-Json -Depth 6)
    $kept = J $cfgA 'skills' 'concise' 'keep.txt'
    $f = @(Test-DriftSkillShadow @($cfgA))
    Check 'skills: plain skill with the same name warns' (@($f | Where-Object { $_.Level -eq 'WARN' -and $_.Message -match "plain skill 'concise'" }).Count) 1
    Check 'skills: a different plain skill is not a clash' (@($f | Where-Object { $_.Message -match 'local-only' -and $_.Message -match 'plain skill' }).Count) 0
    Check 'skills: a folder without SKILL.md is not a skill' (@($f | Where-Object { $_.Message -match 'notes-only|not-a-skill' }).Count) 0
    Check 'skills: skillOverrides key that names a plugin skill warns' (@($f | Where-Object { $_.Message -match "skillOverrides key 'concise'" -and $_.Message -match 'does nothing' }).Count) 1
    Check 'skills: namespaced plugin skill key warns' (@($f | Where-Object { $_.Message -match 'workstation-core:other-skill' }).Count) 1
    Check 'skills: a plain-skill override is not flagged' (@($f | Where-Object { $_.Message -match "skillOverrides key 'local-only'" }).Count) 0
    Check 'skills: an unrelated key is not flagged' (@($f | Where-Object { $_.Message -match 'unrelated' }).Count) 0
    Check 'skills: the check does not delete the plain skill' (Test-Path -LiteralPath $kept) True
    Check 'skills: the check does not change settings.json' ((Get-Content -LiteralPath (J $cfgA 'settings.json') -Raw) -match 'local-only') True
    $extraSkills = J $tmp 'claude-extra'
    Write-Utf8 (J $extraSkills 'skills' 'other-skill' 'SKILL.md') "---\nname: other-skill\n---\n"
    $env:CLAUDE_CONFIG_DIR = $extraSkills
    $f = @(Test-DriftSkillShadow @(Get-DriftConfigDirs $home_))
    Check 'skills: CLAUDE_CONFIG_DIR plain skill is checked' (@($f | Where-Object { $_.Message -match "plain skill 'other-skill'" }).Count) 1
    Remove-Item Env:CLAUDE_CONFIG_DIR
    Remove-Item -LiteralPath (J $cfgA 'skills') -Recurse -Force
    Remove-Item -LiteralPath (J $cfgA 'settings.json') -Force
    Write-Installed $cfgA @{ 'x@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' (J $cfgA 'p' 'x')) }
    Check 'skills: no workstation-core plugin means no findings' (@(Test-DriftSkillShadow @($cfgA)).Count) 0

    # ---- hookspath: a migrated repo whose core.hooksPath is another tool's dispatcher (fake git reads)
    $hpRoot = J $tmp 'hp-projects'
    foreach ($n in 'taken', 'fine', 'plain', 'subdir') { New-Item -ItemType Directory -Path (J $hpRoot 'active' $n '.git') -Force | Out-Null }
    Write-Utf8 (J $hpRoot 'active' 'taken' 'STATE.md') 'state'
    Write-Utf8 (J $hpRoot 'active' 'fine' 'STATE.md') 'state'
    $cursorDir = 'D:/tools/.cursor/agent-hooks/QzpcYWJj'
    $readHp = { param($r) switch (Split-Path -Leaf $r) { 'taken' { $cursorDir } 'fine' { 'C:/ws/hooks/git' } 'plain' { $cursorDir } 'subdir' { $cursorDir } default { '' } } }.GetNewClosure()
    $readSd = { param($r) if ((Split-Path -Leaf $r) -eq 'subdir') { 'docs/mod' } else { '' } }
    $f = @(Test-DriftHooksPath $hpRoot $readHp $readSd)
    Check 'hookspath: taken-over migrated repos warn (root STATE and stateDir)' $f.Count 2
    Check 'hookspath: the warning names the repo and the fix' ((@($f | Where-Object { $_.Message -match '^taken: ' -and $_.Message -match 'cloud-git-hooks.py run' })).Count) 1
    Check 'hookspath: an unmigrated repo is skipped' (@($f | Where-Object { $_.Message -match '^plain: ' }).Count) 0
    Check 'hookspath: no projects root is clean' (@(Test-DriftHooksPath '' $readHp $readSd).Count) 0

    # ---- runner: drift-check.ps1 in a child process, all env in the temp tree
    $pwsh = @(Get-Command powershell, pwsh -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (-not $pwsh) { 'FAIL powershell not found'; $fail++ }
    else {
        $runner = J $healthDir 'drift-check.ps1'
        $env:WORKSTATION_SKIP_DRIFT = $null
        Write-Installed $cfgA @{ 'x@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' (J $cfgA 'p' 'x')) }
        Write-Installed $cfgB @{ 'x@mk' = (New-Entry '2.0.0' 'bbbbbbb1111' (J $cfgB 'p' 'x')) }
        $o = @(& $pwsh -NoProfile -ExecutionPolicy Bypass -File $runner -ProjectsRoot $proj 2>&1)
        Check 'runner: exits 0' $LASTEXITCODE 0
        $dj = J $local 'Workstation' 'drift.json'
        Check 'runner: drift.json written' (Test-Path -LiteralPath $dj) True
        $j = $null; try { $j = [IO.File]::ReadAllText($dj) | ConvertFrom-Json } catch { }
        Check 'runner: drift.json is valid JSON with a timestamp' ($j -and $j.timestamp -and [DateTimeOffset]::Parse($j.timestamp, [Globalization.CultureInfo]::InvariantCulture)) True
        Check 'runner: plugin drift is in the findings' (@(@($j.findings) | Where-Object { $_.check -eq 'plugins' -and $_.level -eq 'WARN' -and $_.message -match 'x@mk' }).Count) 1
        Check 'runner: warnCount matches' $j.warnCount @(@($j.findings) | Where-Object { $_.level -eq 'WARN' }).Count
        Check 'runner: recheck command names the runner' ($j.recheck -match 'drift-check\.ps1') True
        $log = J $local 'Workstation' 'logs' 'drift.log'
        Check 'runner: one log line' @(Get-Content -LiteralPath $log).Count 1
        Check 'runner: log line has the warning count' ((Get-Content -LiteralPath $log) -match 'drift: [1-9]\d* warning\(s\)') True
        $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $runner -ProjectsRoot $proj 2>&1
        Check 'runner: second run adds a log line' @(Get-Content -LiteralPath $log).Count 2
        Remove-Item -LiteralPath $dj -Force
        $null = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $runner -ProjectsRoot $proj -NoWrite 2>&1
        Check 'runner: -NoWrite writes no drift.json' (Test-Path -LiteralPath $dj) False
        Check 'runner: -NoWrite adds no log line' @(Get-Content -LiteralPath $log).Count 2
        Check 'runner: it never changed a Claude config file' ((Get-Content -LiteralPath (J $cfgA 'plugins' 'installed_plugins.json') -Raw) -match '1\.0\.0') True
    }

    # ---- health check Drift section
    $env:WORKSTATION_SKIP_DRIFT = '1'
    . (J $healthDir 'workstation-common.ps1')
    $BridgeProjects = $proj
    function Run-Drift { return ((Show-Drift 6>&1 | ForEach-Object { "$_" }) -join "`n") }
    $out = Run-Drift
    Check 'health: plugin drift is a WARN line' ($out -match '\[WARN\] plugin versions per Claude config folder: plugin x@mk differs') True
    Check 'health: clean checks are OK lines' ($out -match '\[ OK \] hooks wired twice: no drift') True
    Check 'health: no drift result yet is info' ($out -match '\[ -- \] no drift result yet') True
    Write-Installed $cfgB @{ 'x@mk' = (New-Entry '1.0.0' 'aaaaaaa1111' (J $cfgB 'p' 'x')) }
    $out = Run-Drift
    Check 'health: no WARN for plugins once versions match' ($out -match '\[ OK \] plugin versions per Claude config folder: no drift') True
    Write-Utf8 (J $local 'Workstation' 'drift.json') ('{"timestamp":"' + (Get-Date).AddDays(-9).ToString('o') + '","warnCount":0,"findings":[]}')
    $oldDrift = Run-Drift
    Check 'health: a 9-day-old drift.json is info, not a missing-task warning' ($oldDrift -match '\[ -- \] last drift result: 9\.0 days old') True
    Check 'health: a 9-day-old drift.json does not warn about the task' ($oldDrift -match '\[WARN\] last') False
    Write-Utf8 (J $local 'Workstation' 'drift.json') ('{"timestamp":"' + (Get-Date).AddDays(-1).ToString('o') + '","warnCount":0,"findings":[]}')
    Check 'health: a fresh drift.json shows its age' ((Run-Drift) -match 'last drift result: 1\.0 days old') True
} finally {
    foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    try { Remove-TestLinks $tmp } catch { }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
