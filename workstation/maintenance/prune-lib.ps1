# Shared paths, size helpers, and the WSL prune command for cache pruning. Read-only.
# Dot-sourced by maintenance\prune-caches.ps1 and health\workstation-common.ps1. Windows PowerShell 5.1, ASCII only.
# Folders (decision D-2026-11-28-maintenance-auto-prune):
#   uv cache            UV_CACHE_DIR, else %LOCALAPPDATA%\uv\cache            (pruned by `uv cache prune`)
#   npm cache           npm_config_cache, else %LOCALAPPDATA%\npm-cache        (checked by `npm cache verify`)
#   Claude Desktop logs %LOCALAPPDATA%\Claude\Logs                             (rotated *.log copies only)
#   compaction backups  %USERPROFILE%\.claude\compaction-backups               (files older than -KeepDays)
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

# Quiet-list names are one token (Ubuntu, Ubuntu-22.04). wsl -l -q prints a sentence when nothing
# is installed; that sentence is not a distro. '-' means none: an empty value does not reach a
# child process on Windows, so tests pass '-' instead.
function Select-WsWslDistroNames($Names) {
    $out = New-Object System.Collections.Generic.List[string]
    $pending = New-Object System.Collections.Generic.List[object]
    foreach ($item in @($Names)) {
        if ($null -eq $item) { continue }
        if ($item -is [System.Array]) { foreach ($inner in @($item)) { [void]$pending.Add($inner) } }
        else { [void]$pending.Add($item) }
    }
    foreach ($item in $pending) {
        if ($null -eq $item) { continue }
        foreach ($line in @(([string]$item) -split "`r?`n")) {
            $n = $line.Trim()
            if (-not $n -or $n -eq '-') { continue }
            if ($n -match '^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$') { [void]$out.Add($n) }
        }
    }
    # One name per pipeline object. Nothing is written when the list is empty, so @() has count 0.
    if ($out.Count -gt 0) { return $out.ToArray() }
}

function Format-WsBytes($Bytes) {
    if ($null -eq $Bytes) { return 'missing' }
    $b = [double]$Bytes
    if ($b -ge 1GB) { return ('{0:N1} GB' -f ($b / 1GB)) }
    if ($b -ge 1MB) { return ('{0:N1} MB' -f ($b / 1MB)) }
    if ($b -ge 1KB) { return ('{0:N0} KB' -f ($b / 1KB)) }
    return ('{0:N0} B' -f $b)
}

# Bash for the default WSL distro, run as the default user. Mode is preview or run.
# KeepDays is a non-negative whole number. The script does not raise privileges, does not install
# packages, does not follow symlinks, does not cross a mount point, and does not enter /mnt.
function Get-WsWslPruneBash([string]$Mode, [int]$KeepDays) {
    if ($Mode -ne 'preview' -and $Mode -ne 'run') { throw 'WSL prune mode must be preview or run.' }
    if ($KeepDays -lt 0) { throw 'KeepDays must be 0 or more.' }
    $bash = @'
unset CDPATH
set -u
set -o pipefail
MODE='__MODE__'
DAYS=__DAYS__
if [ -z "${HOME:-}" ]; then
  echo 'WSL_ERROR home is empty'
  exit 1
fi
case $HOME in
  */) HOME=${HOME%/} ;;
esac
if [ -L "$HOME" ]; then
  echo 'WSL_ERROR home is a symlink'
  exit 1
