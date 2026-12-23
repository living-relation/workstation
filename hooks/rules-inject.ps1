# SessionStart hook. Prints the workstation-core rules: one short page, most important first
# (memory/templates/rules-page.md, marker rules-page:v1, D-2026-12-23-one-page-rules), so they load from the
# workstation-core plugin instead of text appended to ~\.claude\CLAUDE.md or ~\.cursor\rules\*.mdc (owner decision
# 2026-11-22, E3). Each rule's full text lives in a skill's references folder (concise, pr-closeout, coordinator-kit,
# doctor, state-closeout); the page names where, and {{PLUGIN_ROOT}} is filled with this plugin's folder.
# Claude Code: the page as plain text on stdout. Cursor (sessionStart): the same page as one {"additional_context": ...} line.
# The page is skipped when the user's own rule file already has the marked block, so nothing is loaded twice.
# Placeholders are filled from the projects root saved by install.ps1 (%LOCALAPPDATA%\Workstation\workstation.json)
# or WORKSTATION_PROJECTS_ROOT.
# Silent exit 0 when this PC is not a workstation PC (no projects root) or there is nothing to add
# (the user's own rule file already has the block, or the template is missing).
# A cloud session (CLAUDE_CODE_REMOTE=true) has no projects root but still gets the rules, with labels such as
# <Projects> in place of the paths, the same as hooks/rules_fallback.py (D-2026-12-22-cloud-rules-pwsh: the cloud
# setup script installs pwsh, so this script, not the fallback, runs there). An unexpected error
# exits 0 with a loud fail: Claude Code gets systemMessage plus additionalContext; Cursor sessionStart
# gets the same instruction in additional_context (it cannot show a user message). The agent is told
# to open its reply with "WORKSTATION RULES NOT LOADED: <reason>". Never writes anything.
# Tests set WORKSTATION_INJECT_FAIL to force that path.
# -Part: Claude Code caps a hook's output at 10,000 characters; the page stays under 9,500 (tests), so hooks.json
# runs this hook once. -Part 1 (or none) prints the page; -Part 2 and -Part 3, from the older three-part
# hooks.json, print nothing.
param([int]$Part = 0)
. (Join-Path $PSScriptRoot 'state-common.ps1')

function Get-RulesProjectsRoot {
  if ($env:WORKSTATION_PROJECTS_ROOT) { return $env:WORKSTATION_PROJECTS_ROOT.TrimEnd('\', '/') }
  if (-not $env:LOCALAPPDATA) { return $null }
  $cfg = Join-Path (Join-Path $env:LOCALAPPDATA 'Workstation') 'workstation.json'
  if (-not (Test-Path -LiteralPath $cfg -PathType Leaf)) { return $null }
  try { $root = [string](Get-Content -LiteralPath $cfg -Raw -Encoding UTF8 | ConvertFrom-Json).projectsRoot } catch { return $null }
  if (-not $root) { return $null }
  return $root.TrimEnd('\', '/')
}

function Get-RulesHome {
  if ($env:USERPROFILE) { return $env:USERPROFILE.TrimEnd('\', '/') }
  return ([string]$HOME).TrimEnd('\', '/')
}

function Get-MarkedBlock {
  param([string]$Text, [string]$Name)
  $start = "<!-- ${Name}:v1 -->"
  $end = "<!-- /${Name}:v1 -->"
  $i = $Text.IndexOf($start)
  if ($i -lt 0) { return $null }
  $j = $Text.IndexOf($end, $i)
  if ($j -lt 0) { return $Text.Substring($i).Trim() }
  return $Text.Substring($i, $j + $end.Length - $i).Trim()
}

function Test-FileHasMarker {
  param([string[]]$Paths, [string]$Name)
  foreach ($p in $Paths) {
    if (-not $p -or -not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
    try { $t = [IO.File]::ReadAllText($p) } catch { continue }
    if ($t.Contains("<!-- ${Name}:v1 -->")) { return $true }
  }
  return $false
}

function Format-RulesInjection {
  param([string]$TemplatesDir, [string]$ProjectsRoot, [string]$UserHome, [bool]$Cursor, [int]$Part = 0, [string]$PluginRoot = '')
  if ($Part -ge 2) { return $null }
  if (-not $PluginRoot) { $PluginRoot = Split-Path -Parent (Split-Path -Parent $TemplatesDir) }
  $map = [ordered]@{
    '{{USERPROFILE_FWD}}'    = ($UserHome -replace '\\', '/')
    '{{USERPROFILE}}'        = $UserHome
    '{{PROJECTS_ROOT_FWD}}'  = ($ProjectsRoot -replace '\\', '/')
    '{{PROJECTS_ROOT}}'      = $ProjectsRoot
    '{{CLAUDE_PROJECT_KEY}}' = ($ProjectsRoot -replace '[^A-Za-z0-9]', '-')
    '{{PLUGIN_ROOT}}'        = $PluginRoot
  }
  if (-not $ProjectsRoot) {
    $map['{{PROJECTS_ROOT_FWD}}'] = '<Projects>'
    $map['{{PROJECTS_ROOT}}'] = '<Projects>'
    $map['{{CLAUDE_PROJECT_KEY}}'] = '<project-key>'
  }
  if ($Cursor) {
    $own = @(Get-ChildItem -LiteralPath (Join-Path (Join-Path $UserHome '.cursor') 'rules') -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
  } else {
    $cfgDir = if ("$env:CLAUDE_CONFIG_DIR".Trim()) { "$env:CLAUDE_CONFIG_DIR".Trim() } else { Join-Path $UserHome '.claude' }
    $own = @((Join-Path $cfgDir 'CLAUDE.md'))
  }
  if (Test-FileHasMarker $own 'rules-page') { return $null }
  $path = Join-Path $TemplatesDir 'rules-page.md'
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
  $block = Get-MarkedBlock ([IO.File]::ReadAllText($path)) 'rules-page'
  if (-not $block) { return $null }
  foreach ($k in $map.Keys) { $block = $block.Replace($k, [string]$map[$k]) }
  $head = 'rules-inject: workstation-core rules (one page). They apply to this session.'
  if (-not $ProjectsRoot) { $head += ' No projects root on this machine (cloud session): <Projects> stands for the owner''s projects folder.' }
  return (($head, ($block -replace "`r`n", "`n")) -join "`n")
}

if ($MyInvocation.InvocationName -ne '.') {
  $ErrorActionPreference = 'SilentlyContinue'
  $hookIn = $null
  try {
    try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
    $hookIn = Read-StateHookInput
    if ($env:WORKSTATION_INJECT_FAIL) { throw $env:WORKSTATION_INJECT_FAIL }
    $root = Get-RulesProjectsRoot
    if (-not $root -and "$env:CLAUDE_CODE_REMOTE" -ne 'true') { exit 0 }
    $templates = Join-Path (Join-Path (Split-Path -Parent $PSScriptRoot) 'memory') 'templates'
    $cursor = [bool](Test-CursorHook $hookIn)
    $text = Format-RulesInjection -TemplatesDir $templates -ProjectsRoot $root -UserHome (Get-RulesHome) -Cursor $cursor -Part $(if ($cursor) { 0 } else { $Part })
    if (-not $text) { exit 0 }
    if ($cursor) { [Console]::Out.WriteLine((@{ additional_context = $text } | ConvertTo-Json -Compress)) }
    else { [Console]::Out.WriteLine($text) }
    exit 0
  } catch {
    Write-RulesNotLoaded -HookInput $hookIn -Reason $_.Exception.Message -EventName 'SessionStart'
    exit 0
  }
}
