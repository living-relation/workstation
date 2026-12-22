# Files the Cursor plugin copy includes. install-plugins.ps1 copies these; the health check hashes the same set.
# Windows PowerShell 5.1 compatible. ASCII-only. Read-only: it lists and hashes, it does not copy.
# The skip names are top-level, the same names as the one-liner in README.md and INSTALL.md.
# In a git clone only top-level names that git tracks are copied, so stray folders in the clone
# (agent worktrees, a folder another program dropped there) never reach the Cursor copy.
# Nested skips (agent worktrees under .claude) are dropped from the copy and from the health check.

function Get-WsCursorCopySkipNames {
    '.git'
    '.venv'
    '.tools'
    '.worktrees'
    'local.toml'
    '.source-commit'  # stamp written by hooks/cursor-copy-refresh.py (D-2026-12-18-cursor-copy-refresh)
}

function Get-WsCursorCopySkipNested {
    '.claude/worktrees'
}

# Folder names skipped at any depth, in the health check compare only: Python writes __pycache__ next to any
# script it runs in the clone (git ignores it), so the clone has .pyc files a fresh Cursor copy never gets.
function Get-WsCursorCopySkipAnyDir {
    '__pycache__'
}

function Get-WsCursorCopyTrackedTopNames {
    param([Parameter(Mandatory = $true)][string]$Root)
    if (-not (Test-Path -LiteralPath (Join-Path $Root '.git'))) { return $null }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $null }
    $lines = @(& git -C $Root ls-files 2>$null)
    if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { return $null }
    $names = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($line in $lines) {
        $text = ([string]$line).Trim('"')
        if ($text) { [void]$names.Add(($text -split '/')[0]) }
    }
    return ,$names
}

# Every file git tracks in a clone (forward slashes, case-insensitive), or $null when Root is not a git clone.
function Get-WsCursorCopyTrackedFiles {
    param([Parameter(Mandatory = $true)][string]$Root)
    if (-not (Test-Path -LiteralPath (Join-Path $Root '.git'))) { return $null }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $null }
    $lines = @(& git -C $Root -c core.quotepath=off ls-files 2>$null)
    if ($LASTEXITCODE -ne 0 -or $lines.Count -eq 0) { return $null }
    $set = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($line in $lines) { $t = ([string]$line).Trim('"'); if ($t) { [void]$set.Add($t) } }
    return ,$set
}

function Get-WsCursorCopyTopLevel {
    param([Parameter(Mandatory = $true)][string]$Root)
    if (-not (Test-Path -LiteralPath $Root -PathType Container)) { return }
    $skip = @(Get-WsCursorCopySkipNames)
    $tracked = Get-WsCursorCopyTrackedTopNames -Root $Root
    Get-ChildItem -Force -LiteralPath $Root | Where-Object {
        ($skip -notcontains $_.Name) -and (($null -eq $tracked) -or $tracked.Contains($_.Name))
    }
}

function Remove-WsCursorCopyNested {
    param([Parameter(Mandatory = $true)][string]$Dest)
    foreach ($rel in @(Get-WsCursorCopySkipNested)) {
        $path = Join-Path $Dest ($rel -replace '/', [IO.Path]::DirectorySeparatorChar)
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force }
    }
}

function Get-WsSha256Hex([string]$Path) {
    $sha = $null
    $stream = $null
    try {
        $sha = [System.Security.Cryptography.SHA256]::Create()
        $stream = New-Object System.IO.FileStream -ArgumentList @(
            $Path,
            [System.IO.FileMode]::Open,
            [System.IO.FileAccess]::Read,
            [System.IO.FileShare]::ReadWrite)
        $hash = $sha.ComputeHash($stream)
        return ([System.BitConverter]::ToString($hash)).Replace('-', '')
    } catch {
        return $null
    } finally {
        if ($stream) { $stream.Dispose() }
        if ($sha) { $sha.Dispose() }
    }
}

