# context-guard.ps1 — Claude Code context-pressure handoff.
# Modes:
#   statusline : show context % + handoff point; save used/trigger tokens (hooks can't see context).
#   stop       : at >= $Threshold% of the compaction point (min $Headroom tokens left), block the stop ONCE so Claude runs state-closeout (closeout mode).
#   precompact : re-arm the 80% trigger for the fresh context (no transcript copy is kept).
# Cursor also runs ~/.claude/settings.json hooks; it has its own handoff-at-80.py, so Cursor
# payloads (they carry conversation_id) are ignored here to avoid a double handoff.
# Delivery: the workstation-core plugin runs this script from hooks/hooks.json (Stop and PreCompact, with
# -FromPlugin). Install no longer copies it or wires it (decision D-2026-11-26-hooks-in-plugin). A plugin
# cannot set statusLine, so stop mode works without one: it uses the statusline file when a statusLine
# that runs this script exists, else the token usage of the last assistant turn in the transcript.
# With -FromPlugin the script does nothing when ~\.claude\settings.json still wires an older copy for the
# same event (that copy runs instead, so the handoff never fires twice).
param([string]$Mode = 'stop', [switch]$FromPlugin)

$Threshold = 80      # % of the compaction point
$Headroom  = 40000   # tokens always left for the handoff to run
# 'Continue' so a stray error can't crash the hook.
$ErrorActionPreference = 'Continue'
# No cmdlets below, only .NET calls: the first ConvertFrom-Json, Get-Content or Join-Path on a PC loads System.Web and
# two modules from disk, which took most of this hook's time there and could run past its 15 s timeout.
# JSON text as an XML node (<root><message><usage>...), or $null when it is not JSON.
function Read-Json([string]$Text) {
    if (-not $Text) { return $null }
    try {
        $null = [Reflection.Assembly]::Load('System.Runtime.Serialization, Version=4.0.0.0, Culture=neutral, PublicKeyToken=b77a5c561934e089')
        $bytes = [Text.Encoding]::UTF8.GetBytes($Text)
        $reader = [Runtime.Serialization.Json.JsonReaderWriterFactory]::CreateJsonReader($bytes, [Xml.XmlDictionaryReaderQuotas]::Max)
        $doc = [Xml.XmlDocument]::new()
        $doc.Load($reader)
        return , $doc.DocumentElement
    } catch { return $null }
}
# The text at a path such as 'message/usage'; '' when it is missing, null or false.
function Get-Text($Node, [string]$Path) {
    $hit = if ($Node) { $Node.SelectSingleNode($Path) } else { $null }
    if ($hit -and $hit.InnerText -ne 'false') { return $hit.InnerText }
    return ''
}
$in = Read-Json ([Console]::In.ReadToEnd())
if (Get-Text $in 'conversation_id') { exit 0 }
$sid = Get-Text $in 'session_id'
if (-not $sid) { $sid = 'unknown' }
$userSettings = $null
# Claude Code's config folder: CLAUDE_CONFIG_DIR when set (a second account), else ~\.claude.
$claudeDir = if ("$env:CLAUDE_CONFIG_DIR".Trim()) { "$env:CLAUDE_CONFIG_DIR".Trim() } else { [IO.Path]::Combine("$env:USERPROFILE", '.claude') }
try { $userSettings = Read-Json ([IO.File]::ReadAllText([IO.Path]::Combine($claudeDir, 'settings.json'))) } catch {}
$compactWindow = Get-Text $userSettings 'autoCompactWindow'
if ($FromPlugin -and $userSettings) {
    $ev = if ($Mode -eq 'precompact') { 'PreCompact' } else { 'Stop' }
    foreach ($hook in $userSettings.SelectNodes('hooks/*')) {
        if ($hook.LocalName -ieq $ev -and $hook.InnerText -match 'context-guard\.ps1') { exit 0 }
    }
}
# Compaction point for a window: CLAUDE_CODE_AUTO_COMPACT_WINDOW, else autoCompactWindow, else ~96.7% of the window.
function Get-CompactAt([double]$Window) {
    $acw = $env:CLAUDE_CODE_AUTO_COMPACT_WINDOW
    if (-not $acw) { $acw = $compactWindow }
    if ($acw) { return [Math]::Min([double]$acw, $Window) }
    return $Window * 0.967
}
# 80% of the compaction point, but always leave >= $Headroom tokens for the handoff itself.
function Get-Trigger([double]$Window) {
    $compactAt = Get-CompactAt $Window
    return [Math]::Min($compactAt * $Threshold / 100, $compactAt - $Headroom)
}
# The window is not in the Stop payload: 200K until usage passes 200K. Above that the model has 1M, but Claude
# Code still compacts 1M models near 400K by default, so assume a 400K compaction window unless usage is already
# past it or CLAUDE_CODE_AUTO_COMPACT_WINDOW / autoCompactWindow says where to compact. Assuming the full 1M put
# the trigger at 773K, so nothing fired between 200K and the compaction.
function Get-Window([double]$Used) {
    if ($Used -le 200000) { return 200000 }
    if ($Used -gt 400000 -or $env:CLAUDE_CODE_AUTO_COMPACT_WINDOW -or $compactWindow) { return 1000000 }
    return 400000
}
# Context in use from the transcript: input + cache tokens of the newest assistant turn that reports usage.
# Reads backwards from the end of the file. Get-Content -Tail takes 45 s or more on transcripts with
# multi-megabyte lines, which is past this hook's 15 s timeout, so the handoff never fired.
function Get-TranscriptUsage([string]$Path) {
    if (-not $Path -or -not [IO.File]::Exists($Path)) { return $null }
    try {
        $fs = [IO.FileStream]::new($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]'ReadWrite, Delete')
    } catch { return $null }
    try {
        $size = [long]262144
        while ($true) {
            $take = [int][Math]::Min($size, $fs.Length)
            $buf = [byte[]]::new($take)
            $null = $fs.Seek(-$take, [IO.SeekOrigin]::End)
            $read = 0
            while ($read -lt $take) { $n = $fs.Read($buf, $read, $take - $read); if ($n -le 0) { break }; $read += $n }
            $lines = [Text.Encoding]::UTF8.GetString($buf, 0, $read).Split([char]10)
            $first = if ($take -lt $fs.Length) { 1 } else { 0 }   # line 0 is cut off unless this is the whole file
            for ($i = $lines.Length - 1; $i -ge $first; $i--) {
                if (-not $lines[$i].Contains('"usage"')) { continue }
                $o = Read-Json $lines[$i]
                if (-not $o) { continue }
                $u = $o.SelectSingleNode('message/usage[*]'); if (-not $u) { $u = $o.SelectSingleNode('usage[*]') }
                if (-not $u) { continue }
                $used = [double](Get-Text $u 'input_tokens') + [double](Get-Text $u 'cache_creation_input_tokens') + [double](Get-Text $u 'cache_read_input_tokens')
                if ($used -le 0) { continue }
                return @{ Used = $used; Trigger = (Get-Trigger (Get-Window $used)) }
            }
            if ($take -ge $fs.Length -or $size -ge 16MB) { return $null }
            $size *= 4
        }
    } finally { $fs.Dispose() }
}

