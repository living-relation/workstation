# Cursor copy compare uses the same files as install-plugins.ps1 (not a short git list).
# A same-length stale file in a subfolder must count as changed. An extra file must count as extra.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-cursor-copy-compare.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$lib = Join-Path $repo 'workstation\cursor-copy-lib.ps1'
$common = Join-Path $repo 'workstation\health\workstation-common.ps1'
. $lib
$fail = 0
function Check([string]$What, $Got, $Want) {
    if ("$Got" -eq "$Want") { "PASS $What" }
    else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ }
}
function Assert-Counts([string]$What, $Result, [int]$Missing, [int]$Extra, [int]$Changed) {
    $ok = ($Result.Missing.Count -eq $Missing) -and ($Result.Extra.Count -eq $Extra) -and ($Result.Changed.Count -eq $Changed)
    if ($ok) { "PASS $What" }
    else {
        "FAIL $What (missing $($Result.Missing.Count) extra $($Result.Extra.Count) changed $($Result.Changed.Count))"
        "  missing: $($Result.Missing -join ', ')"
        "  extra: $($Result.Extra -join ', ')"
        "  changed: $($Result.Changed -join ', ')"
        $script:fail++
    }
}

$names = @(Get-WsCursorCopySkipNames)
Check 'skip list' ($names -join '|') '.git|.venv|.tools|.worktrees|local.toml|.source-commit'
Check 'nested skip list' (@(Get-WsCursorCopySkipNested) -join '|') '.claude/worktrees'
foreach ($doc in @('README.md', 'INSTALL.md')) {
    $text = Get-Content -LiteralPath (Join-Path $repo $doc) -Raw
    $m = [regex]::Match($text, 'Where-Object \{ \$_\.Name -notin ([^}]+) \}')
    Check "$doc has the copy one-liner" $m.Success 'True'
    $docNames = @([regex]::Matches($m.Groups[1].Value, "'([^']*)'") | ForEach-Object { $_.Groups[1].Value })
    Check "$doc skip names match the shared list" ($docNames -join '|') ($names -join '|')
}
$installer = Get-Content -LiteralPath (Join-Path $repo 'install-plugins.ps1') -Raw
Check 'installer loads the shared list' ($installer -match 'cursor-copy-lib\.ps1' -and $installer -match 'Get-WsCursorCopyTopLevel') 'True'
Check 'installer has no second skip list' ($installer -match "-notin '\.git'") 'False'
$commonText = Get-Content -LiteralPath $common -Raw
Check 'health check uses the shared compare' ($commonText.Contains('Compare-WsCursorCopies')) 'True'
Check 'health check does not use the old git file list' ($commonText.Contains('ls-files')) 'False'

