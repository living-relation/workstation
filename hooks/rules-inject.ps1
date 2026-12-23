# SessionStart hook. Prints the workstation memory-store rules, the question-format rule (questions.md), the
# plugin-problems rule (plugin-problems.md: report, don't fix), the PR-watch rule (pr-watch.md), the plain-reporting
# rule (plain-reporting.md), the merge-list rule (pr-merges.md), the question-card rule (question-cards.md) and the
# coordinator duties (coordinator.md, D-2026-12-22-coordinator-duties) from this
# plugin's memory\templates, so they load from the workstation-core plugin instead of text appended to
# ~\.claude\CLAUDE.md or ~\.cursor\rules\*.mdc (owner decision 2026-11-22, E3).
# Claude Code: claude-global-memory-section.md + questions.md + plugin-problems.md (part 1) and pr-watch.md +
# plain-reporting.md (part 2) and pr-merges.md + question-cards.md + coordinator.md (part 3) as plain text on stdout.
# Cursor (sessionStart): claude-shared-memory.mdc (without front matter) + questions.md + plugin-problems.md + pr-watch.md + plain-reporting.md + pr-merges.md + question-cards.md + coordinator.md as one
# {"additional_context": ...} line.
# A part is skipped when the user's own rule file already has that marked block (older installs appended
# it), so nothing is loaded twice. Placeholders are filled from the projects root saved by install.ps1
# (%LOCALAPPDATA%\Workstation\workstation.json) or WORKSTATION_PROJECTS_ROOT.
# Silent exit 0 when this PC is not a workstation PC (no projects root) or there is nothing to add
# A cloud session (CLAUDE_CODE_REMOTE=true) has no projects root but still gets the rules, with labels such as
# <Projects> in place of the paths, the same as hooks/rules_fallback.py (D-2026-12-22-cloud-rules-pwsh: the cloud
# setup script installs pwsh, so this script, not the fallback, runs there).
# (the user's own rule file already has the block, or a template is missing). An unexpected error
# exits 0 with a loud fail: Claude Code gets systemMessage plus additionalContext; Cursor sessionStart
# gets the same instruction in additional_context (it cannot show a user message). The agent is told
# to open its reply with "WORKSTATION RULES NOT LOADED: <reason>". Never writes anything.
# Tests set WORKSTATION_INJECT_FAIL to force that path.
# -Part 1 / -Part 2 / -Part 3 (Claude Code, D-2026-12-20-merge-list, D-2026-12-22-question-id-per-repo): Claude Code
# caps each hook's output at 10,000 characters and shows only a preview of the rest, so hooks.json runs this hook
# three times and each run prints a third of the rules: part 1 = memory store, questions; part 2 = plugin problems,
# PR watching, plain reporting; part 3 = PRs waiting for the owner's merge, question cards, coordinator duties. No -Part (Cursor,
# tests) prints all of them.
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
  param([string]$TemplatesDir, [string]$ProjectsRoot, [string]$UserHome, [bool]$Cursor, [int]$Part = 0)
  $map = [ordered]@{
    '{{USERPROFILE_FWD}}'    = ($UserHome -replace '\\', '/')
    '{{USERPROFILE}}'        = $UserHome
    '{{PROJECTS_ROOT_FWD}}'  = ($ProjectsRoot -replace '\\', '/')
    '{{PROJECTS_ROOT}}'      = $ProjectsRoot
    '{{CLAUDE_PROJECT_KEY}}' = ($ProjectsRoot -replace '[^A-Za-z0-9]', '-')
  }
  if (-not $ProjectsRoot) {
    $map['{{PROJECTS_ROOT_FWD}}'] = '<Projects>'
    $map['{{PROJECTS_ROOT}}'] = '<Projects>'
    $map['{{CLAUDE_PROJECT_KEY}}'] = '<project-key>'
  }
  if ($Cursor) {
    $memName = 'claude-shared-memory.mdc'
    $own = @(Get-ChildItem -LiteralPath (Join-Path (Join-Path $UserHome '.cursor') 'rules') -File -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
  } else {
    $memName = 'claude-global-memory-section.md'
    $cfgDir = if ("$env:CLAUDE_CONFIG_DIR".Trim()) { "$env:CLAUDE_CONFIG_DIR".Trim() } else { Join-Path $UserHome '.claude' }
    $own = @((Join-Path $cfgDir 'CLAUDE.md'))
  }
  $parts = New-Object 'System.Collections.Generic.List[string]'
  $part1 = @(@($memName, 'shared-memory'), @('questions.md', 'questions'))
  $part2 = @(@('plugin-problems.md', 'plugin-problems'), @('pr-watch.md', 'pr-watch'), @('plain-reporting.md', 'plain-reporting'))
  $part3 = @(@('pr-merges.md', 'pr-merges'), @('question-cards.md', 'question-cards'), @('coordinator.md', 'coordinator'))
  $pairs = if ($Part -eq 1) { $part1 } elseif ($Part -eq 2) { $part2 } elseif ($Part -eq 3) { $part3 } else { $part1 + $part2 + $part3 }
  foreach ($pair in $pairs) {
    if (Test-FileHasMarker $own $pair[1]) { continue }
    $path = Join-Path $TemplatesDir $pair[0]
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { continue }
    $block = Get-MarkedBlock ([IO.File]::ReadAllText($path)) $pair[1]
    if (-not $block) { continue }
    foreach ($k in $map.Keys) { $block = $block.Replace($k, [string]$map[$k]) }
    [void]$parts.Add(($block -replace "`r`n", "`n"))
  }
  if (-not $parts.Count) { return $null }
  $head = if ($Part -eq 1) { 'rules-inject: workstation-core rules, part 1 of 3 (memory store, question format). They apply to this session.' }
    elseif ($Part -eq 2) { 'rules-inject: workstation-core rules, part 2 of 3 (plugin problems, PR watching, plain reporting). They apply to this session.' }
    elseif ($Part -eq 3) { 'rules-inject: workstation-core rules, part 3 of 3 (PRs waiting for the owner''s merge, question cards, coordinator duties). They apply to this session.' }
    else { 'rules-inject: workstation-core rules (memory store, question format, plugin problems, PR watching, plain reporting, PRs waiting for the owner''s merge, question cards, coordinator duties). They apply to this session.' }
  if (-not $ProjectsRoot) { $head += ' No projects root on this machine (cloud session): <Projects> stands for the owner''s projects folder.' }
  return (($head, ($parts -join "`n`n")) -join "`n")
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