# False only when the folder is known and neither it nor a parent has .git or STATE.md (a "No folder" chat).
function Test-HasRepo([string]$Dir) {
    if (-not $Dir -or -not [IO.Directory]::Exists($Dir)) { return $true }
    while ($Dir) {
        $git = [IO.Path]::Combine($Dir, '.git')   # a folder, or a file in a worktree
        if ([IO.Directory]::Exists($git) -or [IO.File]::Exists($git) -or [IO.File]::Exists([IO.Path]::Combine($Dir, 'STATE.md'))) { return $true }
        $Dir = [IO.Path]::GetDirectoryName($Dir)
    }
    return $false
}

$state = [IO.Path]::Combine($claudeDir, 'compaction-backups', '.state')
$null = [IO.Directory]::CreateDirectory($state)
$pctFile = [IO.Path]::Combine($state, "$sid.pct")
$fired   = [IO.Path]::Combine($state, "$sid.fired")

switch ($Mode) {
    'statusline' {
        # Trigger relative to where compaction actually happens, not the raw window, so the
        # handoff lands at the same point on any model / window size / autocompact setting.
        $window = [double](Get-Text $in 'context_window/context_window_size')
        if (-not $window) { $window = 200000 }
        $used = [double](Get-Text $in 'context_window/used_percentage') / 100 * $window
        # Default compaction point is ~96.7% of the window (967K on 1M models).
        $trigger = Get-Trigger $window
        $pct = [int]($used / $window * 100)
        $trigPct = [int]($trigger / $window * 100)
        [IO.File]::WriteAllText($pctFile, "$([int]$used),$([int]$trigger)")
        "[$(Get-Text $in 'model/display_name')] $pct% context | handoff at $trigPct%"
        exit 0
    }
    'stop' {
        if ((Get-Text $in 'stop_hook_active') -or [IO.File]::Exists($fired)) { exit 0 }
        if ([IO.File]::Exists($pctFile)) { $used, $trigger = [IO.File]::ReadAllText($pctFile) -split ',' }
        else {
            $tu = Get-TranscriptUsage (Get-Text $in 'transcript_path')
            if (-not $tu) { exit 0 }
            $used = [int]$tu.Used; $trigger = [int]$tu.Trigger
        }
        if ([int]$used -lt [int]$trigger) { exit 0 }
        $pct = "$([int]([int]$used / 1000))K tokens"
        [IO.File]::WriteAllText($fired, '')
        $noRepo = "CONTEXT PRESSURE: context is at $pct, near the compaction point. This chat's folder is not a git repo. If the work was in a repo, run the state-closeout skill there. If there is no repo, do not create STATE or BACKLOG files and do not commit: put lasting notes in the memory store and end with a paste-ready resume block (state-closeout handoff mode). Do not start new project work."
        $reason = if (-not (Test-HasRepo (Get-Text $in 'cwd'))) { $noRepo } else { "CONTEXT PRESSURE: context is at $pct, near the compaction point. Invoke the state-closeout skill in closeout mode now: tag what this session did, graduate each item to its home, queue the rest in BACKLOG.md, and rewrite this branch's STATE file in the repo (STATE.md on trunk, STATE-<branch-slug>.md on a branch, committed on that branch; 30 lines max, one [NEXT] step). Commit finished repo work on the task branch first. Do not push to main. Do not start new project work." }
        '{"decision":"block","reason":"' + $reason.Replace('\', '\\').Replace('"', '\"') + '"}'
        exit 0
    }
}

# --- precompact: never blocks, keeps no copy of the transcript (D-2026-12-08-no-backups) ---
# Compaction frees context, so let the 80% handoff fire again later in this session.
[IO.File]::Delete($fired); [IO.File]::Delete($pctFile)
exit 0