$root = Join-Path ([IO.Path]::GetTempPath()) ('cc-' + [guid]::NewGuid().ToString('N'))
$src = Join-Path $root 'src'
$dst = Join-Path $root 'dst'
try {
    $sub = Join-Path $src 'workstation/desktop-commander-remote'
    New-Item -ItemType Directory -Force -Path $sub, (Join-Path $src 'skills/demo'), (Join-Path $src '.git'), (Join-Path $src '.venv'), (Join-Path $src '.tools') | Out-Null
    [IO.File]::WriteAllText((Join-Path $src 'README.md'), "readme`n")
    [IO.File]::WriteAllText((Join-Path $src 'local.toml'), "local`n")
    [IO.File]::WriteAllText((Join-Path $src '.git/HEAD'), "ref`n")
    [IO.File]::WriteAllText((Join-Path $src '.venv/pyvenv.cfg'), "venv`n")
    [IO.File]::WriteAllText((Join-Path $src '.tools/tool.txt'), "tool`n")
    [IO.File]::WriteAllText((Join-Path $src 'skills/local.toml'), "nested`n")
    [IO.File]::WriteAllText((Join-Path $src 'skills/demo/SKILL.md'), "skill`n")
    # Same length as the stale copy below, so a size check cannot pass this case.
    [IO.File]::WriteAllText((Join-Path $sub 'start-dc-remote.ps1'), "fresh`n")

    $map = (Get-WsCursorCopyFileMap -Root $src).Files
    Check 'map is a dictionary' ($map -is [System.Collections.Generic.Dictionary[string,string]]) 'True'
    Check 'nested local.toml is included' $map.ContainsKey('skills/local.toml') 'True'
    Check 'top-level local.toml is skipped' $map.ContainsKey('local.toml') 'False'
    Check '.git is skipped' $map.ContainsKey('.git/HEAD') 'False'
    Check 'subfolder script is included' $map.ContainsKey('workstation/desktop-commander-remote/start-dc-remote.ps1') 'True'

    function Copy-Included {
        if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
        New-Item -ItemType Directory -Path $dst | Out-Null
        Get-WsCursorCopyTopLevel -Root $src | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $dst -Recurse -Force
        }
    }
    Copy-Included
    $match = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'fresh copy matches' $match 0 0 0
    Check 'fresh copy file count' $match.Compared 4

    # __pycache__ (Python bytecode next to scripts run in the clone, ignored by git) never counts, at any depth.
    $pyc = Join-Path $src 'skills/demo/__pycache__'
    New-Item -ItemType Directory -Force -Path $pyc | Out-Null
    [IO.File]::WriteAllText((Join-Path $pyc 'x.cpython-314.pyc'), "pyc`n")
    Assert-Counts 'clone __pycache__ is not missing' (Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst) 0 0 0
    Remove-Item -LiteralPath $pyc -Recurse -Force

    # Agent worktrees under .claude never count, on either side.
    $wt = Join-Path $dst '.claude/worktrees/x'
    New-Item -ItemType Directory -Force -Path $wt | Out-Null
    [IO.File]::WriteAllText((Join-Path $wt 'junk.txt'), "junk`n")
    Assert-Counts 'agent worktree in the copy is ignored' (Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst) 0 0 0
    Remove-WsCursorCopyNested -Dest $dst
    Check 'nested worktree removed' (Test-Path -LiteralPath (Join-Path $dst '.claude/worktrees')) 'False'

    $copied = Join-Path $dst 'workstation/desktop-commander-remote/start-dc-remote.ps1'
    (Get-Item -LiteralPath $copied).LastWriteTime = [datetime]'2001-01-01'
    $stamped = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'timestamp-only difference still matches' $stamped 0 0 0

    [IO.File]::WriteAllText($copied, "stale`n")
    $stale = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'stale subfolder file is changed' $stale 0 0 1
    Check 'stale path' $stale.Changed.Contains('workstation/desktop-commander-remote/start-dc-remote.ps1') 'True'

    $extraRel = 'workstation/desktop-commander-remote/extra-file.txt'
    [IO.File]::WriteAllText((Join-Path $dst $extraRel), "extra`n")
    $both = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'extra file in that subfolder is extra' $both 0 1 1
    Check 'extra path' $both.Extra.Contains($extraRel) 'True'
    $msg = Format-WsCursorCopyDiff $both
    Check 'diff line counts' ($msg -like 'Cursor: workstation-core copy differs from this clone: 0 missing, 1 extra, 1 changed*') 'True'
    Check 'diff line names the stale file' ($msg.Contains('workstation/desktop-commander-remote/start-dc-remote.ps1')) 'True'
    Check 'diff line names the extra file' ($msg.Contains($extraRel)) 'True'

    Copy-Included
    [IO.File]::WriteAllText((Join-Path $dst 'README.md'), "STALE`n")
    $rootStale = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'stale root file is changed' $rootStale 0 0 1
    Check 'stale root path' $rootStale.Changed.Contains('README.md') 'True'

    Copy-Included
    Remove-Item -LiteralPath (Join-Path $dst 'skills/local.toml')
    [IO.File]::WriteAllText((Join-Path $dst 'local.toml'), "different`n")
    New-Item -ItemType Directory -Force -Path (Join-Path $dst '.git') | Out-Null
    [IO.File]::WriteAllText((Join-Path $dst '.git/only-here.txt'), "nope`n")
    $skip = Compare-WsCursorCopies -SourceRoot $src -DestRoot $dst
    Assert-Counts 'top-level skips are not missing or extra' $skip 1 0 0
    Check 'nested local.toml missing' $skip.Missing.Contains('skills/local.toml') 'True'

    # A git clone copies only top-level names git tracks: a stray folder in the clone stays out.
    $gitSrc = Join-Path $root 'gitsrc'
    New-Item -ItemType Directory -Force -Path (Join-Path $gitSrc 'skills'), (Join-Path $gitSrc 'NVIDIA Corporation'), (Join-Path $gitSrc '.worktrees/w1') | Out-Null
    [IO.File]::WriteAllText((Join-Path $gitSrc 'skills/SKILL.md'), "skill`n")
    [IO.File]::WriteAllText((Join-Path $gitSrc 'NVIDIA Corporation/x.txt'), "stray`n")
    [IO.File]::WriteAllText((Join-Path $gitSrc '.worktrees/w1/y.txt'), "wt`n")
    & git -C $gitSrc init -q 2>$null
    & git -C $gitSrc add skills 2>$null
    $tops = @(Get-WsCursorCopyTopLevel -Root $gitSrc | ForEach-Object { $_.Name })
    Check 'git clone copies only tracked top-level names' ($tops -join '|') 'skills'

    # Real clone: the copier and the checker must agree, then a stale subfolder file and an extra file show up.
    $userDir = Join-Path $root 'user'
    $copy = Join-Path $userDir '.cursor/plugins/local/workstation-core'
    New-Item -ItemType Directory -Force -Path $copy | Out-Null
    Get-WsCursorCopyTopLevel -Root $repo | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $copy -Recurse -Force
    }
    # A file git does not track in the clone (here a local settings file) is neither missing nor extra.
    $localSettings = Join-Path $repo '.claude/zz-untracked-test.local.json'
    $madeLocal = -not (Test-Path -LiteralPath $localSettings)
    if ($madeLocal) { New-Item -ItemType Directory -Force -Path (Split-Path $localSettings) | Out-Null; [IO.File]::WriteAllText($localSettings, "{}`n") }
    try {
        $untracked = Compare-WsCursorCopies -SourceRoot $repo -DestRoot $copy
        Check 'untracked clone file is not missing' $untracked.Missing.Contains('.claude/zz-untracked-test.local.json') 'False'
    } finally { if ($madeLocal) { Remove-Item -LiteralPath $localSettings -Force } }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $real = Compare-WsCursorCopies -SourceRoot $repo -DestRoot $copy
    $sw.Stop()
    "real clone compare: $($real.Compared) files in $($sw.ElapsedMilliseconds) ms"
    Assert-Counts 'real clone copy matches' $real 0 0 0
    Check 'real clone compares more than the old plugin-only list' ($real.Compared -gt 150) 'True'
    $preload = Join-Path $copy 'workstation/desktop-commander-remote/dc-home-preload.cjs'
    Check 'preload file was copied' (Test-Path -LiteralPath $preload) 'True'
    $bytes = [IO.File]::ReadAllBytes($preload)
    Check 'preload file has bytes' ($bytes.Length -gt 0) 'True'
    $bytes[0] = $bytes[0] -bxor 0xFF
    [IO.File]::WriteAllBytes($preload, $bytes)
    $extraReal = Join-Path $copy 'workstation/desktop-commander-remote/extra-file.txt'
    [IO.File]::WriteAllText($extraReal, "extra`n")
    $dirty = Compare-WsCursorCopies -SourceRoot $repo -DestRoot $copy
    Assert-Counts 'real clone stale subfolder plus extra' $dirty 0 1 1
    Check 'real stale path' $dirty.Changed.Contains('workstation/desktop-commander-remote/dc-home-preload.cjs') 'True'

    $savedHome = $env:HOME
    $savedUser = $env:USERPROFILE
    $savedLocal = $env:LOCALAPPDATA
    $savedCache = $env:CLAUDE_CODE_PLUGIN_CACHE_DIR
    try {
        $env:HOME = $userDir
        $env:USERPROFILE = $userDir
        $env:LOCALAPPDATA = Join-Path $root 'local'
        New-Item -ItemType Directory -Force -Path $env:LOCALAPPDATA | Out-Null
        Remove-Item Env:CLAUDE_CODE_PLUGIN_CACHE_DIR -ErrorAction SilentlyContinue
        $env:WS_COMMON = $common
        $show = Join-Path $root 'show-plugins.ps1'
        Set-Content -LiteralPath $show -Encoding ascii -Value @'
$ErrorActionPreference = "Stop"
. $env:WS_COMMON
Show-Plugins
'@
        $out = & pwsh -NoProfile -File $show 2>&1
        $text = $out -join "`n"
        $line = @($text -split "`n" | Where-Object { $_ -match 'workstation-core copy differs' } | Select-Object -First 1)
        "health line: $line"
        $want = '0 missing, 1 extra, 1 changed (e.g. '
        Check 'health line reports missing, extra, and changed' ([string]$line).Contains($want) 'True'
        Check 'health line names the stale subfolder file' ($text.Contains('workstation/desktop-commander-remote/dc-home-preload.cjs')) 'True'
        Check 'health line names the extra file' ($text.Contains('workstation/desktop-commander-remote/extra-file.txt')) 'True'
        Check 'health line does not claim a match' ($text.Contains('Cursor: workstation-core copy matches')) 'False'

        # A PC that uses only the claude.ai synced copy (no command-line copy) is fine, not "not installed".
        $syncedPlugin = Join-Path $userDir '.claude/plugins/synced/acct_1/workstation-core/.claude-plugin'
        New-Item -ItemType Directory -Force -Path $syncedPlugin | Out-Null
        [IO.File]::WriteAllText((Join-Path $syncedPlugin 'plugin.json'), '{"name": "workstation-core"}')
        $text2 = (& pwsh -NoProfile -File $show 2>&1) -join "`n"
        Check 'synced-only PC: Claude Code line is OK' ($text2.Contains('Claude Code: uses the workstation-core copy synced from claude.ai')) 'True'
        Check 'synced-only PC: no not-installed warning' ($text2.Contains('is not installed')) 'False'
        # Turned off in Claude Code: the synced copy does not count, so the warning stays.
        [IO.File]::WriteAllText((Join-Path $userDir '.claude/settings.json'), '{"enabledPlugins": {"workstation-core@synced": false}}')
        $text3 = (& pwsh -NoProfile -File $show 2>&1) -join "`n"
        Check 'synced copy turned off: warning stays' ($text3.Contains('is not installed')) 'True'
    } finally {
        $env:HOME = $savedHome
        $env:USERPROFILE = $savedUser
        $env:LOCALAPPDATA = $savedLocal
        if ($null -eq $savedCache) { Remove-Item Env:CLAUDE_CODE_PLUGIN_CACHE_DIR -ErrorAction SilentlyContinue }
        else { $env:CLAUDE_CODE_PLUGIN_CACHE_DIR = $savedCache }
    }
} finally {
    if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
}

if ($fail) { "FAILED $fail"; exit 1 }
'ALL PASS'
exit 0
