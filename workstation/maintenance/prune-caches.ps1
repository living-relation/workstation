# Prunes the uv and npm caches and old Claude logs by age. Manual only: it asks how many days to keep.
# Decision D-2026-12-07-prune-caches-manual. No scheduled task. Run it by hand or from the Prune caches shortcut.
# Windows PowerShell 5.1 compatible (also runs under pwsh), ASCII only.
#   uv cache            `uv cache prune` when uv is on PATH (no age option; cache dir UV_CACHE_DIR, else %LOCALAPPDATA%\uv\cache)
#   npm cache           `npm cache verify` when npm is on PATH (no age option; cache dir npm_config_cache, else %LOCALAPPDATA%\npm-cache)
#   Claude Desktop logs %LOCALAPPDATA%\Claude\Logs: rotated *.log copies older than -KeepDays (never a current <name>.log)
#   compaction backups  %USERPROFILE%\.claude\compaction-backups: files older than -KeepDays, then empty folders
# After a real clean it runs the read-only drift checks (health\drift-check.ps1, decision D-2026-12-03-drift-checks); -SkipDrift or
# WORKSTATION_SKIP_DRIFT=1 skips them. A drift failure never changes the exit code.
# Never deletes outside those folders, never follows a junction or symlink, never touches ~\.claude\plugins\.trash.
# -WhatIf lists what it would delete and runs nothing. A real run appends one summary line to
# %LOCALAPPDATA%\Workstation\logs\prune-caches.log (last 200 lines kept). A failed prune step exits 1.
#   powershell -NoProfile -ExecutionPolicy Bypass -File prune-caches.ps1 [-KeepDays <days>] [-Yes] [-WhatIf] [-SkipDrift]
[CmdletBinding()]
param(
    [int]$KeepDays,
    [switch]$Yes,
    [switch]$WhatIf,
    [switch]$SkipDrift
)
$ErrorActionPreference = 'Continue'
$errors = New-Object System.Collections.Generic.List[string]
$deleted = 0; $wouldDelete = 0; $freed = [long]0
$uvResult = 'not run'; $npmResult = 'not run'
$exitCode = 0
$runDrift = $false

function Write-Line([string]$Text) { [Console]::Out.WriteLine($Text) }

# Reads one answer. A redirected stdin (a test pipe) is read a line at a time. A console uses Read-Host.
# $null means there is no more input.
function Read-Answer([string]$Prompt) {
    try {
        if ([Console]::IsInputRedirected) {
            Write-Line $Prompt
            $line = [Console]::In.ReadLine()
        } else {
            $line = Read-Host $Prompt
        }
    } catch { return $null }
    if ($null -eq $line) { return $null }
    return ([string]$line).Trim()
}

# No silent default. A bad answer is asked again. End of input exits 1.
function Read-KeepDays {
    while ($true) {
        $raw = Read-Answer 'How many days of data to keep?'
        if ($null -eq $raw) {
            Write-Line 'KeepDays was not given and no answer was entered. Pass -KeepDays <days>.'
            exit 1
        }
        $n = 0
        if ($raw -match '^\d+$' -and [int]::TryParse($raw, [ref]$n) -and $n -ge 0) { return $n }
        Write-Line 'Enter a whole number, 0 or more.'
    }
}

