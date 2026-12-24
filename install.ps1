<#
.SYNOPSIS
  Workstation setup: shared Claude / Cursor memory, the Bridge toolkit and the 80% handoff hooks, for the CURRENT
  Windows user. Nothing it adds starts a worker or a remote on its own: no Startup item, no Run key, and no batch
  git pull, push or merge job, and no scheduled task. Cache pruning is manual
  (workstation\maintenance\prune-caches.ps1 asks how many days to keep; decision D-2026-12-07-prune-caches-manual).
  If an older Workstation-PruneCaches task is still registered, install removes it.

.DESCRIPTION
  Run as a normal user (not elevated). No clone is needed (D-2026-12-18-no-clone-setup): run it from the
  workstation-core plugin copy on this PC (the pc-setup skill, or workstation\pc-setup.ps1 finds it), from a
  downloaded copy, or from a clone:
    powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -WhatIf
    powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
  Run from anything that is not a git clone, it first copies the package into its own fixed folder,
  %LOCALAPPDATA%\Workstation\package (the "package home"), and runs from there, so the toolkit and the shortcuts
  have a path that never changes. Run from a clone, the clone stays the package (keep it on main).
  Every part is optional (-Pieces, -Skip, or the menu shown when run by double-click): memory, shortcuts,
  cursor, cleanup, paste. Preflight, the runtime config, the PC setup stamp, the Workstation setup shortcut
  (toolkit folder and Desktop, so setup can be re-run later; D-2026-12-22-setup-shortcut-always) and Health check
  always run.

  Every path is worked out at run time from the current user and -ProjectsRoot.
  Safe to re-run: it only adds what is missing.
  - FIRST runs preflight.ps1 (read-only). Any CONFLICT stops the install unless -AcceptConflicts is given
    (only after the user reviewed the preflight report). -WhatIf runs preflight too.
  - Never moves or deletes folders, never overwrites memory or starter files.
  - The memory-store rules load from the workstation-core plugin's
    SessionStart hook (hooks\rules-inject.ps1) in Claude Code and the Cursor desktop app (owner decision 2026-11-22). Not in Claude chat (hooks/README.md).
    Install no longer creates ~\.claude\CLAUDE.md or ~\.cursor\rules\claude-shared-memory.mdc and no longer
    appends to them or to repo-rules.mdc. A memory block an older install appended there is kept (the hook then
    skips that part).
  - The app locks moved out of this package (D-2026-12-09-app-locks-moved-out): install removes the marked
    lock block (<!-- app-locks:v1 -->) an older install appended to those files or to <Projects>\AGENTS.md.
  - <Projects>\AGENTS.md (read by every agent, including ones with no hooks) still gets the memory section
    (marker <!-- shared-memory:v1 -->) when missing. uninstall removes only a block this install added.
  - Keeps no backups (D-2026-11-28-maintenance-auto-prune, D-2026-12-08-no-backups): no .bak files and no
    backup folders. A JSON write is checked: if the written file does not parse, the original is put back from a
    temporary copy in %TEMP%, and that copy is deleted either way. A hand-made Desktop link with the same name as a
    generated shortcut is replaced with no copy kept. Step 9f deletes the backup copies older versions made
    (~\.skills-backup, compaction-backups, %LOCALAPPDATA%\Workstation\backups, settings.json.bak-*, and
    workstation-named backup folders in <Projects>\_archive and _scratch). -WhatIf only reports.
  - Installs nothing third-party (decision D-2026-11-26-no-third-party-installs): no MCP servers in ~\.claude.json,
    no other Claude Code plugins, and no pluginConfigs in ~\.claude\settings.json. Which
    plugins and MCP servers a PC has is the user's choice. Anything an older install added stays as it is.
  - Does not change Claude Code autoMode, and does not write a remote-control startup flag.
  - The Projects root guide is AGENTS.md (memory section appended there). Install does not create a root
    CLAUDE.md and does not edit one. A leftover root CLAUDE.md is only warned: fold it into AGENTS.md
    (REORGANIZE.md step 5). That fold is not a blocker. Install does not edit the file.
  - Does NOT copy the toolkit anywhere: it runs from this package's toolkit folder (PackageFolder in toolkit.psd1,
    e.g. <clone>\workstation\). Writes %LOCALAPPDATA%\<StateFolder>\<ConfigFile> (projectsRoot) so the scripts find
    the Projects root; runtime files (worker logs and instance notes) also go under %LOCALAPPDATA%\<StateFolder>\,
    never into the clone. Then creates manual shortcuts (Health check, Prune caches, Start and Stop Cursor worker,
    Start per account (Personal, Work), Stop, and status for Desktop Commander, the orphan tool, and
    Claude Code Personal and Work, plus the WSL pair when a distro is installed) in this
    package's shortcuts\ folder. The Claude Code links are also written on this PC's Desktop. Those links are gitignored.
    An empty shortcuts\rc folder left by the old per-project links is removed. A folder that still has
    files, or that is a link, is left alone. No Startup item and no Run key.
    An old installed copy (<Projects>\_workstation or _bridge, LegacyFolders) is only reported, never moved.
  - Does not create, check or remove ~\.claude\working-memory. That junction only let Claude chat
    pointer lines find the store. Claude desktop no longer writes local memory files (personal account
    verified 2026-11-03, Store app 4.4212.0.0, Unified Claude; work account unverified). A leftover
    junction is left as it is and is harmless. Claude Code still uses the autoMemoryDirectory junction.
  - Installs no hooks and copies no hook files. memory-link-guard.ps1 (SessionStart + PreToolUse Write|Edit),
    context-guard.ps1 (Stop + PreCompact), pr-closeout-nudge.ps1 (PostToolUse) and, for Cursor, handoff-at-80.py
    (preCompact + stop) run from the workstation-core plugin: hooks\hooks.json for Claude Code and
    hooks\cursor-hooks.json for the Cursor plugin (decision D-2026-11-26-hooks-in-plugin). Install does not write
    ~\.claude\hooks, hook entries or a statusLine in ~\.claude\settings.json, or ~\.cursor\hooks.json. Copies and
    entries an older install added stay until the owner removes them (uninstall.ps1 removes only what it recorded);
    the plugin copy stays quiet for an event an older copy still handles. The skill the handoff triggers,
    state-closeout, also comes from the plugin. Skills get in from workstation-core: claude.ai sync for chat and every Claude Code session
    signed in to that account (D-2026-12-18-one-plugin-channel). This script adds no command-line plugin copy;
    part cleanup removes one an older install added (scripts\retire-cli-copy.ps1). This script does not
    copy skills into ~\.claude\skills. No zip upload. On a real run it opens the Plugins page and prints the clicks.
    Nothing reinstalls in the background and nothing is scheduled. If an older Workstation-PruneCaches
    task is still registered, install removes it; -WhatIf only reports that remove.
    An existing Cursor sign-in entry is only reported (WARN), never added or removed.
    Desktop Commander is a manual shortcut only.
  - Everything it adds is listed in <Projects>\_claude\automation-installed-files.txt for uninstall.ps1.
  - Part memory also points every other Claude Code profile (~\.claude-personal, ClaudeProfiles in toolkit.psd1) and
    Claude Code inside WSL (default distro, scripts\wsl-memory-link.py) at the same store
    (D-2026-12-22-memory-all-profiles). A profile already set to another folder is only warned, never changed.
  - Does NOT migrate old memory. See MIGRATION.md.
  - Ends by running Health check (-NoPause: read-only, never prompts) and printing its FAIL / WARN counts.
    The manual steps (admin command, instruction pastes, sign-ins) are the numbered phases printed by
    scripts\setup_guide.py. SETUP-PROMPT.txt only points at that script. A real run pastes the instruction
    files at the end unless -Quiet. Setup is finished only when Health check shows 0 FAIL, 0 WARN
    and scripts\setup_verify.py exits 0.

.PARAMETER ProjectsRoot
  Projects root folder. Default: the projectsRoot saved by the last install, else %USERPROFILE%\Projects,
  else C:\projects (the first that has _claude).

.PARAMETER WhatIf
  Dry run. Shows what would change and changes nothing.

.PARAMETER UserHome
  Testing only. Use this folder instead of %USERPROFILE% for ~\.claude, ~\.cursor and AppData lookups.

.PARAMETER AcceptConflicts
  Install even though preflight found CONFLICT items. Only after the user reviewed the report.

.PARAMETER StartupFolder
  Testing only. Startup folder for the Cursor autostart. Default: the user's Startup folder
  (test mode: under -UserHome).

.PARAMETER NoPopup
  Quiet run: skips the instruction paste helper at the end. Alias: Quiet.

.PARAMETER Unattended
  Nobody at the window: the automatic re-run after a "PC setup is behind" notice (D-2026-12-23-auto-pc-setup).
  Runs the parts of the last run (or -Pieces), with no menu, page, editor, prompt or admin window, one run at a time.
  Does nothing when this PC is already up to date or was set up by a newer version. On a PC that runs from a clone it
  updates that clone (only a clean main, git pull --ff-only) and runs its install.ps1. A preflight CONFLICT still stops it.

.PARAMETER ReportDir
  Folder for the preflight report. Default: %TEMP% (never the package/repo folder).

.PARAMETER Pieces
  Which parts to set up: memory, shortcuts, cursor, cleanup, paste, or all. Default: the parts the last run on
  this PC chose (saved in the PC setup stamp), else all. A double-click shows a menu to switch parts on or off.

.PARAMETER Skip
  Parts to leave out of this run (same names as -Pieces).

.PARAMETER NoRelocate
  Testing only. Run from this folder even when it is not a git clone (no copy into the package home).

.PARAMETER UsePackageHome
  On a PC set up from a git clone of this repo, move to the package home anyway. Without it, a run from a plugin
  copy or download stops there (exit 5) and names the clone, so the PC never ends up with two toolkit copies.


.NOTES
  Exit codes: 0 = done, 1 = error, 2 = stopped on preflight CONFLICT, 5 = this PC runs from a clone (see -UsePackageHome; with
  -Unattended: that clone is not a clean main or could not be updated). Nothing is changed on 2 and 5.

#>
[CmdletBinding()]
param(
  [string]$ProjectsRoot,
  [switch]$WhatIf,
  [string]$UserHome,
  [switch]$AcceptConflicts,
  [string]$StartupFolder,
  [string]$ReportDir,
  [Alias('Quiet')]
  [switch]$NoPopup,
  [string[]]$Pieces,
  [string[]]$Skip,
  [switch]$NoRelocate,
  [switch]$UsePackageHome,
  [switch]$Unattended
)

