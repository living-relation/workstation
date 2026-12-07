# Prunes uv and npm caches and old Claude logs by age, including WSL user caches. Manual only: it asks how many days to keep.
# Decision D-2026-12-07-prune-caches-manual and D-2026-12-07-prune-uv-and-wsl. No scheduled task. Run it by hand or from the Prune caches shortcut.
# Windows PowerShell 5.1 compatible (also runs under pwsh), ASCII only.
#   uv cache            the first uv on PATH. `uv --no-config cache prune` from an empty temp directory so a pyproject.toml
#                       pin cannot make an older uv exit 2. Prints that uv's path and version. Does not update uv.
#   npm cache           `npm cache verify` when npm is on PATH (no age option; cache dir npm_config_cache, else %LOCALAPPDATA%\npm-cache)
#   Claude Desktop logs %LOCALAPPDATA%\Claude\Logs: rotated *.log copies older than -KeepDays (never a current <name>.log)
#   compaction backups  %USERPROFILE%\.claude\compaction-backups: files older than -KeepDays, then empty folders
#   WSL                 when `wsl -l -q` lists a distro: the same KeepDays in the default distro as the default user
#                       (`wsl.exe -e bash -lc`). uv and npm there when present; old files in ~/.claude/compaction-backups,
#                       ~/.claude-personal/compaction-backups, and ~/.cache/pip. No privilege raise, no package install,
#                       no symlink or mount crossing, and never /mnt. No distro: skip.
# After a real clean it runs the read-only drift checks (health\drift-check.ps1, decision D-2026-12-03-drift-checks); -SkipDrift or
# WORKSTATION_SKIP_DRIFT=1 skips them. A drift failure never changes the exit code.
# Never deletes outside those folders, never follows a junction or symlink, never touches ~\.claude\plugins\.trash.
# -WhatIf lists what it would delete and does not prune. It may run `uv --version` only when a real clean runs.
# A real run appends one summary line to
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
$uvResult = 'not run'; $npmResult = 'not run'; $wslResult = 'not run'
$wslNames = @()
$wslPreviewFailed = $false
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

    # First application on PATH, or $null. Does not run it.
    function Get-WsAppPath([string]$Name) {
        $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($cmd -and $cmd.Source) { return [string]$cmd.Source }
        return $null
    }

    # uv 0.12.0 exits 2 in this repo: pyproject.toml pins required-version ==0.13.0, and uv reads that
    # file from the working directory and its parents. --no-config skips it. A directory outside the
    # repo skips it too, but a child of the repo does not. Use both. Do not update uv or replace a copy.
    function Invoke-WsUvPrune([string]$CacheDir, [string]$UvPath) {
        $uvArgs = @('--no-config', 'cache', 'prune')
        if ($WhatIf) {
            Write-Line ("WOULD run: uv " + ($uvArgs -join ' ') + " (cache $CacheDir; neutral directory; $UvPath)")
            return 'would run'
        }
        $neutral = $null
        $prev = (Get-Location).Path
        $savedNoConfig = $env:UV_NO_CONFIG
        try {
            $neutral = Join-Path ([IO.Path]::GetTempPath()) ('ws-uv-prune-' + [guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Path $neutral -Force | Out-Null
            Set-Location -LiteralPath $neutral
            $env:UV_NO_CONFIG = '1'
            $ver = 'unknown'
            $verOut = & $UvPath --no-config --version 2>&1
            $verCode = $LASTEXITCODE
            if (-not $verCode) {
                $line1 = @($verOut) | Select-Object -First 1
                if ($line1) { $ver = ("$line1").Trim() }
            }
            $null = & $UvPath @uvArgs 2>&1
            $pruneCode = $LASTEXITCODE
            if ($pruneCode -and $pruneCode -ne 0) {
                $script:errors.Add("uv exit $pruneCode ($UvPath, $ver)")
                return "exit $pruneCode ($UvPath, $ver)"
            }
            return "ok ($UvPath, $ver)"
        } catch {
            $script:errors.Add("uv -- $($_.Exception.Message)")
            return 'error'
        } finally {
            if ($null -eq $savedNoConfig) { Remove-Item Env:UV_NO_CONFIG -ErrorAction SilentlyContinue }
            else { $env:UV_NO_CONFIG = $savedNoConfig }
            if ($prev) { Set-Location -LiteralPath $prev }
            if ($neutral) { Remove-Item -LiteralPath $neutral -Recurse -Force -ErrorAction SilentlyContinue }
        }
    }

    # WORKSTATION_WSL_DISTROS, when set (even empty), is the distro list and wsl -l -q is not run.
    # WORKSTATION_WSL_EXE, when set, is the program to run instead of wsl.exe (tests).
    function Get-WsPruneWslDistros {
        if (Test-Path Env:WORKSTATION_WSL_DISTROS) {
            $out = New-Object System.Collections.Generic.List[string]
            foreach ($line in @($env:WORKSTATION_WSL_DISTROS -split "`r?`n")) {
                $n = ([string]$line).Trim()
                if ($n) { [void]$out.Add($n) }
            }
            return ,$out.ToArray()
        }
        $lib = Join-Path (Split-Path -Parent $PSScriptRoot) 'claude-launch\claude-launch-lib.ps1'
        if (-not (Test-Path -LiteralPath $lib -PathType Leaf)) { return ,@() }
        . $lib
        return ,@(Get-WslDistroNames)
    }

    function Get-WsWslExePath {
        if ($env:WORKSTATION_WSL_EXE) { return [string]$env:WORKSTATION_WSL_EXE }
        foreach ($n in @('wsl.exe', 'wsl')) {
            $c = Get-Command $n -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
            if ($c -and $c.Source) { return [string]$c.Source }
        }
        return $null
    }

    function Invoke-WsWslPrune([string]$Mode) {
        $launch = Get-WsWslPruneLaunch -Mode $Mode -KeepDays $KeepDays
        $exe = Get-WsWslExePath
        if (-not $exe) {
            return [pscustomobject]@{ ExitCode = 127; Text = 'WSL_ERROR wsl.exe was not found'; Parsed = (ConvertFrom-WsWslPruneOutput '') }
        }
        try {
            $out = & $exe @($launch.Arguments) 2>&1
            $code = $LASTEXITCODE
            if (-not $code) { $code = 0 }
            $text = (($out | ForEach-Object { "$_" }) -join "`n")
            return [pscustomobject]@{ ExitCode = [int]$code; Text = $text; Parsed = (ConvertFrom-WsWslPruneOutput $text) }
        } catch {
            return [pscustomobject]@{ ExitCode = 1; Text = "WSL_ERROR $($_.Exception.Message)"; Parsed = (ConvertFrom-WsWslPruneOutput '') }
        }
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
    $uvPath = Get-WsAppPath 'uv'
    if ($uvPath) {
        Write-Line ("uv: $uvPath -- uv --no-config cache prune from a neutral directory (no age option; this command does not take a number of days).")
    } else {
        Write-Line 'uv: not on PATH (skipped).'
    }
    Write-Line 'npm: npm cache verify (no age option; this command does not take a number of days).'

    $wslNames = @(Get-WsPruneWslDistros)
    $wslOn = [bool]($wslNames -and (@($wslNames).Count -gt 0))
    if (-not $wslOn) {
        $wslResult = 'skipped (no distro)'
        Write-Line 'WSL: no distro (wsl -l -q listed none); skipped.'
    } else {
        $preview = Invoke-WsWslPrune 'preview'
        if ($preview.ExitCode -ne 0 -or -not $preview.Parsed.Ok) {
            $wslPreviewFailed = $true
            $detail = $preview.Parsed.ErrorText
            if (-not $detail) { $detail = 'preview failed' }
            $errors.Add("wsl preview exit $($preview.ExitCode) ($detail)")
            $wslResult = "preview exit $($preview.ExitCode)"
            Write-Line "WSL: preview failed (exit $($preview.ExitCode)). $detail"
        } else {
            $wslResult = 'preview ok'
            foreach ($wslLine in @(Format-WsWslPreviewLines $preview.Parsed $KeepDays)) {
                if ($wslLine) { Write-Line ([string]$wslLine) }
            }
        }
    }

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
        # Tool caches have no age option. uv is launched so a project pin cannot make an older uv exit 2.
        $uvPathNow = Get-WsAppPath 'uv'
        if (-not $uvPathNow) { $uvResult = 'not on PATH' }
        else { $uvResult = Invoke-WsUvPrune $P.UvCache $uvPathNow }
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
        if ($wslOn -and -not $wslPreviewFailed) {
            if ($WhatIf) {
                Write-Line 'WOULD run: wsl.exe -e bash -lc (default distro user caches, same KeepDays)'
                $wslResult = 'would run'
            } else {
                $ran = Invoke-WsWslPrune 'run'
                $bad = ($ran.ExitCode -ne 0) -or (-not $ran.Parsed.Ok) -or $ran.Parsed.Fail
                $stepBad = $false
                if ($ran.Parsed.UvStatus -like 'exit:*') {
                    $bad = $true; $stepBad = $true
                    $errors.Add("wsl uv $($ran.Parsed.UvStatus) ($($ran.Parsed.UvPath))")
                }
                if ($ran.Parsed.NpmStatus -like 'exit:*') {
                    $bad = $true; $stepBad = $true
                    $errors.Add("wsl npm $($ran.Parsed.NpmStatus) ($($ran.Parsed.NpmPath))")
                }
                if ($bad -and -not $stepBad) {
                    $detail = $ran.Parsed.ErrorText
                    if (-not $detail) { $detail = 'run failed' }
                    $errors.Add("wsl exit $($ran.ExitCode) ($detail)")
                }
                if ($bad) { $wslResult = "exit $($ran.ExitCode)" }
                else {
                    $n = [int]$ran.Parsed.ClaudeCount + [int]$ran.Parsed.PersonalCount + [int]$ran.Parsed.PipCount
                    $wslResult = "ok ($n file(s))"
                }
            }
        }
        $mb = '{0:N1}' -f ($freed / 1MB)
        if ($WhatIf) {
            Write-Line ("WhatIf: would delete $wouldDelete file(s) older than $KeepDays day(s); uv: $uvResult (no age option); npm: $npmResult (no age option); wsl: $wslResult. Nothing was changed.")
        } else {
            $line = ('{0} deleted {1} file(s) ({2} MB) older than {3} day(s); uv: {4} (no age option); npm: {5} (no age option); wsl: {6}; errors: {7}' -f (Get-Date -Format 's'), $deleted, $mb, $KeepDays, $uvResult, $npmResult, $wslResult, $errors.Count)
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
if ($errors.Count) { $exitCode = 1 }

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