try {
    . (Join-Path $PSScriptRoot 'prune-lib.ps1')
    if ($PSBoundParameters.ContainsKey('KeepDays')) {
        if ($KeepDays -lt 0) { Write-Line 'KeepDays must be a whole number, 0 or more.'; exit 1 }
    } else { $KeepDays = Read-KeepDays }
    $P = Get-WsPrunePaths
    $cutoff = (Get-Date).AddDays(-$KeepDays)
    $sep = [IO.Path]::DirectorySeparatorChar

    function Invoke-Tool([string]$Name, [string[]]$ToolArgs, [string]$CacheDir) {
        $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cmd) { return 'not on PATH' }
        if ($WhatIf) { Write-Line ("WOULD run: $Name " + ($ToolArgs -join ' ') + " (cache $CacheDir)"); return 'would run' }
        try {
            $null = & $cmd.Source @ToolArgs 2>&1
            if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { $script:errors.Add("$Name exit $LASTEXITCODE"); return "exit $LASTEXITCODE" }
            return 'ok'
        } catch { $script:errors.Add("$Name -- $($_.Exception.Message)"); return 'error' }
    }

    # Files inside $Root, older than the cutoff, never outside $Root. Junctions are already skipped by the caller.
    function Select-OldFiles([string]$Root, $Files) {
        $picked = New-Object System.Collections.Generic.List[object]
        if (-not $Root) { return @() }
        $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd($sep)
        foreach ($f in $Files) {
            if ($f.LastWriteTime -ge $cutoff) { continue }
            $full = [IO.Path]::GetFullPath($f.FullName)
            if (-not $full.StartsWith($rootFull + $sep, [StringComparison]::OrdinalIgnoreCase)) { continue }
            $picked.Add($f)
        }
        return @($picked.ToArray())
    }

    function Get-ListedBytes($Files) {
        $sum = [long]0
        foreach ($f in $Files) { $sum += [long]$f.Length }
        return $sum
    }

    function Remove-ListedFiles([string]$Root, $Files) {
        $rootFull = [IO.Path]::GetFullPath($Root).TrimEnd($sep)
        foreach ($f in $Files) {
            $full = [IO.Path]::GetFullPath($f.FullName)
            if (-not $full.StartsWith($rootFull + $sep, [StringComparison]::OrdinalIgnoreCase)) { continue }
            if ($WhatIf) { Write-Line "WOULD delete $full"; $script:wouldDelete++; continue }
            try {
                $len = [long]$f.Length
                Remove-Item -LiteralPath $full -Force -ErrorAction Stop
                $script:deleted++; $script:freed += $len
            } catch { $script:errors.Add("delete $full -- $($_.Exception.Message)") }
        }
    }

    $logFiles = @()
    if (Test-Path -LiteralPath $P.ClaudeLogs -PathType Container) {
        $logFiles = @(Select-OldFiles $P.ClaudeLogs @(Get-WsFilesNoLinks $P.ClaudeLogs | Where-Object { Test-WsRotatedLog $_.Name }))
    }
    $cb = $P.CompactionBackups
    $cbOk = $false
    $cbFiles = @()
    if ((Test-Path -LiteralPath $cb -PathType Container) -and -not ((Get-Item -LiteralPath $cb -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        $cbOk = $true
        $cbFiles = @(Select-OldFiles $cb @(Get-WsFilesNoLinks $cb -Recurse))
    }

    Write-Line ("Keeping $KeepDays day(s).")
    Write-Line ("Claude Desktop logs: $($logFiles.Count) file(s), $(Format-WsBytes (Get-ListedBytes $logFiles)), older than $KeepDays day(s) (rotated copies only).")
    Write-Line ("Compaction backups: $($cbFiles.Count) file(s), $(Format-WsBytes (Get-ListedBytes $cbFiles)), older than $KeepDays day(s).")
    Write-Line 'uv: uv cache prune (no age option; this command does not take a number of days).'
    Write-Line 'npm: npm cache verify (no age option; this command does not take a number of days).'

    $proceed = $true
    if ((-not $WhatIf) -and (-not $Yes)) {
        $ans = Read-Answer 'Clean these? [y/N]'
        if ($null -eq $ans) { $ans = '' }
        $low = $ans.ToLowerInvariant()
        if ($low -ne 'y' -and $low -ne 'yes') {
            Write-Line 'Nothing was changed.'
            $proceed = $false
        }
    }

    if ($proceed) {
        $runDrift = $true
        # Tool caches have no age option. The commands above are the whole clean for those two.
        $uvResult = Invoke-Tool 'uv' @('cache', 'prune') $P.UvCache
        $npmResult = Invoke-Tool 'npm' @('cache', 'verify') $P.NpmCache
        if ($logFiles.Count) { Remove-ListedFiles $P.ClaudeLogs $logFiles }
        if ($cbOk) {
            if ($cbFiles.Count) { Remove-ListedFiles $cb $cbFiles }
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
        $mb = '{0:N1}' -f ($freed / 1MB)
        if ($WhatIf) {
            Write-Line ("WhatIf: would delete $wouldDelete file(s) older than $KeepDays day(s); uv: $uvResult (no age option); npm: $npmResult (no age option). Nothing was changed.")
        } else {
            $line = ('{0} deleted {1} file(s) ({2} MB) older than {3} day(s); uv: {4} (no age option); npm: {5} (no age option); errors: {6}' -f (Get-Date -Format 's'), $deleted, $mb, $KeepDays, $uvResult, $npmResult, $errors.Count)
            if ($errors.Count) { $line += ' (' + (($errors | Select-Object -First 3) -join ' | ') + ')' }
            Write-Line $line
            try {
                if ($P -and $P.LogDir) {
                    New-Item -ItemType Directory -Path $P.LogDir -Force -ErrorAction Stop | Out-Null
                    $old = @(); if (Test-Path -LiteralPath $P.LogFile) { $old = @(Get-Content -LiteralPath $P.LogFile -ErrorAction SilentlyContinue) }
                    $keep = @($old + $line | Select-Object -Last 200)
                    [IO.File]::WriteAllLines($P.LogFile, [string[]]$keep, (New-Object Text.UTF8Encoding $false))
                }
            } catch {
                $msg = "prune-caches: could not write the summary: $($_.Exception.Message)"
                Write-Line $msg
                $errors.Add($msg)
            }
        }
    }
} catch {
    $msg = $_.Exception.Message
    Write-Line "prune-caches: $msg"
    $errors.Add($msg)
    $exitCode = 1
}
if ((-not $WhatIf) -and $errors.Count) { $exitCode = 1 }

# Drift checks (read-only). A drift failure never changes the exit code.
if ($runDrift) {
    try {
        $driftScript = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'health') 'drift-check.ps1'
        if ($SkipDrift -or $env:WORKSTATION_SKIP_DRIFT) { }
        elseif (-not (Test-Path -LiteralPath $driftScript -PathType Leaf)) { Write-Line "drift: not run (not found: $driftScript)" }
        elseif ($WhatIf) { Write-Line "WOULD run: drift checks ($driftScript)" }
        else {
            $shell = (Get-Process -Id $PID).Path
            if (-not $shell) { $shell = 'powershell' }
            $driftOut = @(& $shell -NoProfile -ExecutionPolicy Bypass -File $driftScript 2>&1)
            Write-Line (($driftOut | Select-Object -Last 1) -as [string])
        }
    } catch { Write-Line "drift: could not run: $($_.Exception.Message)" }
}
exit $exitCode