$ErrorActionPreference = 'Stop'
$Marker    = '<!-- shared-memory:v1 -->'
$Today     = Get-Date -Format 'yyyy-MM-dd'
$PkgRoot   = $PSScriptRoot
if (-not $PkgRoot) { $PkgRoot = Split-Path -Parent $MyInvocation.MyCommand.Path }
$Utf8NoBom = New-Object Text.UTF8Encoding $false
# Toolkit folder and script names come from ONE place: toolkit.psd1 next to this script.
$ToolkitDef = Join-Path $PkgRoot 'toolkit.psd1'
if (-not (Test-Path -LiteralPath $ToolkitDef)) { Write-Host "toolkit.psd1 not found next to this script: $ToolkitDef" -ForegroundColor Red; exit 1 }
$TK = Import-PowerShellDataFile -LiteralPath $ToolkitDef

# ---------------------------------------------------------------- paths (all derived)
$realHome = $env:USERPROFILE
if (-not $realHome) { $realHome = $HOME }
$testMode = [bool]$UserHome
if (-not $UserHome) { $UserHome = $realHome }
$UserHome = [IO.Path]::GetFullPath($UserHome).TrimEnd('\')
if (-not $ProjectsRoot -and $testMode) { $ProjectsRoot = Join-Path $UserHome 'Projects' }
if (-not $ProjectsRoot) {
  # Saved runtime config first, then
  # %USERPROFILE%\Projects, then C:\projects; the first one that has _claude wins.
  $cfg = Join-Path (Join-Path $env:LOCALAPPDATA $(if ($TK.StateFolder) { $TK.StateFolder } else { 'Workstation' })) $(if ($TK.ConfigFile) { $TK.ConfigFile } else { 'workstation.json' })
  try { if (Test-Path -LiteralPath $cfg) { $ProjectsRoot = [string](Get-Content -LiteralPath $cfg -Raw | ConvertFrom-Json).projectsRoot } } catch { }
  if (-not $ProjectsRoot -or -not (Test-Path -LiteralPath (Join-Path $ProjectsRoot '_claude') -PathType Container)) {
    $ProjectsRoot = Join-Path $UserHome 'Projects'
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectsRoot '_claude') -PathType Container) -and (Test-Path -LiteralPath 'C:\projects\_claude' -PathType Container)) { $ProjectsRoot = 'C:\projects' }
  }
}
$ProjectsRoot = [IO.Path]::GetFullPath($ProjectsRoot).TrimEnd('\')

if ($testMode) {
  $LocalAppData = Join-Path $UserHome 'AppData\Local'
  $RoamingAppData = Join-Path $UserHome 'AppData\Roaming'
} else {
  $LocalAppData = $env:LOCALAPPDATA; if (-not $LocalAppData) { $LocalAppData = Join-Path $UserHome 'AppData\Local' }
  $RoamingAppData = $env:APPDATA; if (-not $RoamingAppData) { $RoamingAppData = Join-Path $UserHome 'AppData\Roaming' }
}

$ProjectKey  = $ProjectsRoot -replace '[^A-Za-z0-9]', '-'      # Claude Code's folder name for the Projects root
$ClaudeDir   = Join-Path $ProjectsRoot '_claude'
$WorkingMem  = Join-Path $ClaudeDir 'Claude Projects\Working Memory'
$Store       = Join-Path $WorkingMem 'memory'
$DotClaude   = Join-Path $UserHome '.claude'
$LinkPath    = Join-Path $DotClaude ("projects\$ProjectKey\memory")
$SettingsPath = Join-Path $DotClaude 'settings.json'
$CursorRule  = Join-Path $UserHome '.cursor\rules\claude-shared-memory.mdc'
# The toolkit runs straight from this package (no copy under <Projects>).
$BridgeDir   = Join-Path $PkgRoot $TK.PackageFolder
$StateDir    = Join-Path $LocalAppData $(if ($TK.StateFolder) { $TK.StateFolder } else { 'Workstation' })
$WsConfig    = Join-Path $StateDir $(if ($TK.ConfigFile) { $TK.ConfigFile } else { 'workstation.json' })
# Files this install newly created under <Projects> (uninstall.ps1 removes only these).
$ManifestPath = Join-Path $ClaudeDir 'automation-installed-files.txt'
$AddedFiles  = New-Object System.Collections.Generic.List[string]
# Junctions this install created outside <Projects> (manifest lines 'junction|<full path>'; uninstall removes the link only).
$AddedLinks  = New-Object System.Collections.Generic.List[string]
$Templates   = Join-Path $PkgRoot 'memory\templates'
if (-not $StartupFolder) {
  if ($testMode) { $StartupFolder = Join-Path $UserHome 'AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup' }
  else { $StartupFolder = [Environment]::GetFolderPath('Startup') }
}
$StartupFolder = [IO.Path]::GetFullPath($StartupFolder).TrimEnd('\')
# Manifest lines for things outside <Projects> or inside JSON files: 'json|{...}' (see uninstall.ps1).
$AddedJson   = New-Object System.Collections.Generic.List[string]

# autoMemoryDirectory = the junction path (resolves to the store). Same Projects path as the junction name.
if ($testMode) { $AutoMemValue = ($LinkPath -replace '\\', '/') } else { $AutoMemValue = "~/.claude/projects/$ProjectKey/memory" }

$Placeholders = [ordered]@{
  '{{USERPROFILE_FWD}}'   = ($UserHome -replace '\\', '/')
  '{{USERPROFILE}}'       = $UserHome
  '{{PROJECTS_ROOT_FWD}}' = ($ProjectsRoot -replace '\\', '/')
  '{{PROJECTS_ROOT}}'     = $ProjectsRoot
  '{{CLAUDE_PROJECT_KEY}}' = $ProjectKey
  '{{USERNAME}}'          = $env:USERNAME
  '{{DATE}}'              = $Today
  '{{TOOLKIT_PATH}}'      = $BridgeDir
  '{{TOOLKIT_PULL}}'      = $TK.PullScript
  '{{TOOLKIT_STATUS}}'    = $TK.StatusScript
}

# ---------------------------------------------------------------- helpers
$Summary = New-Object System.Collections.Generic.List[object]
function Note([string]$Status, [string]$NoteText_) {
  $Summary.Add([pscustomobject]@{ Status = $Status; Item = $NoteText_ })
  $color = switch ($Status) { 'DONE' { 'Green' } 'WOULD' { 'Cyan' } 'WARN' { 'Yellow' } 'ERROR' { 'Red' } 'TODO' { 'Magenta' } default { 'Gray' } }
  Write-Host ("[{0,-5}] {1}" -f $Status, $NoteText_) -ForegroundColor $color
}
# Runs a change, or only reports it in -WhatIf mode. (Odd parameter names so they never hide the caller's variables.)
function Invoke-Change([string]$ChangeDesc_, [scriptblock]$ChangeBlock_) {
  if ($WhatIf) { Note 'WOULD' $ChangeDesc_; return }
  try { & $ChangeBlock_; Note 'DONE' $ChangeDesc_ } catch { Note 'ERROR' ("$ChangeDesc_ -- " + $_.Exception.Message) }
}
function Fill-Placeholders([string]$Text) {
  foreach ($k in $Placeholders.Keys) { $Text = $Text.Replace($k, [string]$Placeholders[$k]) }
  return $Text
}
function Get-Template([string]$Name) {
  $t = Fill-Placeholders ([IO.File]::ReadAllText((Join-Path $Templates $Name), $Utf8NoBom))
  return ($t -replace "`r`n", "`n")
}
# Same rules as the guard hook: env vars and ~ expanded, / -> \, \??\ prefix dropped, no trailing \.
function Resolve-UserPath([string]$P) {
  if (-not $P) { return $null }
  $P = ([Environment]::ExpandEnvironmentVariables($P.Trim()) -replace '/', '\') -replace '^\\\?\?\\', ''
  if ($P -eq '~') { $P = $UserHome } elseif ($P.StartsWith('~\')) { $P = Join-Path $UserHome $P.Substring(2) }
  try { $P = [IO.Path]::GetFullPath($P) } catch { }
  return $P.TrimEnd('\')
}
function Add-Manifest([string]$FullPath) {
  if ($FullPath.ToLower().StartsWith($ProjectsRoot.ToLower() + '\')) { $AddedFiles.Add($FullPath.Substring($ProjectsRoot.Length + 1)) }
}
function ConvertTo-Newline([string]$Text, [string]$Nl) { if ($Nl -eq "`r`n") { return ($Text -replace "`r?`n", "`r`n") } return $Text }
function Ensure-Dir([string]$Path, [string]$Label) {
  if (Test-Path -LiteralPath $Path -PathType Container) { Note 'OK' "$Label exists: $Path"; return }
  if (Test-Path -LiteralPath $Path) { Note 'ERROR' "$Label is a file, not a folder: $Path"; return }
  Invoke-Change "create $Label`: $Path" { New-Item -ItemType Directory -Path $Path -Force | Out-Null }
}
function New-FileIfMissing([string]$Path, [string]$TemplateName) {
  if (Test-Path -LiteralPath $Path) { Note 'OK' "kept existing file: $Path"; return }
  $text = ConvertTo-Newline (Get-Template $TemplateName) "`r`n"
  Invoke-Change "create starter file: $Path" {
    New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
    [IO.File]::WriteAllText($Path, $text, $Utf8NoBom)
  }
}
# Appends a marked block. -CreateIfMissing writes the full template when the file does not exist.
# For .mdc files only the part from the marker on is appended (the front matter stays the file's own).
function Add-MemoryBlock([string]$Path, [string]$TemplateName, [switch]$CreateIfMissing) {
  $full = Get-Template $TemplateName
  if (-not (Test-Path -LiteralPath $Path)) {
    if (-not $CreateIfMissing) { Note 'SKIP' "not found (left alone): $Path"; return }
    $text = ConvertTo-Newline ($full.TrimStart("`n")) "`r`n"
    Invoke-Change "create with memory section: $Path" {
      New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
      [IO.File]::WriteAllText($Path, $text, $Utf8NoBom)
      # uninstall removes a marked section only when it is recorded here (install created the file or appended it)
      Add-ManifestJson @{ kind = 'section'; path = $Path; created = $true }
    }
    return
  }
  $existing = [IO.File]::ReadAllText($Path)
  if ($existing.Contains($Marker)) { Note 'OK' "memory section already present (not recorded as added by this run): $Path"; return }
  if ($existing -match '(?i)<!-- shared-memory:v\d+ -->|Cursor Copy of Claude Memory|_claude\\Cursor Notes') { Note 'WARN' "already has a shared-memory section without the marker; left alone (no duplicate added): $Path"; return }
  $block = $full.Substring($full.IndexOf($Marker))
  $nl = if ($existing.Contains("`r`n") -or -not $existing.Contains("`n")) { "`r`n" } else { "`n" }
  $prefix = if ($existing.Length -eq 0 -or $existing.EndsWith("`n")) { $nl } else { $nl + $nl }
  $add = ConvertTo-Newline ($prefix + $block) $nl
  Invoke-Change "append memory section to: $Path" {
    [IO.File]::AppendAllText($Path, $add, $Utf8NoBom)
    Add-ManifestJson @{ kind = 'section'; path = $Path; created = $false }
  }
}
# The app locks moved out of this package (D-2026-12-09-app-locks-moved-out). Removes the marked lock block
# (<!-- app-locks:v1 -->, this package's own tag) that an older install appended. The rest of the file stays.
function Remove-AppLockBlock([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
  $start = '<!-- app-locks:v1 -->'
  $end = '<!-- /app-locks:v1 -->'
  $t = [IO.File]::ReadAllText($Path)
  if (-not $t.Contains($start)) { return }
  $pattern = '(?s)' + [regex]::Escape($start) + '.*?' + [regex]::Escape($end) + '[ \t]*\r?\n?'
  $new = [regex]::Replace($t, $pattern, '')
  if ($new.Contains($start)) { Note 'WARN' "app lock start marker without end marker, left alone: $Path"; return }
  $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
  Invoke-Change "remove the retired app lock section from: $Path" { [IO.File]::WriteAllText($Path, ($new.TrimEnd() + $nl), $Utf8NoBom) }
}
# PowerShell 5.1 writes \u0027-style escapes and very wide indentation. Undo the escapes (only where the
# backslash is not itself escaped) and re-indent with 2 spaces. Only whitespace outside strings changes.
function Format-Json([string]$Json, [string]$Nl = "`r`n") {
  foreach ($pair in @(@('\u0027', "'"), @('\u003c', '<'), @('\u003e', '>'), @('\u0026', '&'))) {
    $Json = [regex]::Replace($Json, '(?<=(?:^|[^\\])(?:\\\\)*)' + [regex]::Escape($pair[0]), $pair[1])
  }
  $sb = New-Object Text.StringBuilder
  $chars = $Json.ToCharArray(); $indent = 0; $inStr = $false; $esc = $false
  for ($i = 0; $i -lt $chars.Length; $i++) {
    $ch = $chars[$i]
    if ($inStr) {
      [void]$sb.Append($ch)
      if ($esc) { $esc = $false } elseif ($ch -eq [char]'\') { $esc = $true } elseif ($ch -eq [char]'"') { $inStr = $false }
    } elseif ($ch -eq [char]'"') { $inStr = $true; [void]$sb.Append($ch) }
    elseif ($ch -eq [char]'{' -or $ch -eq [char]'[') {
      $close = if ($ch -eq [char]'{') { [char]'}' } else { [char]']' }
      $j = $i + 1; while ($j -lt $chars.Length -and [char]::IsWhiteSpace($chars[$j])) { $j++ }
      if ($j -lt $chars.Length -and $chars[$j] -eq $close) { [void]$sb.Append($ch).Append($close); $i = $j }
      else { $indent++; [void]$sb.Append($ch).Append($Nl).Append('  ' * $indent) }
    } elseif ($ch -eq [char]'}' -or $ch -eq [char]']') { $indent--; [void]$sb.Append($Nl).Append('  ' * $indent).Append($ch) }
    elseif ($ch -eq [char]',') { [void]$sb.Append(',').Append($Nl).Append('  ' * $indent) }
    elseif ($ch -eq [char]':') { [void]$sb.Append(': ') }
    elseif (-not [char]::IsWhiteSpace($ch)) { [void]$sb.Append($ch) }
  }
  return $sb.ToString() + $Nl
}

function Add-ManifestJson([hashtable]$Entry) { $AddedJson.Add('json|' + (ConvertTo-Json -InputObject ([pscustomobject]$Entry) -Compress -Depth 5)) }
function Get-Sha([string]$Path) { return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }
# Creates missing folders and records each one (deepest last) so uninstall can remove them again if empty.
function New-RecordedDir([string]$Dir) {
  $missing = @(); $d = $Dir
  while ($d -and -not (Test-Path -LiteralPath $d)) { $missing = @($d) + $missing; $d = Split-Path $d -Parent }
  foreach ($m in $missing) { New-Item -ItemType Directory -Path $m -Force | Out-Null; Add-ManifestJson @{ kind = 'dir'; path = $m } }
}
# Writes JSON and checks it parses. Keeps the file's newline style and final newline. No backup is kept: the
# original goes to a temporary copy in %TEMP% only while writing, is put back if the new JSON does not parse,
# and that copy is deleted either way (never left next to the live file).
function Write-JsonChecked([string]$Path, $Obj, [string]$Raw, [bool]$Existed) {
  $nl = "`r`n"; if ($Existed -and $Raw -and $Raw.Contains("`n") -and -not $Raw.Contains("`r`n")) { $nl = "`n" }
  $json = Format-Json ($Obj | ConvertTo-Json -Depth 100) $nl
  if ($Existed -and $Raw -and -not $Raw.EndsWith("`n")) { $json = $json.TrimEnd("`r", "`n") }
  New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
  $tmp = $null
  if ($Existed) {
    $tmpRoot = $env:TEMP; if (-not $tmpRoot) { $tmpRoot = [IO.Path]::GetTempPath() }
    $tmp = Join-Path $tmpRoot ('workstation-json-' + [guid]::NewGuid().ToString('N') + '.tmp')
    Copy-Item -LiteralPath $Path -Destination $tmp -Force
  }
  try {
    [IO.File]::WriteAllText($Path, $json, $Utf8NoBom)
    try { [IO.File]::ReadAllText($Path) | ConvertFrom-Json | Out-Null }
    catch { if ($Existed) { Copy-Item -LiteralPath $tmp -Destination $Path -Force } else { Remove-Item -LiteralPath $Path -Force }; throw "written JSON did not parse; restored the original" }
  } finally {
    if ($tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
  }
}
# ---------------------------------------------------------------- final Health check
# Runs Health check -NoPause (read-only, never prompts) and reports the FAIL / WARN counts.
# The manual steps are the phases printed by scripts\setup_guide.py (SETUP-PROMPT.txt is only a pointer).
# Setup is finished only when Health check shows 0 FAIL and 0 WARN and setup_verify.py exits 0.
function Invoke-StatusCheck {
  $ErrorActionPreference = 'Continue'  # PS 5.1: native stderr with 2>&1 must not stop the script
  if ($testMode -or $WhatIf) {
    Write-Host ''
    Write-Host ('  ' + $(if ($WhatIf) { 'Dry run' } else { 'Test mode (-UserHome)' }) + ': not running Health check.') -ForegroundColor Cyan
    return
  }
  $statusRel = [string]$TK.HealthScript
  if (-not $statusRel) { $statusRel = 'health\workstation-status.ps1' }
  $statusPs = Join-Path $BridgeDir $statusRel
  Write-Host ''
  Write-Host "Health check: $statusPs -NoPause" -ForegroundColor White
  if (-not (Test-Path -LiteralPath $statusPs)) { Write-Host "  [FAIL] Health check script not found: $statusPs" -ForegroundColor Red; return }
  $out = @(& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $statusPs -NoPause 2>&1 | ForEach-Object { [string]$_ })
  foreach ($l in $out) { Write-Host $l }
  $fails = @($out | Where-Object { $_ -match '\[FAIL\]' }).Count
  $warns = @($out | Where-Object { $_ -match '\[WARN\]' }).Count
  Write-Host ("  Health check: {0} FAIL, {1} WARN" -f $fails, $warns) -ForegroundColor White
  if ($fails -or $warns) { Write-Host '  Setup is finished only at 0 FAIL and 0 WARN. The remaining setup_guide.py phases usually clear these.' -ForegroundColor Yellow }
  else { Write-Host '  Health check: 0 FAIL, 0 WARN.' -ForegroundColor Green }
}

# ---------------------------------------------------------------- unattended (D-2026-12-23-auto-pc-setup)
# Only the order in SETUP-ID-HISTORY says which setup is newer: a PC whose id is not in this copy's list was set up by a
# newer version (another Claude profile or the clone updated first), so an older plugin copy never rolls it back.
if ($Unattended) {
  $NoPopup = $true
  try {
    $global:WsSetupLock = New-Object System.Threading.Mutex($false, 'Global\workstation-core-setup')
    try { $gotLock = $global:WsSetupLock.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $gotLock = $true }
  } catch { $gotLock = $true }   # no named lock on this PC: go on without it
  if (-not $gotLock) { Write-Host 'Another session is already running PC setup. Nothing to do.'; exit 0 }
  $stNow = $null
  try { $stNow = [IO.File]::ReadAllText((Join-Path $StateDir 'setup-id.json')) | ConvertFrom-Json } catch { $stNow = $null }
  $haveId = [string]$stNow.setup_id
  $ownId = ''; try { $ownId = [IO.File]::ReadAllText((Join-Path $PkgRoot 'SETUP-ID')).Trim() } catch { }
  $history = @(Get-Content -LiteralPath (Join-Path $PkgRoot 'SETUP-ID-HISTORY') -ErrorAction SilentlyContinue | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  if ($haveId -and $haveId -eq $ownId) { Write-Host "PC setup is already up to date ($haveId). Nothing to do."; exit 0 }
  if ($haveId -and $history.Count -and $history -notcontains $haveId) { Write-Host "This PC was set up by a newer version ($haveId) than this copy ($ownId). Nothing to do."; exit 0 }
  $theClone = [string]$stNow.clone
  if ($theClone -and -not $UsePackageHome -and (Test-Path -LiteralPath (Join-Path $theClone '.git')) -and
      ([IO.Path]::GetFullPath($theClone).TrimEnd('\', '/') -ine [IO.Path]::GetFullPath($PkgRoot).TrimEnd('\', '/'))) {
    $why = ''
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { $why = 'git was not found' }
    else {
      $branch = [string](& git -C $theClone rev-parse --abbrev-ref HEAD)
      $changes = @(& git -C $theClone status --porcelain)
      if ($branch -ne 'main') { $why = "it is on branch $branch, not main" }
      elseif ($changes.Count) { $why = "it has $($changes.Count) uncommitted change(s)" }
      elseif ($WhatIf) { Write-Host "WOULD update the clone $theClone and run its install.ps1 -Unattended. Nothing changed."; exit 0 }
      else {
        & git -C $theClone pull --ff-only --quiet
        if ($LASTEXITCODE -ne 0) { $why = 'git pull --ff-only failed' }
      }
    }
    if ($why) { Write-Host "This PC runs the toolkit from the clone $theClone, and that clone was left as it is: $why. PC setup did not run." -ForegroundColor Yellow; exit 5 }
    Write-Host "Running setup from this PC's clone: $theClone"
    $fwd = @{}; foreach ($k in $PSBoundParameters.Keys) { $fwd[$k] = $PSBoundParameters[$k] }
    & (Join-Path $theClone 'install.ps1') @fwd
    exit $LASTEXITCODE
  }
}

# ---------------------------------------------------------------- package home (D-2026-12-18-no-clone-setup)
# A plugin copy's folder name changes with every version, and a downloaded copy is temporary, so the toolkit and the
# shortcuts need a fixed home. Not a git clone (and not already the home): copy the package into
# %LOCALAPPDATA%\Workstation\package and run the copy there, with the same parameters. A clone stays the package.
$PkgHome = Join-Path $StateDir 'package'
$CopySkip = @('.git', '.in_use', '.venv', '.tools', 'local.toml', '__pycache__', 'shortcuts', '.pytest_cache')
$inClone = Test-Path -LiteralPath (Join-Path $PkgRoot '.git')
$atHome = ([IO.Path]::GetFullPath($PkgRoot).TrimEnd('\')) -ieq ([IO.Path]::GetFullPath($PkgHome).TrimEnd('\'))
if (-not $inClone -and -not $atHome -and -not $NoRelocate) {
  # A PC set up from a git clone keeps that clone: a second toolkit copy would split the shortcuts and the hook pack.
  $prevClone = ''
  try {
    $st = Join-Path $StateDir 'setup-id.json'
    if (Test-Path -LiteralPath $st) { $prevClone = [string](([IO.File]::ReadAllText($st) | ConvertFrom-Json).clone) }
  } catch { $prevClone = '' }
  if ($prevClone -and -not $UsePackageHome -and (Test-Path -LiteralPath (Join-Path $prevClone '.git'))) {
    Write-Host ("This PC runs the toolkit from the clone $prevClone. Update that clone (git -C `"$prevClone`" pull --ff-only) " +
      "and run its install.ps1, or re-run with -UsePackageHome to move to the package home. Nothing changed.") -ForegroundColor Yellow
    exit 5
  }
  if ($WhatIf) {
    Note 'WOULD' "copy this package ($PkgRoot) to the package home $PkgHome and run from there (it is not a git clone). This dry run reads from $PkgRoot."
  } else {
    Write-Host "Copying the package to its fixed home: $PkgHome" -ForegroundColor White
    $newHome = "$PkgHome.new"
    try {
      if (Test-Path -LiteralPath $newHome) { Remove-Item -LiteralPath $newHome -Recurse -Force }
      New-Item -ItemType Directory -Path $newHome -Force | Out-Null
      Get-ChildItem -LiteralPath $PkgRoot -Force | Where-Object { $CopySkip -notcontains $_.Name } | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $newHome -Recurse -Force
      }
      # The generated .lnk files live in <home>\shortcuts: keep them across the swap (install refreshes them).
      $oldLinks = Join-Path $PkgHome 'shortcuts'
      if (Test-Path -LiteralPath $oldLinks) { Move-Item -LiteralPath $oldLinks -Destination (Join-Path $newHome 'shortcuts') }
      if (Test-Path -LiteralPath $PkgHome) { Remove-Item -LiteralPath $PkgHome -Recurse -Force }
      Rename-Item -LiteralPath $newHome -NewName (Split-Path $PkgHome -Leaf)
    } catch {
      Write-Host "Could not copy the package to $PkgHome -- $($_.Exception.Message)" -ForegroundColor Red
      if (Test-Path -LiteralPath $newHome) { Remove-Item -LiteralPath $newHome -Recurse -Force -ErrorAction SilentlyContinue }
      exit 1
    }
    $fwd = @{}; foreach ($k in $PSBoundParameters.Keys) { $fwd[$k] = $PSBoundParameters[$k] }
    & (Join-Path $PkgHome 'install.ps1') @fwd
    exit $LASTEXITCODE
  }
}

# ---------------------------------------------------------------- pieces (every part is optional)
$PieceText = [ordered]@{
  memory    = 'Projects folders, the shared memory folder and its link, the Claude Code memory setting (every profile and WSL), the Projects AGENTS.md block'
  shortcuts = 'Toolkit and Desktop shortcuts (Health check, Desktop Commander, Claude Code launchers). Workstation setup is always made'
  cursor    = 'Cursor copy of the plugin (it refreshes itself from main afterwards)'
  cleanup   = 'Remove what older setups left: old backup folders, the old cache task, the extra command-line plugin copy'
  paste     = 'Paste the instruction texts into each Claude and Cursor settings box, one at a time'
}
$setupStampPath = Join-Path $StateDir 'setup-id.json'
$Chosen = New-Object System.Collections.Generic.List[string]
$fromSaved = $false
if ($Pieces) { $want = @($Pieces | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ }) }
else {
  $want = @()
  try { if (Test-Path -LiteralPath $setupStampPath) { $want = @(([IO.File]::ReadAllText($setupStampPath) | ConvertFrom-Json).pieces | Where-Object { $_ }) } } catch { $want = @() }
  $fromSaved = [bool]$want.Count
  if (-not $want.Count) { $want = @('all') }
}
if ($want -contains 'all') { $want = @($PieceText.Keys) }
$bad = @(@($want) + @($Skip | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ -and $_ -ne 'all' }) | Where-Object { -not $PieceText.Contains($_) })
if ($bad.Count) { Write-Host ("Unknown part(s): " + ($bad -join ', ') + ". Use: " + (@($PieceText.Keys) -join ', ') + ', all') -ForegroundColor Red; exit 1 }
$skipSet = @($Skip | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim().ToLowerInvariant() } | Where-Object { $_ })
foreach ($k in $PieceText.Keys) { if ($want -contains $k -and $skipSet -notcontains $k) { $Chosen.Add($k) } }
# Menu: only for a person at the window (double-click), never for an agent, a test or a dry run.
$interactive = -not $Pieces -and -not $NoPopup -and -not $testMode -and -not $WhatIf -and -not $env:CI -and [Environment]::UserInteractive
if ($interactive) { try { $interactive = -not [Console]::IsInputRedirected } catch { $interactive = $false } }
if ($interactive) {
  while ($true) {
    Write-Host ''
    Write-Host 'Parts to set up on this PC (type a number to switch it on or off, then Enter; Enter alone to go on):' -ForegroundColor White
    $i = 0
    foreach ($k in $PieceText.Keys) { $i++; Write-Host ("  {0}. [{1}] {2,-9} {3}" -f $i, $(if ($Chosen.Contains($k)) { 'x' } else { ' ' }), $k, $PieceText[$k]) }
    $ans = Read-Host 'Number'
    if (-not $ans) { break }
    $n = 0
    if ([int]::TryParse($ans.Trim(), [ref]$n) -and $n -ge 1 -and $n -le $PieceText.Count) {
      $k = @($PieceText.Keys)[$n - 1]
      if ($Chosen.Contains($k)) { [void]$Chosen.Remove($k) } else { $Chosen.Add($k) }
    }
  }
}
$PieceOn = @{}; foreach ($k in $PieceText.Keys) { $PieceOn[$k] = $Chosen.Contains($k) }
# The package home is this package's own folder: record it so uninstall.ps1 can remove it.
if ($atHome -and -not $WhatIf -and -not $testMode) { Add-ManifestJson @{ kind = 'package-home'; path = $PkgHome } }

# ---------------------------------------------------------------- start
Write-Host ''
Write-Host ('Workstation setup install' + $(if ($WhatIf) { '  (DRY RUN: nothing will change)' } else { '' })) -ForegroundColor White
Write-Host "  User home     : $UserHome"
Write-Host "  Projects root : $ProjectsRoot"
Write-Host "  Claude key    : $ProjectKey"
Write-Host "  Memory store  : $Store"
Write-Host "  Junction      : $LinkPath"
Write-Host "  Startup folder: $StartupFolder"
Write-Host "  Toolkit       : $BridgeDir"
Write-Host "  Runtime folder: $StateDir"
Write-Host ("  Parts         : " + $(if ($Chosen.Count) { $Chosen -join ', ' } else { 'none (preflight, config, stamp and Health check only)' }) + $(if ($fromSaved -and -not $interactive) { ' (as chosen last time)' } else { '' }))
Write-Host ''

$isAdmin = $false
try { $isAdmin = (New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())).IsInRole((New-Object Security.Principal.SecurityIdentifier 'S-1-5-32-544')) } catch { $isAdmin = $false }
if ($isAdmin) { Note 'WARN' 'running elevated. This script is meant for a normal PowerShell window; files will still go to the current user.' }
if (-not (Test-Path -LiteralPath $Templates)) { Note 'ERROR' "templates folder not found next to this script: $Templates"; exit 1 }

# 0. Preflight (read-only). Stops on CONFLICT unless -AcceptConflicts.
$Preflight = $null
$pfScript = Join-Path $PkgRoot 'preflight.ps1'
if (-not (Test-Path -LiteralPath $pfScript)) { Note 'ERROR' "preflight.ps1 not found next to this script: $pfScript"; exit 1 }
$pfArgs = @{ ProjectsRoot = $ProjectsRoot; StartupFolder = $StartupFolder; PassThru = $true }
if ($testMode) { $pfArgs.UserHome = $UserHome }
if ($ReportDir) { $pfArgs.ReportDir = $ReportDir }
try { $Preflight = @(& $pfScript @pfArgs) | Where-Object { $_ -and $_.PSObject.Properties['Findings'] } | Select-Object -Last 1 }
catch {
  $ii = $_.InvocationInfo
  $where = if ($ii -and $ii.ScriptName) { " at $(Split-Path $ii.ScriptName -Leaf) line $($ii.ScriptLineNumber): $($ii.Line.Trim())" } else { '' }
  Note 'ERROR' "preflight failed: $($_.Exception.Message)$where"
  exit 1
}
if (-not $Preflight) { Note 'ERROR' 'preflight returned no result'; exit 1 }
Write-Host ''
if ($Preflight.Conflicts -gt 0) {
  if ($AcceptConflicts) { Note 'WARN' "preflight found $($Preflight.Conflicts) CONFLICT(s); continuing because -AcceptConflicts was given. Report: $($Preflight.ReportPath)" }
  elseif ($WhatIf) { Note 'WARN' "preflight found $($Preflight.Conflicts) CONFLICT(s). A real run STOPS here until they are resolved (or -AcceptConflicts after review). Dry run continues. Report: $($Preflight.ReportPath)" }
  else {
    Note 'ERROR' "preflight found $($Preflight.Conflicts) CONFLICT(s). Nothing was changed. Resolve them (report: $($Preflight.ReportPath)), or re-run with -AcceptConflicts after the user reviewed the report."
    exit 2
  }
} else { Note 'OK' "preflight: no conflicts (report: $($Preflight.ReportPath))" }
Write-Host ''

if ($PieceOn.memory) {
  # 1. Projects root layout (create missing folders only; never move anything)
  Ensure-Dir $ProjectsRoot 'Projects root'
  foreach ($sub in @('active', '_archive', '_scratch', '_claude')) { Ensure-Dir (Join-Path $ProjectsRoot $sub) "layout folder $sub" }
  if (Test-Path -LiteralPath $ProjectsRoot) {
    $extra = @(Get-ChildItem -LiteralPath $ProjectsRoot -Force | Where-Object { (@('active', '_archive', '_scratch', '_claude', '_refs', 'AGENTS.md') + @($TK.LegacyFolders)) -notcontains $_.Name -and $_.Name -notlike '.*' })
    if ($extra.Count -gt 0) { Note 'INFO' ("$($extra.Count) other item(s) in the Projects root (not moved). See REORGANIZE.md: " + (($extra | Select-Object -First 8 | ForEach-Object Name) -join ', ')) }
  }

  # 2. No memory sync: Cursor edits the live store below. No Cursor Notes folder, no copy, no task.
  #    (Older installs had a Claude-Memory-To-Cursor-Sync task, a Cursor copy, and Cursor Notes; preflight flags the task/copy as retired.)

  # 3. Memory store (empty starter files only if missing)
  Ensure-Dir $Store 'memory store'
  Ensure-Dir (Join-Path $Store '_unassigned') 'memory _unassigned'
  Ensure-Dir (Join-Path $Store '_archive') 'memory _archive'
  New-FileIfMissing (Join-Path $Store 'MEMORY.md') 'MEMORY.md'
  New-FileIfMissing (Join-Path $Store '_unassigned\INDEX.md') 'unassigned-INDEX.md'
  Add-MemoryBlock (Join-Path $WorkingMem 'CLAUDE.md') 'working-memory-CLAUDE.md' -CreateIfMissing

  # Safety check (read only): autoMemoryDirectory must be the junction path, not the store itself. The current
  # guard leaves that case alone, but older guard versions treated the store as a stray folder and deleted it.
  # As a safety net, do not install or wire the guard at all in that case.
  $AutoMemAtStore = $false
  if (Test-Path -LiteralPath $SettingsPath) {
    try {
      $am = ([IO.File]::ReadAllText($SettingsPath) | ConvertFrom-Json).autoMemoryDirectory
      if ($am -and ((Resolve-UserPath ([string]$am)) -ieq $Store)) { $AutoMemAtStore = $true }
    } catch { }
  }
  if ($AutoMemAtStore) {
    Note 'WARN' "REFUSED: autoMemoryDirectory in $SettingsPath points straight at the store ($Store), not at the junction path. Older guard versions could delete the store in that setup, so as a safety net the guard is not installed or wired and settings.json is not changed. Fix it by hand (README.md > Troubleshooting), then re-run install.ps1."
  }

  # 5. No guard script or guard config is written. memory-link-guard.ps1 runs from the workstation-core plugin and finds
  #    the store through the junction below (an existing ~\.claude\hooks\memory-link-guard.config.json is still read).

  # 6. Junction ~\.claude\projects\<key>\memory -> store
  $DeferHook = $false
  $link = Get-Item -LiteralPath $LinkPath -Force -ErrorAction SilentlyContinue
  if (-not $link) {
    Invoke-Change "create junction $LinkPath -> $Store" {
      New-RecordedDir (Split-Path $LinkPath -Parent)
      New-Item -ItemType Junction -Path $LinkPath -Target $Store | Out-Null
      $AddedLinks.Add($LinkPath)
    }
  } elseif ($link.LinkType) {
    $targets = @($link.Target | ForEach-Object { ($_ -replace '^\\\?\?\\', '').TrimEnd('\') })
    if ($targets -contains $Store) { Note 'OK' "junction already points at the store: $LinkPath" }
    else { Note 'WARN' ("$LinkPath is a $($link.LinkType) to '" + ($targets -join ';') + "', not the store. Left alone; include that target in MIGRATION.md. The guard hook will re-point the link (it never deletes the old target's files).") }
  } else {
    $n = @(Get-ChildItem -LiteralPath $LinkPath -Force -Recurse -ErrorAction SilentlyContinue).Count
    if ($n -eq 0) {
      Invoke-Change "replace EMPTY folder with junction: $LinkPath -> $Store" {
        [IO.Directory]::Delete($LinkPath)
        New-Item -ItemType Junction -Path $LinkPath -Target $Store | Out-Null
        $AddedLinks.Add($LinkPath)
      }
    } else {
      $DeferHook = $true
      Note 'WARN' "$LinkPath is a real folder with $n item(s). NOT replaced. Do MIGRATION.md first, then move that folder aside and re-run install.ps1. autoMemoryDirectory is not set until then, so the plugin's memory-link guard stays inactive on this PC (it would otherwise move those notes on its own)."
    }
  }

  # 6b. ~\.claude\working-memory is not created, checked or removed. Older installs may have left a
  #     junction there for Claude chat. Leave it. It is harmless. Claude Code uses $LinkPath (section 6).
  Note 'OK' '~\.claude\working-memory is not created or checked. A leftover junction is harmless and was left as it is.'

  # 6c. No hook files are copied into ~\.claude\hooks or ~\.cursor\hooks. context-guard.ps1, pr-closeout-nudge.ps1,
  #     memory-link-guard.ps1 and handoff-at-80.py run from the workstation-core plugin (decision D-2026-11-26-hooks-in-plugin).

  # 7. ~\.claude\settings.json: merge autoMemoryDirectory, keep everything else. No hooks and no statusLine (they come from the workstation-core plugin). Does not change autoMode or a remote-control startup flag.
  $settings = $null; $settingsOk = $true; $settingsExisted = Test-Path -LiteralPath $SettingsPath
  if ($AutoMemAtStore) {
    $settingsOk = $false
    Note 'SKIP' "settings.json left unchanged (see the REFUSED warning): $SettingsPath"
    if (Select-String -LiteralPath $SettingsPath -Pattern 'memory-link-guard\.ps1' -Quiet) { Note 'WARN' 'the guard hook is ALREADY wired while autoMemoryDirectory points at the store: do not start Claude Code until autoMemoryDirectory is fixed.' }
  } elseif ($settingsExisted) {
    try {
      $raw = [IO.File]::ReadAllText($SettingsPath)
      if ($raw.Trim()) { $settings = $raw | ConvertFrom-Json } else { $settings = New-Object psobject }
    } catch { $settingsOk = $false; Note 'ERROR' "could not parse $SettingsPath (left unchanged): $($_.Exception.Message)" }
  } else { $settings = New-Object psobject }
  if ($settingsOk) {
    $changes = @()
    # First install on this profile = no manifest yet. Only then is something that is already in place recorded as
    # pre-existing (a later run finds what an earlier install of this package set, and must not claim it).
    $firstInstall = -not (Test-Path -LiteralPath $ManifestPath)
    $oldAuto = $null; $hadAuto = [bool]$settings.PSObject.Properties['autoMemoryDirectory']
    if ($hadAuto) { $oldAuto = [string]$settings.autoMemoryDirectory }
    if ($DeferHook -and $oldAuto -ne $AutoMemValue) {
      Note 'WARN' "autoMemoryDirectory NOT set yet ($LinkPath is a real folder with notes). Re-run install.ps1 after the migration."
    } elseif ($oldAuto -ne $AutoMemValue) {
      if ($oldAuto) { Note 'WARN' "autoMemoryDirectory was '$oldAuto'. Include that folder in MIGRATION.md (uninstall.ps1 puts that value back from the install record)." }
      if ($hadAuto) { $settings.autoMemoryDirectory = $AutoMemValue }
      else { $settings | Add-Member -NotePropertyName autoMemoryDirectory -NotePropertyValue $AutoMemValue }
      $changes += "autoMemoryDirectory = $AutoMemValue"
      # uninstall restores exactly this: the prior value, or no key at all
      Add-ManifestJson @{ kind = 'automem'; target = 'claude'; value = $AutoMemValue; hadPrior = $hadAuto; prior = $(if ($hadAuto) { $oldAuto } else { $null }) }
    } else {
      Note 'OK' "autoMemoryDirectory already $AutoMemValue"
      if ($DeferHook) { Note 'WARN' "autoMemoryDirectory is already set while $LinkPath is a real folder: the plugin's memory-link guard will move those notes into the store at the next Claude Code session. Do MIGRATION.md first." }
      if ($firstInstall) { Add-ManifestJson @{ kind = 'automem-preexisting'; target = 'claude'; value = $AutoMemValue } }
    }

    # Hooks: memory-link-guard (SessionStart, PreToolUse Write|Edit), context-guard (Stop, PreCompact) and pr-closeout-nudge
    # (PostToolUse) come from the workstation-core plugin (hooks\hooks.json; decision D-2026-11-26-hooks-in-plugin).
    # Install adds no hook entries and no statusLine here. Entries and a statusLine an older install added stay; the
    # plugin copy of each script stays quiet for an event an older copy still handles, so nothing runs twice.
    $pendingS = New-Object System.Collections.Generic.List[object]

    if ($changes.Count -gt 0) {
      $what = "update $SettingsPath (" + ($changes -join '; ') + ')'
      Invoke-Change $what {
        Write-JsonChecked $SettingsPath $settings $raw $settingsExisted
        foreach ($p in $pendingS) { Add-ManifestJson $p }
      }
    }
  }

  # 7d. Every other Claude Code profile on this PC (ClaudeProfiles in toolkit.psd1, plus any ~\.claude-* folder with
  #     plugins\installed_plugins.json) uses the same store through the same link: autoMemoryDirectory = $AutoMemValue
  #     in its settings.json (D-2026-12-22-memory-all-profiles). A profile already set to another value is left alone.
  if (-not $AutoMemAtStore -and -not $DeferHook) {
    $profNames = New-Object System.Collections.Generic.List[string]
    foreach ($n in @($TK.ClaudeProfiles)) { if ($n -and -not $profNames.Contains([string]$n)) { $profNames.Add([string]$n) } }
    foreach ($d in @(Get-ChildItem -LiteralPath $UserHome -Directory -Force -Filter '.claude-*' -ErrorAction SilentlyContinue)) {
      if ((Test-Path -LiteralPath (Join-Path $d.FullName 'plugins\installed_plugins.json')) -and -not $profNames.Contains($d.Name)) { $profNames.Add($d.Name) }
    }
    foreach ($pn in $profNames) {
      $pDir = Join-Path $UserHome $pn
      $pSet = Join-Path $pDir 'settings.json'
      $pExisted = Test-Path -LiteralPath $pSet
      $pRaw = ''; $pObj = $null
      try {
        if ($pExisted) { $pRaw = [IO.File]::ReadAllText($pSet) }
        if ($pRaw.Trim()) { $pObj = $pRaw | ConvertFrom-Json } else { $pObj = New-Object psobject }
      } catch { Note 'ERROR' "could not parse $pSet (left unchanged): $($_.Exception.Message)"; continue }
      $pCur = $null; if ($pObj.PSObject.Properties['autoMemoryDirectory']) { $pCur = [string]$pObj.autoMemoryDirectory }
      if ($pCur -eq $AutoMemValue) { Note 'OK' "$pn uses the shared store: autoMemoryDirectory already $AutoMemValue"; continue }
      if ($pCur) { Note 'WARN' "$pn has autoMemoryDirectory '$pCur', not the shared store link: left alone (include that folder in MIGRATION.md, then set it to $AutoMemValue)"; continue }
      $pObj | Add-Member -NotePropertyName autoMemoryDirectory -NotePropertyValue $AutoMemValue
      Invoke-Change "$pn shares the store: set autoMemoryDirectory = $AutoMemValue in $pSet" {
        if (-not (Test-Path -LiteralPath $pDir)) { New-RecordedDir $pDir }
        Write-JsonChecked $pSet $pObj $pRaw $pExisted
        Add-ManifestJson @{ kind = 'automem'; target = $pn; value = $AutoMemValue; hadPrior = $false; prior = $null; createdFile = (-not $pExisted) }
      }
    }
  }

  # 7e. Claude Code inside WSL (default distro) uses the same store: scripts\wsl-memory-link.py makes the link
  #     ~/.claude/projects/<key>/memory -> the store and sets autoMemoryDirectory in each WSL profile
  #     (D-2026-12-22-memory-all-profiles). No WSL, or no Claude Code in it: skipped. Test mode never touches WSL.
  if (-not $AutoMemAtStore -and -not $DeferHook) {
    $wslPy = Join-Path $PSScriptRoot 'scripts\wsl-memory-link.py'
    $wslExe = $null
    if (-not $testMode -and ($env:OS -eq 'Windows_NT')) { $wslExe = Get-Command wsl.exe -ErrorAction SilentlyContinue | Select-Object -First 1 }
    if ($testMode) { Note 'SKIP' 'test mode (-UserHome): WSL memory link not checked' }
    elseif (-not $wslExe) { Note 'SKIP' 'no WSL on this PC: WSL memory link not needed' }
    elseif (-not (Test-Path -LiteralPath $wslPy)) { Note 'ERROR' "not found: $wslPy" }
    else {
      $ErrorActionPreference = 'Continue'
      $distros = @(& $wslExe.Source -l -q 2>$null | ForEach-Object { ("$_" -replace "`0", '').Trim() } | Where-Object { $_ })
      $ErrorActionPreference = 'Stop'
      if (-not $distros.Count) { Note 'SKIP' 'no WSL distro installed: WSL memory link not needed' }
      else {
        $wslFull = [IO.Path]::GetFullPath($wslPy)
        $wslLin = '/mnt/' + $wslFull.Substring(0, 1).ToLowerInvariant() + ($wslFull.Substring(2) -replace '\\', '/')
        $wslArgs = @('--', 'python3', $wslLin, '--store', ($Store -replace '\\', '/'), '--projects-root', ($ProjectsRoot -replace '\\', '/'))
        if ($WhatIf) { $wslArgs += '--dry-run' }
        $ErrorActionPreference = 'Continue'
        try { $wslOut = @(& $wslExe.Source @wslArgs 2>&1 | ForEach-Object { "$_" } | Where-Object { $_.Trim() }); $wslCode = $LASTEXITCODE }
        catch { $wslOut = @("$($_.Exception.Message)"); $wslCode = 1 }
        $ErrorActionPreference = 'Stop'
        if ($wslCode) { Note 'WARN' ("WSL memory link did not run (exit $wslCode): " + (($wslOut | Select-Object -Last 2) -join ' ')) }
        else {
          foreach ($l in $wslOut) { if ($l -match '^(DONE|WOULD|OK|SKIP|WARN) (.*)$') { Note $Matches[1] ('WSL ' + $Matches[2]) } }
          if (-not $WhatIf -and @($wslOut | Where-Object { $_ -like 'DONE *' }).Count) { Add-ManifestJson @{ kind = 'wsl-memory'; store = $Store; projectsRoot = $ProjectsRoot } }
        }
      }
    }
  }

  # 7c. No third-party installs (decision D-2026-11-26-no-third-party-installs): no MCP servers, no other Claude Code
  #     plugins and no pluginConfigs. What an older install added stays as it is.

  # 7b. ~\.cursor\hooks.json is not changed. The Cursor 80% handoff (handoff-at-80.py), the memory-link guard and the
  #     pr-closeout nudge come from the workstation-core Cursor plugin (hooks\cursor-hooks.json; decision
  #     D-2026-11-26-hooks-in-plugin). Entries an older install added stay until the owner removes them (uninstall.ps1).

  # 8. Rule files. Claude Code and the Cursor desktop app (not Claude chat; hooks/README.md) get the memory and lock rules from the workstation-core plugin's
  #    SessionStart hook (hooks\rules-inject.ps1), so ~\.claude\CLAUDE.md and ~\.cursor\rules\*.mdc are not
  #    created or appended any more. Blocks an older install appended there stay; only their old paths are fixed.
  $RepoRulesMdc = Join-Path $UserHome '.cursor\rules\repo-rules.mdc'
  foreach ($rf in @((Join-Path $DotClaude 'CLAUDE.md'), $CursorRule, $RepoRulesMdc)) { Remove-AppLockBlock $rf }
  # Projects root guide is AGENTS.md. Do not create or edit a root CLAUDE.md.
  $RootAgentsMd = Join-Path $ProjectsRoot 'AGENTS.md'
  $RootClaudeMd = Join-Path $ProjectsRoot 'CLAUDE.md'
  if (Test-Path -LiteralPath $RootClaudeMd) {
    Note 'WARN' "root CLAUDE.md still exists: $RootClaudeMd. Fold its content into AGENTS.md (keep every rule, drop exact duplicates), then delete the CLAUDE file. Install does not change that file."
  }
  Add-MemoryBlock $RootAgentsMd 'projects-AGENTS.md' -CreateIfMissing
  Remove-AppLockBlock $RootAgentsMd
} else { Note 'SKIP' 'part memory not chosen: Projects folders, memory folder, its link and the memory setting left as they are' }
# Claude's instruction texts (instructions\ in the package) are pasted by hand; install never edits them.
# Instructions for Claude are account-level (not on disk): only a reminder.
# Chat no longer writes local memory (personal account verified 2026-11-03; work account unverified).
Note 'TODO' 'Reminder: paste the texts in instructions\ (see instructions\README.md): Claude account Instructions, each Claude Project, ~/.claude/CLAUDE.md, the cloud environment Setup script, Cursor User Rules. Account-level, cannot be checked on disk. Skip any already done.'
Note 'INFO' 'Online Memory (Settings > Your Claude > Memory) is separate and not synced. Personal account verified 2026-11-03; work account unverified.'

# 9. Toolkit: runs straight from this package's toolkit folder (no copy). Write the runtime config the scripts read
#    (%LOCALAPPDATA%\<StateFolder>\<ConfigFile>: projectsRoot), then create the shortcuts in <package>\<ShortcutFolder>
#    (resolved from this script's folder; the .lnk files are gitignored).
if (-not (Test-Path -LiteralPath $BridgeDir)) { Note 'ERROR' "toolkit folder missing from the package: $BridgeDir" }
else { Note 'OK' "toolkit runs from the package (nothing copied under $ProjectsRoot): $BridgeDir" }
$gitDir = Join-Path $PkgRoot '.git'
if (Test-Path -LiteralPath $gitDir) {
  $ErrorActionPreference = 'Continue'
  $br = $null; try { $br = (& git -C $PkgRoot rev-parse --abbrev-ref HEAD 2>$null | Select-Object -First 1) } catch { }
  $ErrorActionPreference = 'Stop'
  if ($br -and @('main', 'master') -notcontains [string]$br) { Note 'WARN' "this clone is on branch '$br', not main: the shortcuts run whatever is checked out here. Switch it back to main." }
  elseif ($br) { Note 'OK' "package clone is on $br (the toolkit runs what is checked out)" }
  else { Note 'INFO' "could not read this clone's branch with git (keep it on main: the toolkit runs what is checked out)" }
}
$cfgWant = [ordered]@{ projectsRoot = $ProjectsRoot; toolkit = $BridgeDir }
$cfgText = (ConvertTo-Json -InputObject ([pscustomobject]$cfgWant)) + "`r`n"
$cfgCur = $null
if (Test-Path -LiteralPath $WsConfig) { try { $cfgCur = [IO.File]::ReadAllText($WsConfig) | ConvertFrom-Json } catch { } }
if ($cfgCur -and ([string]$cfgCur.projectsRoot -ieq $ProjectsRoot) -and ([string]$cfgCur.toolkit -ieq $BridgeDir)) { Note 'OK' "runtime config up to date: $WsConfig" }
elseif (Test-Path -LiteralPath $WsConfig) {
  Invoke-Change "update runtime config $WsConfig (projectsRoot = $ProjectsRoot; toolkit = $BridgeDir)" {
    [IO.File]::WriteAllText($WsConfig, $cfgText, $Utf8NoBom)
  }
} else {
  Invoke-Change "create runtime config $WsConfig (projectsRoot = $ProjectsRoot; toolkit = $BridgeDir)" {
    New-RecordedDir $StateDir
    [IO.File]::WriteAllText($WsConfig, $cfgText, $Utf8NoBom)
    Add-ManifestJson @{ kind = 'file'; path = $WsConfig; sha256 = (Get-Sha $WsConfig) }
  }
}
# The Workstation setup shortcut (Always = $true in toolkit.psd1) is made on every run, part or not: it is how the
# owner re-runs setup later (D-2026-12-22-setup-shortcut-always). The other shortcuts come only with part shortcuts.
$scAlwaysOnly = -not $PieceOn.shortcuts
$scList = @($TK.Shortcuts | Where-Object { $_ -and (-not $scAlwaysOnly -or $_.Always -eq $true) })
if ($scList.Count) {
  if ($scAlwaysOnly) { Note 'INFO' ('part shortcuts not chosen: only the ' + (($scList | ForEach-Object { $_.Name }) -join ', ') + ' shortcut is made (always made, so setup can be re-run later)') }
  $shortcutScript = Join-Path $BridgeDir $TK.ShortcutsInstaller
  $scDir = [IO.Path]::GetFullPath((Join-Path $PkgRoot $TK.ShortcutFolder)).TrimEnd('\')
  $rcDir = Join-Path $scDir 'rc'
  $rcState = 'absent'
  if (Test-Path -LiteralPath $rcDir -PathType Container) {
    $rcItem = Get-Item -LiteralPath $rcDir -Force
    if ($rcItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { $rcState = 'link' }
    elseif (-not (Get-ChildItem -LiteralPath $rcDir -Force -ErrorAction SilentlyContinue)) { $rcState = 'empty' }
    else { $rcState = 'busy' }
  }
  if ($scAlwaysOnly) { $rcState = 'absent' }
  if ($rcState -eq 'empty') {
    if ($WhatIf) { Note 'WOULD' "remove empty folder $rcDir" }
    elseif ($testMode) { Note 'SKIP' "test mode: would remove empty folder $rcDir" }
    else { Remove-Item -LiteralPath $rcDir -Force -ErrorAction SilentlyContinue; Note 'DONE' "removed empty folder $rcDir" }
  } elseif ($rcState -eq 'link') { Note 'WARN' "left $rcDir alone (it is a link)" }
  elseif ($rcState -eq 'busy') { Note 'OK' "left $rcDir alone (it still has files)" }
  if ($testMode) { $DesktopDir = Join-Path $UserHome 'Desktop' }
  else {
    $DesktopDir = [Environment]::GetFolderPath('Desktop')
    if (-not $DesktopDir) { $DesktopDir = Join-Path $UserHome 'Desktop' }
  }
  if ($DesktopDir) { $DesktopDir = [IO.Path]::GetFullPath($DesktopDir).TrimEnd('\') }
  $launchLib = Join-Path $BridgeDir 'claude-launch\claude-launch-lib.ps1'
  if (Test-Path -LiteralPath $launchLib) { . $launchLib }
  $deskNames = @($scList | Where-Object { $_.Desktop -eq $true } | ForEach-Object { $_.Name })
  $deskNote = ''
  if ($deskNames -and $DesktopDir) { $deskNote = " Desktop links ($($deskNames -join ', ')) also go in '$DesktopDir'." }
  $shortcutPlan = "create manual links in '$scDir': " + (($scList | ForEach-Object { $_.Name }) -join ', ') + '.' + $deskNote + ' No sign-in link. WSL links only when wsl -l -q lists a distro.'
  if ((Test-Path -LiteralPath $launchLib) -and $DesktopDir) {
    $handMade = Get-HandMadeDesktopLinks -DesktopDir $DesktopDir -Shortcuts $scList -ToolkitDir $BridgeDir
    foreach ($lp in $handMade) {
      if (-not $lp) { continue }
      if ($WhatIf -or $testMode) { Note 'WOULD' "replace hand-made Desktop link $lp (no backup kept)" }
      else { Note 'INFO' "hand-made Desktop link will be replaced (no backup kept): $lp" }
    }
  }
  if ($testMode) { Note 'SKIP' "test mode (-UserHome): not running $(Split-Path $shortcutScript -Leaf). It would $shortcutPlan" }
  elseif ($WhatIf) { Note 'WOULD' "run $shortcutScript -LinkDir `"$scDir`" -DesktopDir `"$DesktopDir`" -NoPause$(if ($scAlwaysOnly) { ' -AlwaysOnly' }): $shortcutPlan" }
  elseif (-not (Test-Path -LiteralPath $shortcutScript)) { Note 'ERROR' "not found: $shortcutScript" }
  else {
    $scDirPre = Test-Path -LiteralPath $scDir
    $scPre = @{}; foreach ($sc in $scList) { $scPre[$sc.Name] = Test-Path -LiteralPath (Join-Path $scDir "$($sc.Name).lnk") }
    $scRecorded = @()
    if (Test-Path -LiteralPath $ManifestPath) {
      foreach ($ln in @([IO.File]::ReadAllLines($ManifestPath) | Where-Object { $_ -like 'json|*' })) {
        try { $j = $ln.Substring(5) | ConvertFrom-Json; if ($j.kind -eq 'shortcut') { $scRecorded += $j } } catch { }
      }
    }
    $hostExe = 'powershell.exe'
    if ($env:OS -ne 'Windows_NT') { $hostExe = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName }
    $scArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $shortcutScript, '-LinkDir', $scDir, '-StartupDir', $StartupFolder, '-DesktopDir', $DesktopDir, '-NoPause')
    if ($scAlwaysOnly) { $scArgs += '-AlwaysOnly' }
    & $hostExe @scArgs
    $scExit = $LASTEXITCODE
    if (-not $scDirPre -and (Test-Path -LiteralPath $scDir)) { Add-ManifestJson @{ kind = 'shortcut-dir'; path = $scDir } }
    foreach ($sc in $scList) {
      $lp = Join-Path $scDir "$($sc.Name).lnk"
      $want = Join-Path $BridgeDir $sc.Script
      $rec = @($scRecorded | Where-Object { [string]$_.path -ieq $lp })
      if ((Test-Path -LiteralPath $lp) -and (-not $scPre[$sc.Name] -or ($rec.Count -and -not @($rec | Where-Object { [string]$_.script -ieq $want }).Count))) { Add-ManifestJson @{ kind = 'shortcut'; path = $lp; script = $want } }
    }
    if ($DesktopDir) {
      foreach ($sc in @($scList | Where-Object { $_.Desktop -eq $true })) {
        if (-not $sc) { continue }
        $lp = Join-Path $DesktopDir "$($sc.Name).lnk"
        $want = Join-Path $BridgeDir $sc.Script
        if (-not (Test-Path -LiteralPath $lp)) { continue }
        $rec = @($scRecorded | Where-Object { [string]$_.path -ieq $lp })
        if (-not @($rec | Where-Object { [string]$_.script -ieq $want }).Count) { Add-ManifestJson @{ kind = 'shortcut'; path = $lp; script = $want } }
      }
    }
    if ($scExit -eq 0) { Note 'DONE' "manual shortcuts in $scDir (they do not start at sign-in)" }
    else { Note 'WARN' "$(Split-Path $shortcutScript -Leaf) reported failures (exit $scExit). See its output above." }
  }
} else { Note 'SKIP' 'no shortcuts listed in toolkit.psd1: none made' }
# An old installed toolkit copy (LegacyFolders) is never moved or deleted; it is only reported.
foreach ($lf in @($TK.LegacyFolders | Where-Object { $_ })) {
  $lp = Join-Path $ProjectsRoot $lf
  if (Test-Path -LiteralPath $lp) { Note 'WARN' "old toolkit copy left in place: $lp (the toolkit now runs from $BridgeDir). Stop anything still running from it, check nothing else uses it, then archive it by hand." }
}

# 9b. No Cursor autostart (since 2026-10-31 nothing of this package starts at sign-in). An existing entry is only
#     reported (preflight WARN); install never adds, changes or removes one. uninstall.ps1 still removes a Cursor.lnk an
#     older install recorded.
$cs = @($Preflight.CursorStartup)
if ($cs.Count) { foreach ($e in $cs) { Note 'WARN' "Cursor starts at sign-in (not added by this install; remove it by hand if unwanted): $($e.Path)" } }
else { Note 'OK' 'Cursor does not start at sign-in (install adds no autostart)' }

# 9b. Skills, hooks and rules come from the workstation-core plugin, by claude.ai sync only (A1 a,
#     D-2026-12-18-one-plugin-channel): chat, Cowork and every Claude Code session signed in to that account. This
#     script does not copy skills into ~\.claude\skills and installs no command-line copy. The Plugins page opens
#     only while the plugin is missing on claude.ai. Part "cursor" makes the Cursor copy (Cursor cannot read
#     claude.ai); it refreshes itself from main afterwards (its own Cursor hook). -WhatIf opens nothing and copies nothing.
. (Join-Path $PSScriptRoot 'workstation\health\claude-ai-plugin.ps1')
$onClaudeAi = Test-WorkstationCoreOnClaudeAi -UserRoot $UserHome
if ($onClaudeAi) { Note 'OK' $WsPluginPresentText }
else { Note 'WARN' $WsPluginMissingText }
$pluginArgs = @{ WhatIf = [bool]$WhatIf; NoCursor = (-not $PieceOn.cursor); NoBrowser = [bool]$onClaudeAi; NoPrompt = [bool]$Unattended }
if ($testMode) { $pluginArgs.UserHome = $UserHome }
try {
  & (Join-Path $PSScriptRoot 'install-plugins.ps1') @pluginArgs
  if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { Note 'WARN' "install-plugins.ps1 exit $LASTEXITCODE" }
} catch { Note 'ERROR' ("plugin setup -- " + $_.Exception.Message) }
if (-not $PieceOn.cursor) { Note 'SKIP' 'part cursor not chosen: no Cursor copy made or changed' }

# 9c. The extra command-line copy older installs added (part "cleanup"). Removed only where the claude.ai copy is
#     already there; project-scope copies are only reported. See scripts\retire-cli-copy.ps1.
if ($PieceOn.cleanup) {
  $retire = Join-Path $PSScriptRoot 'scripts\retire-cli-copy.ps1'
  if (-not (Test-Path -LiteralPath $retire)) { Note 'ERROR' "not found: $retire" }
  else {
    try {
      $rArgs = @{ WhatIf = [bool]($WhatIf -or $testMode) }
      if ($testMode) { $rArgs.UserHome = $UserHome }
      foreach ($ln in @(& $retire @rArgs)) {
        $t = [string]$ln
        if ($t -match '^(DONE|WOULD|OK|SKIP|WARN) (.*)$') { Note $Matches[1] ('command-line copy: ' + $Matches[2]) } elseif ($t) { Write-Host $t }
      }
    } catch { Note 'ERROR' ("command-line copy -- " + $_.Exception.Message) }
  }
}

if ($PieceOn.memory) {
  # 9d. Ownership notes in the folders this install creates (add-only).
  try {
    foreach ($r in @(& (Join-Path $PSScriptRoot 'ownership-notes.ps1') -ProjectsRoot $ProjectsRoot -UserHome $UserHome -StateDir $StateDir -WhatIf:$WhatIf)) {
      if ($r.Action -eq 'added') { Note 'DONE' "ownership note $($r.Path)"; Add-Manifest $r.Path }
    }
  } catch { Note 'ERROR' ("ownership notes -- " + $_.Exception.Message) }
} else { Note 'SKIP' 'part memory not chosen: no ownership notes' }

if ($PieceOn.cleanup) {
  # 9e. Cache pruning is manual (decision D-2026-12-07-prune-caches-manual). Install does not register a task.
  #     An older Workstation-PruneCaches task is removed. -WhatIf only reports that remove and does not unregister it.
  #     -UserHome (test mode) does not look at the real task list. WORKSTATION_FAKE_PRUNE_TASK is a test hook
  #     ('none', or any other value meaning the task is present) and is never a reason to touch a real task by itself:
  #     -WhatIf still only reports the remove.
  $PruneTask = 'Workstation-PruneCaches'
  $pruneScript = Join-Path $BridgeDir 'maintenance\prune-caches.ps1'
  $prunePresent = $null
  $fakePrune = $env:WORKSTATION_FAKE_PRUNE_TASK
  if (-not (Test-Path -LiteralPath $pruneScript)) { Note 'ERROR' "not found: $pruneScript" }
  elseif ($fakePrune) { $prunePresent = ($fakePrune -ne 'none') }
  elseif ($testMode) { Note 'SKIP' "test mode (-UserHome): scheduled task $PruneTask not checked" }
  elseif (-not (Get-Command Get-ScheduledTask -ErrorAction SilentlyContinue)) { Note 'INFO' "scheduled tasks cannot be read in this PowerShell; $PruneTask not checked" }
  else {
    $prunePresent = $false
    try { if (Get-ScheduledTask -TaskName $PruneTask -ErrorAction Stop) { $prunePresent = $true } } catch { $prunePresent = $false }
  }
  if ($null -ne $prunePresent) {
    if (-not $prunePresent) { Note 'OK' "scheduled task $PruneTask is not registered (cache pruning is manual)" }
    elseif ($Unattended -and -not $WhatIf) {
      try { Unregister-ScheduledTask -TaskName $PruneTask -Confirm:$false -ErrorAction Stop; Note 'DONE' "remove scheduled task $PruneTask" }
      catch { Note 'WARN' "$PruneTask not removed: $($_.Exception.Message) Run Workstation setup from its Desktop shortcut once (it may ask for admin rights)." }
    }
    else {
      Invoke-Change "remove scheduled task $PruneTask" {
        # Some PCs refuse to delete a scheduled task from a normal window; then ask once as admin (UAC).
        $helper = Join-Path $BridgeDir 'maintenance\register-prune-task.ps1'
        try { Unregister-ScheduledTask -TaskName $PruneTask -Confirm:$false -ErrorAction Stop }
        catch {
          if ($_.Exception.Message -notmatch '(?i)access is denied' -or -not (Test-Path -LiteralPath $helper)) { throw }
          Note 'INFO' "removing $PruneTask needs admin rights on this PC; asking once (UAC). Click Yes."
          $res = Join-Path ([IO.Path]::GetTempPath()) ('ws-prune-task-' + [guid]::NewGuid().ToString('N') + '.txt')
          try {
            try { Start-Process -FilePath 'powershell.exe' -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$helper`"", '-Remove', '-ResultFile', "`"$res`"") -ErrorAction Stop } catch { }
            $rr = if (Test-Path -LiteralPath $res) { [IO.File]::ReadAllText($res).Trim() } else { 'FAIL the admin prompt was declined or closed' }
          } finally { Remove-Item -LiteralPath $res -Force -ErrorAction SilentlyContinue }
          if ($rr -notmatch '^(REMOVED|ABSENT)') { throw "$PruneTask not removed: $rr" }
        }
      }
    }
  }

  # 9f. No backups (D-2026-12-08-no-backups). Delete the backup copies older workstation versions made on this PC.
  #     Only the places and names workstation used; anything else, including a backup folder the owner named, is left.
  #     ~\.claude\compaction-backups\.state is the context-guard hook's live state and stays.
  $oldBackups = New-Object System.Collections.Generic.List[string]
  foreach ($d in @((Join-Path $UserHome '.skills-backup'), (Join-Path $StateDir 'backups'))) {
    if (Test-Path -LiteralPath $d) { [void]$oldBackups.Add($d) }
  }
  $cbRoot = Join-Path $UserHome '.claude\compaction-backups'
  if (Test-Path -LiteralPath $cbRoot) {
    foreach ($i in @(Get-ChildItem -LiteralPath $cbRoot -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -ne '.state' })) { [void]$oldBackups.Add($i.FullName) }
  }
  foreach ($i in @(Get-ChildItem -LiteralPath (Join-Path $UserHome '.claude') -File -Force -Filter 'settings.json.bak*' -ErrorAction SilentlyContinue)) { [void]$oldBackups.Add($i.FullName) }
  foreach ($sub in '_archive', '_scratch') {
    $dir = Join-Path $ProjectsRoot $sub
    if (-not (Test-Path -LiteralPath $dir)) { continue }
    foreach ($i in @(Get-ChildItem -LiteralPath $dir -Directory -Force -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(automation-(un)?install-backup-|memory-backup-|agents-md-merge-|pr\d+-rollout-backup-|reinstall-backup-)' })) { [void]$oldBackups.Add($i.FullName) }
  }
  if ($oldBackups.Count -eq 0) { Note 'OK' 'no old workstation backups on this PC' }
  foreach ($b in $oldBackups) {
    Invoke-Change "delete old workstation backup $b" { Remove-Item -LiteralPath $b -Recurse -Force -ErrorAction Stop }
  }
} else { Note 'SKIP' 'part cleanup not chosen: old backups and the old cache task left as they are' }

# 9g. PC setup stamp (D-2026-12-14-two-markers). Records which SETUP-ID this package's install ran from, so the plugin's
#     SessionStart check can tell when the PC setup is behind. Written only when this run had no ERROR. Stable content
#     (no timestamp), so uninstall can verify and remove it by hash like the runtime config.
$setupIdFile = Join-Path $PkgRoot 'SETUP-ID'
$setupStamp = Join-Path $StateDir 'setup-id.json'
if (-not (Test-Path -LiteralPath $setupIdFile)) { Note 'WARN' "SETUP-ID not found in the package ($setupIdFile): PC setup stamp not written." }
elseif (@($Summary | Where-Object Status -eq 'ERROR').Count) { Note 'SKIP' 'PC setup stamp not written: this run had an ERROR.' }
else {
  # clone = the folder the toolkit runs from (the package home, or a clone); pieces = the parts chosen, reused as the
  # default by the next run.
  $stampObj = [ordered]@{ setup_id = ([IO.File]::ReadAllText($setupIdFile).Trim()); clone = $PkgRoot; pieces = @($Chosen) }
  $stampText = (ConvertTo-Json -InputObject ([pscustomobject]$stampObj)) + "`r`n"
  $stampCur = if (Test-Path -LiteralPath $setupStamp) { [IO.File]::ReadAllText($setupStamp) } else { $null }
  if ($stampCur -eq $stampText) { Note 'OK' "PC setup stamp up to date: $setupStamp" }
  else {
    Invoke-Change "write PC setup stamp $setupStamp (setup_id $($stampObj.setup_id))" {
      New-RecordedDir $StateDir
      [IO.File]::WriteAllText($setupStamp, $stampText, $Utf8NoBom)
      Add-ManifestJson @{ kind = 'file'; path = $setupStamp; sha256 = (Get-Sha $setupStamp) }
    }
  }
  # The on/off switch of 2026-12-24 is gone (D-2026-12-24-one-update-question): drop its saved choice, but keep a file that
  # names a Claude settings file it changed, so uninstall can undo that. Install itself never changes that sentence.
  foreach ($old in @('auto-update-asked.txt', 'auto-update.json')) {
    $oldPath = Join-Path $StateDir $old
    if ((Test-Path -LiteralPath $oldPath) -and -not (Select-String -LiteralPath $oldPath -SimpleMatch 'settings.json' -Quiet)) {
      Invoke-Change "delete the old automatic-update choice $oldPath" { Remove-Item -LiteralPath $oldPath -Force }
    }
  }
}

# 10. Record the files this run added (uninstall.ps1 removes only files listed here)
if (($AddedFiles.Count -gt 0 -or $AddedLinks.Count -gt 0 -or $AddedJson.Count -gt 0) -and -not $WhatIf) {
  try {
    $old = @(); if (Test-Path -LiteralPath $ManifestPath) { $old = @([IO.File]::ReadAllLines($ManifestPath)) }
    $all = @($old + $AddedFiles + @($AddedLinks | ForEach-Object { "junction|$_" }) + $AddedJson | Where-Object { $_ } | Select-Object -Unique)
    New-Item -ItemType Directory -Path $ClaudeDir -Force | Out-Null
    [IO.File]::WriteAllLines($ManifestPath, [string[]]$all, $Utf8NoBom)
    Note 'DONE' "recorded $($AddedFiles.Count) added file(s), $($AddedLinks.Count) junction(s) and $($AddedJson.Count) other item(s) in $ManifestPath"
  } catch { Note 'ERROR' "could not write $ManifestPath -- $($_.Exception.Message)" }
}

# ---------------------------------------------------------------- summary
Write-Host ''
Write-Host '==================== SUMMARY ====================' -ForegroundColor White
foreach ($s in 'DONE', 'WOULD', 'SKIP', 'WARN', 'ERROR') {
  $n = @($Summary | Where-Object Status -eq $s).Count
  if ($n) { Write-Host ("  {0,-5} : {1}" -f $s, $n) }
}
Write-Host ("  OK    : {0} (already in place)" -f @($Summary | Where-Object Status -eq 'OK').Count)
$attention = @($Summary | Where-Object { 'WARN', 'ERROR' -contains $_.Status })
if ($attention.Count) {
  Write-Host ''
  Write-Host 'Needs attention:' -ForegroundColor Yellow
  foreach ($a in $attention) { Write-Host ("  [{0}] {1}" -f $a.Status, $a.Item) -ForegroundColor Yellow }
}
Write-Host ''
if ($WhatIf) { Write-Host 'Dry run only. Nothing was changed. Run again without -WhatIf to apply.' -ForegroundColor Cyan }
else { Write-Host 'Desktop Commander and the Cursor worker run only from their manual shortcuts. On a PC that still has the old local setup, run cleanup-legacy.ps1 -WhatIf first.' -ForegroundColor White }
Invoke-StatusCheck

if ($PieceOn.paste -and $Unattended) { Note 'SKIP' 'part paste: texts not opened (nobody at the window); the session-start paste notice names the changed ones' }
elseif ($PieceOn.paste) {
  # Paste helper: one instruction file at a time. -Quiet skips it. A dry run and -UserHome only print the plan.
  $paste = Join-Path $PSScriptRoot 'scripts\paste-instructions.ps1'
  if (Test-Path -LiteralPath $paste) {
    try {
      if ($NoPopup) { & $paste -Quiet -PackageRoot $PkgRoot }
      elseif ($WhatIf -or $testMode) { & $paste -WhatIf -PackageRoot $PkgRoot }
      else { & $paste -PackageRoot $PkgRoot }
      if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { Note 'WARN' "paste-instructions.ps1 exit $LASTEXITCODE" }
    } catch { Note 'ERROR' ("paste helper -- " + $_.Exception.Message) }
  } else { Note 'ERROR' "not found: $paste" }
} else { Note 'SKIP' 'part paste not chosen: instruction texts not opened (run scripts\paste-instructions.ps1 later)' }

if (@($Summary | Where-Object Status -eq 'ERROR').Count) { exit 1 }
exit 0