# Relative path (forward slashes) -> full path. Skipped top-level names are absent.
# The dictionary sits on .Files. Returning the dictionary itself would enumerate it.
function Get-WsCursorCopyFileMap {
    param([Parameter(Mandatory = $true)][string]$Root)
    $map = New-Object 'System.Collections.Generic.Dictionary[string,string]' ([System.StringComparer]::OrdinalIgnoreCase)
    if ($Root -and (Test-Path -LiteralPath $Root -PathType Container)) {
        $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd('\', '/')
        $nestedSkip = @(Get-WsCursorCopySkipNested)
        $anySkip = @(Get-WsCursorCopySkipAnyDir)
        foreach ($item in @(Get-WsCursorCopyTopLevel -Root $rootFull)) {
            $files = @()
            if ($item.PSIsContainer) {
                $files = @(Get-ChildItem -LiteralPath $item.FullName -Force -Recurse -File)
            } else {
                $files = @($item)
            }
            foreach ($f in $files) {
                $full = [string]$f.FullName
                if (-not $full.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) { continue }
                $rel = $full.Substring($rootFull.Length).TrimStart('\', '/').Replace('\', '/')
                if (-not $rel) { continue }
                $nested = $false
                foreach ($n in $nestedSkip) {
                    if ($rel.StartsWith($n + '/', [System.StringComparison]::OrdinalIgnoreCase)) { $nested = $true; break }
                }
                if (-not $nested) {
                    foreach ($seg in ($rel -split '/')) { if ($anySkip -contains $seg) { $nested = $true; break } }
                }
                if (-not $nested) { $map[$rel] = $full }
            }
        }
    }
    return [pscustomobject]@{ Files = $map }
}

function Compare-WsCursorCopies {
    param(
        [Parameter(Mandatory = $true)][string]$SourceRoot,
        [Parameter(Mandatory = $true)][string]$DestRoot
    )
    $src = (Get-WsCursorCopyFileMap -Root $SourceRoot).Files
    $dst = (Get-WsCursorCopyFileMap -Root $DestRoot).Files
    # A git clone also holds files git does not track (a local settings file, editor or test leftovers). A fresh
    # Cursor copy from main never has them, and a copy made from this clone may: leave them out on both sides.
    # A file only the copy has (one deleted from the repo) still counts as extra.
    $tracked = Get-WsCursorCopyTrackedFiles -Root $SourceRoot
    if ($null -ne $tracked) {
        foreach ($k in @($src.Keys)) {
            if (-not $tracked.Contains($k)) { [void]$src.Remove($k); [void]$dst.Remove($k) }
        }
    }
    $missing = New-Object 'System.Collections.Generic.List[string]'
    $extra = New-Object 'System.Collections.Generic.List[string]'
    $changed = New-Object 'System.Collections.Generic.List[string]'
    foreach ($rel in $src.Keys) {
        if (-not $dst.ContainsKey($rel)) { [void]$missing.Add($rel); continue }
        $same = $false
        try {
            # -Force so a dotfile (hidden on Linux) is still measured. Without it, every
            # dotfile looks changed and a stale copy can hide among the noise.
            $sa = (Get-Item -LiteralPath $src[$rel] -Force).Length
            $sb = (Get-Item -LiteralPath $dst[$rel] -Force).Length
            # Different length is different content. Same length still needs a hash
            # (a stale file can be the same size).
            if ($sa -eq $sb) {
                $ha = Get-WsSha256Hex $src[$rel]
                $hb = Get-WsSha256Hex $dst[$rel]
                if ($ha -and $hb -and ($ha -eq $hb)) { $same = $true }
            }
        } catch {
            $same = $false
        }
        if (-not $same) { [void]$changed.Add($rel) }
    }
    foreach ($rel in $dst.Keys) {
        if (-not $src.ContainsKey($rel)) { [void]$extra.Add($rel) }
    }
    Sort-WsStringList $missing
    Sort-WsStringList $extra
    Sort-WsStringList $changed
    return [pscustomobject]@{
        Compared = [int]$src.Count
        Missing  = $missing
        Extra    = $extra
        Changed  = $changed
    }
}

function Sort-WsStringList {
    param($Items)
    if (-not $Items -or $Items.Count -lt 2) { return }
    $arr = $Items.ToArray()
    [Array]::Sort($arr, [System.StringComparer]::Ordinal)
    $Items.Clear()
    foreach ($s in $arr) { [void]$Items.Add($s) }
}

function Format-WsCursorCopyDiff {
    param($Result)
    $samples = New-Object 'System.Collections.Generic.List[string]'
    $groups = New-Object System.Collections.ArrayList
    [void]$groups.Add($Result.Changed)
    [void]$groups.Add($Result.Missing)
    [void]$groups.Add($Result.Extra)
    foreach ($list in $groups) {
        foreach ($p in $list) {
            if ($samples.Count -ge 3) { break }
            if ($p -and -not $samples.Contains([string]$p)) { [void]$samples.Add([string]$p) }
        }
        if ($samples.Count -ge 3) { break }
    }
    $eg = ''
    if ($samples.Count -gt 0) { $eg = ' (e.g. ' + ($samples -join ', ') + ')' }
    $line = 'Cursor: workstation-core copy differs from this clone: {0} missing, {1} extra, {2} changed{3}. Run install-plugins.cmd, then fully quit and reopen Cursor'
    return ($line -f $Result.Missing.Count, $Result.Extra.Count, $Result.Changed.Count, $eg)
}