fi
case $HOME in
  /mnt|/mnt/*)
    echo 'WSL_ERROR home is under /mnt'
    exit 1
    ;;
esac
cd "$HOME" || { echo 'WSL_ERROR cannot enter home'; exit 1; }
case $PWD in
  /mnt|/mnt/*)
    echo 'WSL_ERROR home is under /mnt'
    exit 1
    ;;
esac
if ! command -v date >/dev/null 2>&1 || ! command -v find >/dev/null 2>&1 || ! command -v awk >/dev/null 2>&1; then
  echo 'WSL_ERROR date, find, or awk is missing'
  exit 1
fi
now=$(date -u +%s) || { echo 'WSL_ERROR date failed'; exit 1; }
cutoff_epoch=$((now - DAYS * 86400))
cutoff=$(date -u -d "@$cutoff_epoch" '+%Y-%m-%dT%H:%M:%S') || { echo 'WSL_ERROR date failed'; exit 1; }
neutral=/tmp
if [ -L /tmp ] || [ ! -d /tmp ]; then
  neutral=$HOME
fi
case $neutral in
  /mnt|/mnt/*) neutral=$HOME ;;
esac

one_line() {
  printf '%s' "$1" | tr '\r\n' '  '
}

report_tool() {
  name=$1
  if command -v "$name" >/dev/null 2>&1; then
    p=$(command -v "$name")
    ver=''
    if [ "$name" = uv ]; then
      ver=$(cd "$neutral" && "$p" --no-config --version 2>/dev/null | head -n 1 || true)
    else
      ver=$(cd "$neutral" && "$p" --version 2>/dev/null | head -n 1 || true)
    fi
    ver=$(one_line "$ver")
    printf 'WSL_TOOL name=%s present=1\n' "$name"
    printf 'WSL_TOOL_PATH %s=%s\n' "$name" "$p"
    printf 'WSL_TOOL_VERSION %s=%s\n' "$name" "$ver"
  else
    printf 'WSL_TOOL name=%s present=0\n' "$name"
  fi
}

clean_dir() {
  label=$1
  dir=$2
  if [ -L "$dir" ]; then
    printf 'WSL_FILES label=%s count=0 bytes=0 skipped=symlink\n' "$label"
    return 0
  fi
  case $dir in
    /mnt|/mnt/*)
      printf 'WSL_FILES label=%s count=0 bytes=0 skipped=mnt\n' "$label"
      return 0
      ;;
  esac
  if [ ! -d "$dir" ]; then
    printf 'WSL_FILES label=%s count=0 bytes=0 skipped=missing\n' "$label"
    return 0
  fi
  stats=$(find -P "$dir" -xdev \( -type l -prune \) -o \( -type f ! -newermt "$cutoff" -printf '%s\n' \) | awk 'BEGIN{c=0;s=0} {c++; s+=$1} END{printf "%d %d", c, s}') || {
    echo "WSL_ERROR find failed for $label"
    exit 1
  }
  if [ -z "$stats" ]; then
    echo "WSL_ERROR find returned nothing for $label"
    exit 1
  fi
  count=${stats%% *}
  bytes=${stats##* }
  printf 'WSL_FILES label=%s count=%s bytes=%s\n' "$label" "$count" "$bytes"
  if [ "$MODE" = run ]; then
    find -P "$dir" -xdev \( -type l -prune \) -o \( -type f ! -newermt "$cutoff" -exec rm -f -- {} + \) || {
      echo "WSL_ERROR delete failed for $label"
      exit 1
    }
    find -P "$dir" -xdev -mindepth 1 -depth \( -type l -prune \) -o \( -type d -name .state -prune \) -o \( -type d -empty -exec rmdir -- {} + \) || true
  fi
}

report_tool uv
report_tool npm
if [ "$MODE" = run ]; then
  if command -v uv >/dev/null 2>&1; then
    p=$(command -v uv)
    if (cd "$neutral" && "$p" --no-config cache prune); then
      echo 'WSL_STEP name=uv status=ok'
    else
      ec=$?
      echo "WSL_STEP name=uv status=exit:$ec"
      echo WSL_FAIL
      exit 1
    fi
  else
    echo 'WSL_STEP name=uv status=absent'
  fi
  if command -v npm >/dev/null 2>&1; then
    p=$(command -v npm)
    if (cd "$neutral" && "$p" cache verify); then
      echo 'WSL_STEP name=npm status=ok'
    else
      ec=$?
      echo "WSL_STEP name=npm status=exit:$ec"
      echo WSL_FAIL
      exit 1
    fi
  else
    echo 'WSL_STEP name=npm status=absent'
  fi
fi
clean_dir claude "$HOME/.claude/compaction-backups"
clean_dir personal "$HOME/.claude-personal/compaction-backups"
clean_dir pip "$HOME/.cache/pip"
echo WSL_OK
exit 0
'@
    # The script file may use CRLF. Bash treats a trailing CR as part of the command.
    $text = $bash.Replace('__MODE__', $Mode).Replace('__DAYS__', [string]$KeepDays)
    return $text.Replace("`r", '')
}

# wsl.exe -e bash -lc <payload>. The payload decodes to Get-WsWslPruneBash. No pipe character, so a
# Windows command line does not split it. Base64 is only A-Za-z0-9+/=.
function Get-WsWslPruneLaunch([string]$Mode, [int]$KeepDays) {
    $bash = Get-WsWslPruneBash -Mode $Mode -KeepDays $KeepDays
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bash))
    $lc = "eval `"`$(base64 -d <<< '$b64')`""
    return [pscustomobject]@{
        Exe       = 'wsl.exe'
        Arguments = @('-e', 'bash', '-lc', $lc)
        Bash      = $bash
    }
}

function ConvertFrom-WsWslPruneOutput([string]$Text) {
    $r = [pscustomobject]@{
        Ok               = $false
        Fail             = $false
        UvPresent        = $false
        UvPath           = ''
        UvVersion        = ''
        NpmPresent       = $false
        NpmPath          = ''
        NpmVersion       = ''
        UvStatus         = ''
        NpmStatus        = ''
        ClaudeCount      = 0
        ClaudeBytes      = [int64]0
        ClaudeSkipped    = ''
        PersonalCount    = 0
        PersonalBytes    = [int64]0
        PersonalSkipped  = ''
        PipCount         = 0
        PipBytes         = [int64]0
        PipSkipped       = ''
        ErrorText        = ''
    }
    if (-not $Text) { return $r }
    $clean = $Text -replace [char]0, ''
    foreach ($raw in ($clean -split "`r?`n")) {
        $line = $raw.Trim()
        if (-not $line) { continue }
        if ($line -eq 'WSL_OK') { $r.Ok = $true; continue }
        if ($line -eq 'WSL_FAIL') { $r.Fail = $true; continue }
        if ($line -like 'WSL_ERROR *') {
            if ($r.ErrorText) { $r.ErrorText += ' | ' }
            $r.ErrorText += $line.Substring(10).Trim()
            continue
        }
        if ($line -match '^WSL_TOOL name=(\S+) present=(\d+)$') {
            $present = ($Matches[2] -eq '1')
            if ($Matches[1] -eq 'uv') { $r.UvPresent = $present }
            elseif ($Matches[1] -eq 'npm') { $r.NpmPresent = $present }
            continue
        }
        if ($line -match '^WSL_TOOL_PATH (\S+)=(.*)$') {
            if ($Matches[1] -eq 'uv') { $r.UvPath = $Matches[2].Trim() }
            elseif ($Matches[1] -eq 'npm') { $r.NpmPath = $Matches[2].Trim() }
            continue
        }
        if ($line -match '^WSL_TOOL_VERSION (\S+)=(.*)$') {
            if ($Matches[1] -eq 'uv') { $r.UvVersion = $Matches[2].Trim() }
            elseif ($Matches[1] -eq 'npm') { $r.NpmVersion = $Matches[2].Trim() }
            continue
        }
        if ($line -match '^WSL_FILES label=(\S+) count=(\d+) bytes=(\d+)(?: skipped=(\S+))?$') {
            $count = [int]$Matches[2]
            $bytes = [int64]$Matches[3]
            $skip = ''
            if ($Matches[4]) { $skip = [string]$Matches[4] }
            switch ($Matches[1]) {
                'claude' { $r.ClaudeCount = $count; $r.ClaudeBytes = $bytes; $r.ClaudeSkipped = $skip }
                'personal' { $r.PersonalCount = $count; $r.PersonalBytes = $bytes; $r.PersonalSkipped = $skip }
                'pip' { $r.PipCount = $count; $r.PipBytes = $bytes; $r.PipSkipped = $skip }
            }
            continue
        }
        if ($line -match '^WSL_STEP name=(\S+) status=(.+)$') {
            if ($Matches[1] -eq 'uv') { $r.UvStatus = $Matches[2].Trim() }
            elseif ($Matches[1] -eq 'npm') { $r.NpmStatus = $Matches[2].Trim() }
        }
    }
    return $r
}

function Format-WsWslFileLine([string]$Title, [int]$Count, [int64]$Bytes, [string]$Skipped, [int]$KeepDays) {
    if ($Skipped -eq 'missing') { return "${Title}: not present." }
    if ($Skipped) { return "${Title}: skipped ($Skipped)." }
    return "${Title}: $Count file(s), $(Format-WsBytes $Bytes), older than $KeepDays day(s)."
}

# One string per WSL preview line, written to the pipeline.
function Format-WsWslPreviewLines($Parsed, [int]$KeepDays) {
    $lines = New-Object System.Collections.Generic.List[string]
    if ($Parsed.UvPresent) {
        $ver = $Parsed.UvVersion
        if (-not $ver) { $ver = 'version unknown' }
        [void]$lines.Add("WSL default distro: uv $($Parsed.UvPath) $ver -- uv --no-config cache prune from a neutral directory (no age option; this command does not take a number of days).")
    } else {
        [void]$lines.Add('WSL default distro: uv not on PATH (skipped).')
    }
    if ($Parsed.NpmPresent) {
        [void]$lines.Add("WSL default distro: npm $($Parsed.NpmPath) -- npm cache verify (no age option; this command does not take a number of days).")
    } else {
        [void]$lines.Add('WSL default distro: npm not on PATH (skipped).')
    }
    [void]$lines.Add((Format-WsWslFileLine 'WSL ~/.claude/compaction-backups' $Parsed.ClaudeCount $Parsed.ClaudeBytes $Parsed.ClaudeSkipped $KeepDays))
    [void]$lines.Add((Format-WsWslFileLine 'WSL ~/.claude-personal/compaction-backups' $Parsed.PersonalCount $Parsed.PersonalBytes $Parsed.PersonalSkipped $KeepDays))
    [void]$lines.Add((Format-WsWslFileLine 'WSL ~/.cache/pip' $Parsed.PipCount $Parsed.PipBytes $Parsed.PipSkipped $KeepDays))
    # Emit one string per line. @() at the caller collects them. Do not wrap with a comma:
    # that makes the caller see one nested array.
    foreach ($wslLine in $lines) { $wslLine }
}
