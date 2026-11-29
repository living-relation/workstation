# Shared paths and size helpers for cache pruning (prune-caches.ps1 and the Health check). Read-only.
# Dot-sourced by maintenance\prune-caches.ps1 and health\workstation-common.ps1. Windows PowerShell 5.1, ASCII only.
# Folders (decision D-2026-11-28-maintenance-auto-prune):
#   uv cache            UV_CACHE_DIR, else %LOCALAPPDATA%\uv\cache            (pruned by `uv cache prune`)
#   npm cache           npm_config_cache, else %LOCALAPPDATA%\npm-cache        (checked by `npm cache verify`)
#   Claude Desktop logs %LOCALAPPDATA%\Claude\Logs                             (rotated *.log copies only)
#   compaction backups  %USERPROFILE%\.claude\compaction-backups               (files older than -MaxAgeDays)
# %USERPROFILE%\.claude\plugins\.trash is never touched (Claude Code cleans it).
$WsPruneTaskName = 'Workstation-PruneCaches'

function Get-WsPrunePaths {
    $userHome = $env:USERPROFILE
    if (-not $userHome) { $userHome = $HOME }
    $local = $env:LOCALAPPDATA
    if (-not $local) { $local = Join-Path (Join-Path $userHome 'AppData') 'Local' }
    $uv = $env:UV_CACHE_DIR
    if (-not $uv) { $uv = Join-Path (Join-Path $local 'uv') 'cache' }
    $npm = $env:npm_config_cache
    if (-not $npm) { $npm = $env:NPM_CONFIG_CACHE }
    if (-not $npm) { $npm = Join-Path $local 'npm-cache' }
    $logDir = Join-Path (Join-Path $local 'Workstation') 'logs'
    return [pscustomobject]@{
        UserHome          = $userHome
        LocalAppData      = $local
        UvCache           = $uv
        NpmCache          = $npm
        ClaudeLogs        = Join-Path (Join-Path $local 'Claude') 'Logs'
        CompactionBackups = Join-Path (Join-Path $userHome '.claude') 'compaction-backups'
        LogDir            = $logDir
        LogFile           = Join-Path $logDir 'prune-caches.log'
    }
}

# A rotated log copy: main.old.log, main.log.1, main.1.log, main.log.old. A plain <name>.log (the current log) is not.
function Test-WsRotatedLog([string]$Name) {
    return ($Name -match '(?i)(\.old\.log|\.log\.\d+|\.\d+\.log|\.log\.old)$')
}

# Files under $Dir, never following a junction or symlink. -Recurse walks subfolders. Wrap calls in @().
function Get-WsFilesNoLinks([string]$Dir, [switch]$Recurse) {
    $out = New-Object System.Collections.Generic.List[object]
    if (-not $Dir -or -not (Test-Path -LiteralPath $Dir -PathType Container)) { return @() }
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($Dir)
    while ($stack.Count -gt 0) {
        $d = $stack.Pop()
        $items = @(Get-ChildItem -LiteralPath $d -Force -ErrorAction SilentlyContinue)
        foreach ($i in $items) {
            if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            if ($i.PSIsContainer) { if ($Recurse) { $stack.Push($i.FullName) } }
            else { $out.Add($i) }
        }
    }
    return $out.ToArray()
}

# Size in bytes of everything under $Dir (links not followed); $null when the folder does not exist.
# Uses DirectoryInfo directly: a large uv cache has many files and Get-ChildItem is slow there.
function Get-WsFolderBytes([string]$Dir) {
    if (-not $Dir -or -not (Test-Path -LiteralPath $Dir -PathType Container)) { return $null }
    $sum = [long]0
    $stack = New-Object System.Collections.Generic.Stack[System.IO.DirectoryInfo]
    $stack.Push((New-Object System.IO.DirectoryInfo $Dir))
    while ($stack.Count -gt 0) {
        $d = $stack.Pop()
        $entries = @()
        try { $entries = $d.GetFileSystemInfos() } catch { continue }
        foreach ($e in $entries) {
            if ($e.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
            if ($e -is [System.IO.DirectoryInfo]) { $stack.Push($e) } else { $sum += [long]$e.Length }
        }
    }
    return $sum
}

function Format-WsBytes($Bytes) {
    if ($null -eq $Bytes) { return 'missing' }
    $b = [double]$Bytes
    if ($b -ge 1GB) { return ('{0:N1} GB' -f ($b / 1GB)) }
    if ($b -ge 1MB) { return ('{0:N1} MB' -f ($b / 1MB)) }
    if ($b -ge 1KB) { return ('{0:N0} KB' -f ($b / 1KB)) }
    return ('{0:N0} B' -f $b)
}
