# Keeps Claude Code's memory folder pointed at the one shared store.
# Silent when everything is fine under Claude Code (silence keeps its normal permission prompts).
# Claude Code adds plain PreToolUse output to nothing the agent reads, so on PreToolUse the messages go out as
# hookSpecificOutput.additionalContext (no permission decision). SessionStart output is plain text.
# Under Cursor (CURSOR_VERSION set) a preToolUse run prints exactly one line, {"permission":"allow"},
# because Cursor blocks the edit when a hook prints nothing; its messages go to stderr instead. Never deletes notes.
# Also warns (never blocks, moves or deletes) when a write to the store is live state or looks like
# project progress (status, progress, next steps, TODOs, handoffs, PR or branch state). Live state lives
# in the repo since 2026-11-22 (STATE.md, STATE-<branch-slug>.md, BACKLOG.md, archives/ at the repo root),
# so STATE / BACKLOG / archives writes in a store project folder warn too. The store keeps notes only
# (preferences, machine facts, gotchas); its _archive\ (old copies) is quiet.
# Portable: no hardcoded profile, user or machine names. Paths are worked out at run time:
#   link  = autoMemoryDirectory from ~\.claude\settings.json (~ expanded); this is the junction.
#   store = WORKSTATION_MEMORY_STORE if set, else storePath from the optional
#           ~\.claude\hooks\memory-link-guard.config.json, else the
#           junction's current target, else ~\Projects\_claude\Claude Projects\Working Memory\memory.
#   Projects root = the first folder above the store that contains _claude.
# Worktrees (a .git file pointing into <repo>\.git\worktrees\) use the main repo's project folder;
# no folder is ever made per worktree.
# Does not create, check or remove ~\.claude\working-memory. That alias only served Claude chat
# pointer lines. A leftover junction there is harmless and is left alone.
# Delivery: the workstation-core plugin runs this script (-FromPlugin) on SessionStart and on PreToolUse
# Write/Edit, in Claude Code (hooks/hooks.json) and Cursor (hooks/cursor-hooks.json). Install no longer
# copies it into ~\.claude\hooks (decision D-2026-11-26-hooks-in-plugin). With -FromPlugin it does nothing
# (a) when ~\.claude\settings.json still wires an older copy for the same event (that copy runs instead,
# so the hook never runs twice), or (b) when this PC has no shared memory setup: no
# WORKSTATION_MEMORY_STORE, no memory-link-guard.config.json and no autoMemoryDirectory.
param([switch]$FromPlugin)
$ErrorActionPreference = 'SilentlyContinue'
$userHome = $env:USERPROFILE
if (-not $userHome) { $userHome = $HOME }
# Claude Code's config folder: CLAUDE_CONFIG_DIR when set (a second account), else ~\.claude.
$claudeDir = if ("$env:CLAUDE_CONFIG_DIR".Trim()) { "$env:CLAUDE_CONFIG_DIR".Trim() } else { Join-Path $userHome '.claude' }
function Expand-UserPath([string]$p) {
  if (-not $p) { return $null }
  $sep = [IO.Path]::DirectorySeparatorChar
  $p = ([Environment]::ExpandEnvironmentVariables($p.Trim()) -replace '[\\/]', $sep) -replace '^\\\?\?\\', ''
  if ($p -eq '~') { $p = $userHome } elseif ($p.StartsWith("~$sep")) { $p = Join-Path $userHome $p.Substring(2) }
  return $p.TrimEnd('\', '/')
}
# One stdin read: SessionStart (cwd) and PreToolUse Write/Edit (file_path + content).
$hookIn = $null
if ([Console]::IsInputRedirected) {
  $rawIn = (New-Object IO.StreamReader([Console]::OpenStandardInput(), (New-Object Text.UTF8Encoding $false))).ReadToEnd()
  if ($rawIn) { try { $hookIn = $rawIn | ConvertFrom-Json } catch { } }
}
# Cursor preToolUse: collect messages (sent to stderr) so stdout is only the one JSON allow line.
$cursorPre = [bool]($env:CURSOR_VERSION -and $hookIn -and (("$($hookIn.hook_event_name)" -match '(?i)^preToolUse$') -or (-not "$($hookIn.hook_event_name)" -and $hookIn.tool_name)))
$claudePre = [bool](-not $cursorPre -and $hookIn -and "$($hookIn.hook_event_name)" -eq 'PreToolUse')
$script:hookMsgs = New-Object Collections.Generic.List[string]
if ($cursorPre -or $claudePre) {
  function Write-Output { param([Parameter(ValueFromRemainingArguments = $true)]$InputObject) foreach ($x in $InputObject) { $script:hookMsgs.Add([string]$x) } }
}
function Exit-Hook {
  if ($cursorPre) {
    foreach ($m in $script:hookMsgs) { [Console]::Error.WriteLine($m) }
    [Console]::Out.WriteLine('{"permission":"allow"}')
  } elseif ($claudePre -and $script:hookMsgs.Count) {
    $text = $script:hookMsgs -join "`n"
    $obj = [ordered]@{ systemMessage = $text; hookSpecificOutput = [ordered]@{ hookEventName = 'PreToolUse'; additionalContext = $text } }
    [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 5))
  }
  exit 0
}
function Get-PathKey([string]$p) {
  if (-not $p) { return '' }
  $p = Expand-UserPath $p
  try { $p = [IO.Path]::GetFullPath(($p -replace '[\\/]', [IO.Path]::DirectorySeparatorChar)) } catch { }
  return $p.TrimEnd('\', '/').ToLowerInvariant()
}
function Test-UnderStore([string]$Path, [string]$Root) {
  if (-not $Path -or -not $Root) { return $false }
  $a = Get-PathKey $Path; $b = Get-PathKey $Root
  if (-not $a -or -not $b) { return $false }
  return ($a -eq $b) -or $a.StartsWith($b + [IO.Path]::DirectorySeparatorChar) -or $a.StartsWith($b + '\') -or $a.StartsWith($b + '/')
}
# Path below the store root, with / separators ('' when not below it).
function Get-StoreRel([string]$NotePath, [string]$Root) {
  $a = Get-PathKey $NotePath; $b = Get-PathKey $Root
  if (-not $a -or -not $b -or $a.Length -le $b.Length) { return '' }
  return ($a.Substring($b.Length).TrimStart('\', '/') -replace '\\', '/')
}
# Live-state files (STATE.md, STATE-*.md, BACKLOG.md, archives\...) in a store project folder. Live state
# lives in the repo since 2026-11-22, so a write here warns. The store's _archive\ (old copies) is quiet.
function Test-LiveStateFile([string]$NotePath, [string]$Root) {
  $rel = Get-StoreRel $NotePath $Root
  if (-not $rel -or $rel -match '^_archive/') { return $false }
  return [bool]($rel -match '^[^/]+/(state\.md|state-[^/]+\.md|backlog\.md)$' -or $rel -match '^[^/]+/archives/')
}
function Test-StoreArchive([string]$NotePath, [string]$Root) {
  return [bool]((Get-StoreRel $NotePath $Root) -match '^_archive/')
}
# status/progress/next-steps/handoff/PR/branch/TODO language, or a project_* note with that content.
# MEMORY.md and CLAUDE.md are catalogs: not flagged. INDEX.md is flagged on its body only.
# A topic file whose name or body looks like progress is flagged (warn only).
function Test-ProgressNote([string]$NotePath, [string]$Text) {
  $leaf = Split-Path $NotePath -Leaf
  if ($leaf -match '(?i)^(MEMORY|CLAUDE)\.md$') { return $false }
  $lang = '(?i)(\b(project[- ]?)?(status|progress)\b|\bnext[- ]steps?\b|\bTODOs?\b|\bhandoffs?\b|\bpull request\b|\bPR\s*#\d+\b|\bopen PRs?\b|\bcurrent branch\b|\bon branch\b|\bfeature branch\b)'
  if ($leaf -match '(?i)^INDEX\.md$') { return [bool]($Text -and [regex]::IsMatch($Text, $lang)) }
  $stem = [IO.Path]::GetFileNameWithoutExtension($leaf)
  $nameHit = $stem -match '(?i)(status|progress|next[-_ ]?steps?|todos?|handoffs?)'
  $bodyHit = $Text -and [regex]::IsMatch($Text, $lang)
  $projectStar = $stem -match '(?i)^project[_-]'
  return [bool]($nameHit -or $bodyHit -or ($projectStar -and $bodyHit))
}

# Link: the folder Claude Code reads for auto memory.
$link = $null
$userSettings = $null
try { $userSettings = Get-Content -LiteralPath (Join-Path $claudeDir 'settings.json') -Raw -Encoding UTF8 | ConvertFrom-Json } catch { }
if ($userSettings) { try { $link = Expand-UserPath ([string]$userSettings.autoMemoryDirectory) } catch { } }

# Plugin copy: stay out of the way of an older wired copy, and stay silent on a PC with no memory setup.
if ($FromPlugin) {
  $ev = "$($hookIn.hook_event_name)"; if (-not $ev) { $ev = $(if ($hookIn -and $hookIn.tool_name) { 'PreToolUse' } else { 'SessionStart' }) }
  $wired = $false
  if ($userSettings -and $userSettings.hooks) {
    $evHooks = $null
    foreach ($pp in $userSettings.hooks.PSObject.Properties) { if ($pp.Name -ieq $ev) { $evHooks = $pp.Value } }
    if ($evHooks) { $wired = (($evHooks | ConvertTo-Json -Depth 20 -Compress) -match 'memory-link-guard\.ps1') }
  }
  if ($wired) { Exit-Hook }
  $hasSetup = [bool]("$env:WORKSTATION_MEMORY_STORE".Trim() -or $link -or (Test-Path -LiteralPath (Join-Path $claudeDir 'hooks\memory-link-guard.config.json')))
  if (-not $hasSetup) { Exit-Hook }
}

# Store: WORKSTATION_MEMORY_STORE, then explicit config, then wherever the junction already points, then the default.
$home_ = $null
$storeOverride = $false
if ("$env:WORKSTATION_MEMORY_STORE".Trim()) { $home_ = Expand-UserPath $env:WORKSTATION_MEMORY_STORE; $storeOverride = $true }
$cfg = Join-Path $claudeDir 'hooks\memory-link-guard.config.json'
if (-not $home_ -and (Test-Path -LiteralPath $cfg)) { try { $home_ = Expand-UserPath ((Get-Content -LiteralPath $cfg -Raw -Encoding UTF8 | ConvertFrom-Json).storePath) } catch { } }
if (-not $home_ -and $link) {
  $li = Get-Item -LiteralPath $link -Force
  if ($li -and $li.LinkType) { $home_ = Expand-UserPath (@($li.Target)[0]) }
}
if (-not $home_) {
  $home_ = Join-Path $userHome 'Projects\_claude\Claude Projects\Working Memory\memory'
  # autoMemoryDirectory set straight to a custom store (a plain folder, no junction, no config) while the
  # default store does not exist: that folder is the store. Supported; do not warn that the store is missing.
  if ($link -and -not (Test-Path -LiteralPath $home_) -and (Test-Path -LiteralPath $link -PathType Container)) {
    $li = Get-Item -LiteralPath $link -Force
    if ($li -and -not $li.LinkType) { $home_ = $link }
  }
}

# Projects root: walk up from the store to the folder that contains _claude.
$projRoot = $null
$d = Split-Path $home_ -Parent
while ($d) {
  if (Test-Path -LiteralPath (Join-Path $d '_claude') -PathType Container) { $projRoot = $d; break }
  $d = Split-Path $d -Parent
}
if (-not $projRoot) { $projRoot = Join-Path $userHome 'Projects' }

# No autoMemoryDirectory in settings: use Claude Code's own folder name for the Projects root.
if (-not $link) { $link = Join-Path $claudeDir ('projects\' + ($projRoot -replace '[^A-Za-z0-9]', '-') + '\memory') }

if (-not (Test-Path -LiteralPath $home_)) { Write-Output "MEMORY WARNING: shared memory folder is missing: $home_. Tell the user before saving any memory."; Exit-Hook }

# Warn only when a write to the store looks like project progress. Never block, move or delete.
try {
  $ti = $null
  if ($hookIn -and $hookIn.PSObject.Properties['tool_input']) { $ti = $hookIn.tool_input }
  $notePath = $null
  if ($ti) {
    if ($ti.PSObject.Properties['file_path'] -and $ti.file_path) { $notePath = [string]$ti.file_path }
    elseif ($ti.PSObject.Properties['path'] -and $ti.path) { $notePath = [string]$ti.path }
  }
  if ($notePath -and (Test-UnderStore $notePath $home_) -and (Test-LiveStateFile $notePath $home_)) {
    Write-Output "MEMORY WARNING: '$notePath' is a live-state file in the memory store. Live state lives in the repo (decision 2026-11-22): STATE.md (trunk), STATE-<branch-slug>.md (a branch, committed on that branch), BACKLOG.md and archives/ at the repo root. The store keeps notes only (preferences, machine facts, gotchas). This is a warning only; the file was not blocked, moved or deleted."
  } elseif ($notePath -and (Test-UnderStore $notePath $home_) -and -not (Test-StoreArchive $notePath $home_)) {
    $noteText = ''
    if ($ti.PSObject.Properties['content'] -and $ti.content) { $noteText = [string]$ti.content }
    elseif ($ti.PSObject.Properties['new_string'] -and $ti.new_string) { $noteText = [string]$ti.new_string }
    elseif (Test-Path -LiteralPath $notePath -PathType Leaf) { try { $noteText = [IO.File]::ReadAllText($notePath) } catch { } }
    if (Test-ProgressNote $notePath $noteText) {
      Write-Output "MEMORY WARNING: '$notePath' looks like project progress/state (status, progress, next steps, TODOs, handoffs, or PR/branch state). Put live progress in the repo's state file: STATE.md (trunk) or STATE-<branch-slug>.md (a branch) at the repo root; queue later work in the repo's BACKLOG.md. The store keeps notes only: INDEX.md and other notes hold preferences, machine facts, gotchas and cross-project facts; each fact is written once. This is a warning only; the note was not blocked, moved or deleted."
    }
  }
} catch { }
# If autoMemoryDirectory points straight at the store, there is no junction to manage. Never move the store onto itself.
# With WORKSTATION_MEMORY_STORE set the junction is left alone: the override never re-points Claude Code's memory.
$sameAsStore = ([IO.Path]::GetFullPath($link).TrimEnd('\').ToLower() -eq [IO.Path]::GetFullPath($home_).TrimEnd('\').ToLower())
$item = Get-Item -LiteralPath $link -Force
$linkOk = ($item -and $item.LinkType -eq 'Junction' -and (@($item.Target | ForEach-Object { ($_ -replace '^\\\?\?\\', '').TrimEnd('\').ToLower() }) -contains $home_.TrimEnd('\').ToLower()))
if (-not $linkOk -and -not $sameAsStore -and -not $storeOverride) {
$msg = @()
if ($item -and -not $item.LinkType) {
  # A real folder appeared (an app recreated it). Move its notes into the shared store, never overwrite.
  # A note leaves this folder only by being moved (or as an identical copy of the store's); if any move
  # fails, the folder stays as it is and no junction is made.
  $base = (Get-Item -LiteralPath $link -Force).FullName.TrimEnd('\')
  $kept = @()
  foreach ($f in Get-ChildItem -LiteralPath $base -File -Recurse -Force) {
    $rel = $f.FullName.Substring($base.Length).TrimStart('\')
    $dest = Join-Path $home_ $rel
    try {
      if (Test-Path -LiteralPath $dest -PathType Leaf) {
        if ((Get-FileHash -LiteralPath $dest -ErrorAction Stop).Hash -eq (Get-FileHash -LiteralPath $f.FullName -ErrorAction Stop).Hash) {
          Remove-Item -LiteralPath $f.FullName -Force -ErrorAction Stop
          continue
        }
        $dest = [IO.Path]::ChangeExtension($dest, ".conflict-$(Get-Date -Format yyyyMMddHHmmss)" + [IO.Path]::GetExtension($dest))
        $msg += "kept a conflicting copy: $dest"
      }
      New-Item -ItemType Directory -Force -Path (Split-Path $dest) -ErrorAction Stop | Out-Null
      Move-Item -LiteralPath $f.FullName -Destination $dest -ErrorAction Stop
    } catch { $kept += $f.FullName }
  }
  # Delete only empty folders, deepest first; Directory.Delete refuses a folder that still has anything in it.
  if (-not $kept.Count) {
    $dirs = @(Get-ChildItem -LiteralPath $base -Directory -Recurse -Force | Sort-Object { $_.FullName.Length } -Descending)
    foreach ($d in $dirs) { try { [IO.Directory]::Delete($d.FullName) } catch { } }
    try { [IO.Directory]::Delete($base) } catch { }
  }
  if (Test-Path -LiteralPath $link) {
    if (-not $kept.Count) { $kept = @($base) }
    Write-Output ("MEMORY WARNING: could not move every note from $link into the shared store, so it was left in place and memory is NOT linked. Nothing was deleted. Move these by hand, then start a new session: " + ($kept -join '; '))
    Exit-Hook
  }
} elseif ($item) {
  # A junction/link pointing somewhere else: remove only the link, never its target's contents.
  [IO.Directory]::Delete($link)
}
New-Item -ItemType Directory -Force -Path (Split-Path $link -Parent) | Out-Null
New-Item -ItemType Junction -Path $link -Target $home_ | Out-Null
Write-Output ("MEMORY NOTE: re-linked Claude Code memory to the shared store. " + ($msg -join '; ') + " Merge any .conflict files into the real notes.")
}

# Per-project memory folder: find the project from the working directory and make sure the
# store has <slug>\INDEX.md plus a line in MEMORY.md. Only for projects under <Projects>\active.
try {
  $cwd = $null
  if ($hookIn -and $hookIn.PSObject.Properties['cwd'] -and $hookIn.cwd) { $cwd = [string]$hookIn.cwd }
  if (-not $cwd) { $cwd = (Get-Location).ProviderPath }
  $sep = [IO.Path]::DirectorySeparatorChar
  $active = Join-Path $projRoot 'active'
  $full = [IO.Path]::GetFullPath(($cwd -replace '[\\/]', $sep)).TrimEnd('\', '/')
  $activeFull = [IO.Path]::GetFullPath(($active -replace '[\\/]', $sep)).TrimEnd('\', '/')
  if ($full.ToLower().StartsWith($activeFull.ToLower() + $sep)) {
    $rel = $full.Substring($activeFull.Length).TrimStart('\', '/')
    $top = Join-Path $activeFull ($rel.Split([char[]]@('\', '/'))[0])
    $proj = $top
    # git root wins if it is inside the project folder
    $d = $full
    while ($d -and $d.Length -ge $top.Length) {
      $g = Join-Path $d '.git'
      if (Test-Path -LiteralPath $g) {
        $proj = $d
        # A git worktree has a .git FILE ("gitdir: <main repo>/.git/worktrees/<name>").
        # Use the main repo, so worktree sessions share the parent's memory folder
        # (matches Claude Code: all worktrees of a repo share one auto memory directory).
        if (Test-Path -LiteralPath $g -PathType Leaf) {
          $gd = ((Get-Content -LiteralPath $g -TotalCount 1 -Encoding UTF8) -replace '^gitdir:\s*', '').Trim()
          if ($gd) {
            if (-not [IO.Path]::IsPathRooted($gd)) { $gd = Join-Path $d $gd }
            $gd = [IO.Path]::GetFullPath(($gd -replace '[\\/]', $sep))
            $needle = ($sep + '.git' + $sep + 'worktrees' + $sep)
            $k = $gd.ToLower().IndexOf($needle.ToLower())
            if ($k -gt 0) { $proj = $gd.Substring(0, $k) }
          }
        }
        break
      }
      $d = Split-Path $d -Parent
    }
    $name = Split-Path $proj -Leaf
    $slug = ($name.ToLower() -replace '[^a-z0-9]+', '-').Trim('-')
    if ($slug -and -not (Test-Path -LiteralPath (Join-Path $home_ $slug)) -and -not (Test-Path -LiteralPath (Join-Path (Join-Path $home_ '_archive') $slug))) {
      $enc = New-Object Text.UTF8Encoding $false
      $today = Get-Date -Format yyyy-MM-dd
      $sig = "-- memory-link-guard, $today"
      New-Item -ItemType Directory -Path (Join-Path $home_ $slug) | Out-Null
      [IO.File]::WriteAllText((Join-Path (Join-Path $home_ $slug) 'INDEX.md'), "# $name - memory index`r`n`r`nProject folder: ``$proj```r`n`r`n(No notes yet.)`r`n`r`nIndex created. $sig`r`n", $enc)
      $mem = Join-Path $home_ 'MEMORY.md'
      $mt = [IO.File]::ReadAllText($mem, $enc)
      if (-not $mt.Contains("($slug/INDEX.md)")) {
        $nl = if ($mt.Contains("`r`n")) { "`r`n" } else { "`n" }
        $line = "- [$name]($slug/INDEX.md) - no notes yet. $sig"
        $lines = [Collections.Generic.List[string]]($mt -split "`r?`n")
        $h = $lines.IndexOf('## Projects')
        if ($h -ge 0) {
          $at = $h + 1
          for ($i = $h + 1; $i -lt $lines.Count; $i++) { if ($lines[$i] -like '## *') { break }; if ($lines[$i] -like '- *') { $at = $i + 1 } }
          $lines.Insert($at, $line)
          $mt = $lines -join $nl
        } else { $mt = $mt.TrimEnd() + $nl + $line + $nl }
        [IO.File]::WriteAllText($mem, $mt, $enc)
      }
      Write-Output "MEMORY NOTE: created project memory folder $slug\INDEX.md in the shared store."
    }
  }
} catch { }
Exit-Hook
