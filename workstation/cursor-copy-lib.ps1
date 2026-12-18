# Files the Cursor plugin copy includes. install-plugins.ps1 copies these; the health check hashes the same set.
# Windows PowerShell 5.1 compatible. ASCII-only. Read-only: it lists and hashes, it does not copy.
# The skip names are top-level only, the same names as the one-liner in README.md and INSTALL.md.

function Get-WsCursorCopySkipNames {
    '.git'
    '.venv'
    '.tools'
    'local.toml'
    '.source-commit'  # stamp written by hooks/cursor-copy-refresh.py (D-2026-12-18-cursor-copy-refresh)
}

function Get-WsCursorCopyTopLevel {
    param([Parameter(Mandatory = $true)][string]$Root)
    if (-not (Test-Path -LiteralPath $Root -PathType Container)) { return }
    $skip = @(Get-WsCursorCopySkipNames)
    Get-ChildItem -Force -LiteralPath $Root | Where-Object { $skip -notcontains $_.Name }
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
                if ($rel) { $map[$rel] = $full }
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
