# Prunes the uv and npm caches and old Claude logs by age; run weekly by the Workstation-PruneCaches task.
# Decision D-2026-11-28-maintenance-auto-prune. install.ps1 registers that per-user task (weekly, and 15 min after
# sign-in); also safe to run by hand.
# Windows PowerShell 5.1 compatible (also runs under pwsh), ASCII only.
#   uv cache            `uv cache prune` when uv is on PATH (cache dir UV_CACHE_DIR, else %LOCALAPPDATA%\uv\cache)
#   npm cache           `npm cache verify` when npm is on PATH (cache dir npm_config_cache, else %LOCALAPPDATA%\npm-cache)
#   Claude Desktop logs %LOCALAPPDATA%\Claude\Logs: rotated *.log copies older than -MaxAgeDays (never a current <name>.log)
#   compaction backups  %USERPROFILE%\.claude\compaction-backups: files older than -MaxAgeDays, then empty folders
# After pruning it runs the read-only drift checks (health\drift-check.ps1, decision D-2026-12-03-drift-checks); -SkipDrift or
# WORKSTATION_SKIP_DRIFT=1 skips them. A drift failure never changes the exit code.
# Never deletes outside those folders, never follows a junction or symlink, never touches ~\.claude\plugins\.trash.
# -WhatIf lists what it would delete and runs nothing. A real run appends one summary line to
# %LOCALAPPDATA%\Workstation\logs\prune-caches.log (last 200 lines kept). Always exits 0.
#   powershell -NoProfile -ExecutionPolicy Bypass -File prune-caches.ps1 [-MaxAgeDays 30] [-WhatIf] [-SkipDrift]
[CmdletBinding()]
param(
    [int]$MaxAgeDays = 30,
    [switch]$WhatIf,
    [switch]$SkipDrift
)
$ErrorActionPreference = 'Continue'
$errors = New-Object System.Collections.Generic.List[string]
$deleted = 0; $wouldDelete = 0; $freed = [long]0
$uvResult = 'not run'; $npmResult = 'not run'
try {
    . (Join-Path $PSScriptRoot 'prune-lib.ps1')
    if ($MaxAgeDays -lt 1) { $MaxAgeDays = 1 }
    $P = Get-WsPrunePaths
    $cutoff = (Get-Date).AddDays(-$MaxAgeDays)
    $sep = [IO.Path]::DirectorySeparatorChar

    function Invoke-Tool([string]$Name, [string[]]$ToolArgs, [string]$CacheDir) {
        $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cmd) { return 'not on PATH' }
        if ($WhatIf) { Write-Output ("WOULD run: $Name " + ($ToolArgs -join ' ') + " (cache $CacheDir)"); return 'would run' }
        try {
            $null = & $cmd.Source @ToolArgs 2>&1
            if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { $script:errors.Add("$Name exit $LASTEXITCODE"); return "exit $LASTEXITCODE" }
            return 'ok'
        } catch { $script:errors.Add("$Name -- $($_.Exception.Message)"); return 'error' }
    }

    # Deletes the files in $Files that sit inside $Root and are older than the cutoff.
    function Remove-OldFiles([string]$Root, $Files) {
        $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd($sep)
        foreach ($f in $Files) {
            if ($f.LastWriteTime -ge $cutoff) { continue }
            $full = [IO.Path]::GetFullPath($f.FullName)
            if (-not $full.StartsWith($rootFull + $sep, [StringComparison]::OrdinalIgnoreCase)) { continue }
            if ($WhatIf) { Write-Output "WOULD delete $full"; $script:wouldDelete++; continue }
            try {
                $len = [long]$f.Length
                Remove-Item -LiteralPath $full -Force -ErrorAction Stop
                $script:deleted++; $script:freed += $len
            } catch { $script:errors.Add("delete $full -- $($_.Exception.Message)") }
        }
    }

    # 1. Tool caches: the tools prune their own caches (env vars above pick the folder).
    $uvResult = Invoke-Tool 'uv' @('cache', 'prune') $P.UvCache
    $npmResult = Invoke-Tool 'npm' @('cache', 'verify') $P.NpmCache

    # 2. Claude Desktop logs: rotated copies only, top level only.
    if (Test-Path -LiteralPath $P.ClaudeLogs -PathType Container) {
        $logs = @(Get-WsFilesNoLinks $P.ClaudeLogs | Where-Object { Test-WsRotatedLog $_.Name })
        Remove-OldFiles $P.ClaudeLogs $logs
    }

    # 3. Compaction backups: old files anywhere below, then empty subfolders (not .state, not the root).
    $cb = $P.CompactionBackups
    if ((Test-Path -LiteralPath $cb -PathType Container) -and -not ((Get-Item -LiteralPath $cb -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        Remove-OldFiles $cb @(Get-WsFilesNoLinks $cb -Recurse)
        if (-not $WhatIf) {
            $cbFull = [IO.Path]::GetFullPath($cb).TrimEnd($sep)
            $dirs = New-Object System.Collections.Generic.List[string]
            $stack = New-Object System.Collections.Generic.Stack[string]
            $stack.Push($cbFull)
            while ($stack.Count -gt 0) {
                $d = $stack.Pop()
                foreach ($i in @(Get-ChildItem -LiteralPath $d -Directory -Force -ErrorAction SilentlyContinue)) {
                    if ($i.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
                    $dirs.Add($i.FullName); $stack.Push($i.FullName)
                }
            }
            foreach ($d in @($dirs | Sort-Object { $_.Length } -Descending)) {
                if ((Split-Path $d -Leaf) -eq '.state') { continue }
                if (-not ([IO.Path]::GetFullPath($d)).StartsWith($cbFull + $sep, [StringComparison]::OrdinalIgnoreCase)) { continue }
                if (@(Get-ChildItem -LiteralPath $d -Force -ErrorAction SilentlyContinue).Count -eq 0) {
                    try { Remove-Item -LiteralPath $d -Force -ErrorAction Stop } catch { $errors.Add("remove folder $d -- $($_.Exception.Message)") }
                }
            }
        }
    }
} catch { $errors.Add($_.Exception.Message) }

try {
    $mb = '{0:N1}' -f ($freed / 1MB)
    if ($WhatIf) {
        Write-Output ("WhatIf: would delete $wouldDelete file(s) older than $MaxAgeDays day(s); uv: $uvResult; npm: $npmResult. Nothing was changed.")
    } else {
        $line = ('{0} deleted {1} file(s) ({2} MB) older than {3} day(s); uv: {4}; npm: {5}; errors: {6}' -f (Get-Date -Format 's'), $deleted, $mb, $MaxAgeDays, $uvResult, $npmResult, $errors.Count)
        if ($errors.Count) { $line += ' (' + (($errors | Select-Object -First 3) -join ' | ') + ')' }
        Write-Output $line
        if ($P -and $P.LogDir) {
            New-Item -ItemType Directory -Path $P.LogDir -Force -ErrorAction Stop | Out-Null
            $old = @(); if (Test-Path -LiteralPath $P.LogFile) { $old = @(Get-Content -LiteralPath $P.LogFile -ErrorAction SilentlyContinue) }
            $keep = @($old + $line | Select-Object -Last 200)
            [IO.File]::WriteAllLines($P.LogFile, [string[]]$keep, (New-Object Text.UTF8Encoding $false))
        }
    }
} catch { Write-Output "prune-caches: could not write the summary: $($_.Exception.Message)" }

# Drift checks (read-only; decision D-2026-12-03-drift-checks). Run in a child process so nothing it does can change this exit code.
try {
    $driftScript = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'health') 'drift-check.ps1'
    if ($SkipDrift -or $env:WORKSTATION_SKIP_DRIFT) { }
    elseif (-not (Test-Path -LiteralPath $driftScript -PathType Leaf)) { Write-Output "drift: not run (not found: $driftScript)" }
    elseif ($WhatIf) { Write-Output "WOULD run: drift checks ($driftScript)" }
    else {
        $shell = (Get-Process -Id $PID).Path
        if (-not $shell) { $shell = 'powershell' }
        $driftOut = @(& $shell -NoProfile -ExecutionPolicy Bypass -File $driftScript 2>&1)
        Write-Output (($driftOut | Select-Object -Last 1) -as [string])
    }
} catch { Write-Output "drift: could not run: $($_.Exception.Message)" }
exit 0
