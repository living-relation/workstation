# PostToolUse nudge (2026-10-28): after a shell call that ran `gh pr create` and printed a
# PR URL, or a GitHub-MCP create_pull_request, tell the agent to run the pr-closeout skill; after a merge that
# worked, tell it to finish the close-out (branch delete, close-out check; D-2026-12-22-closeout-check)
# (state file on the same PR branch; memory only for preferences, rules and
# cross-project facts; hygiene). One script for Claude Code
# (tools Bash / PowerShell) and Cursor (postToolUse, tool Shell). Never blocks. Prints "{}" when it has nothing to say, because
# Cursor treats an empty reply as invalid JSON. -- Claude Code, 2026-10-28
# Delivery: the workstation-core plugin runs it with -FromPlugin (hooks/hooks.json PostToolUse, and
# hooks/cursor-hooks.json postToolUse). Install no longer copies or wires it (decision
# D-2026-11-26-hooks-in-plugin). With -FromPlugin it prints {} when ~\.claude\settings.json still wires an
# older copy for PostToolUse (that copy runs instead; Cursor also runs those hooks), so it never nudges twice.
param([switch]$FromPlugin)
$ErrorActionPreference = 'Stop'
function Exit-Quiet { [Console]::Out.WriteLine('{}'); exit 0 }
try { $in = [Console]::In.ReadToEnd() | ConvertFrom-Json } catch { Exit-Quiet }
if ($FromPlugin) {
  $wired = $false
  try {
    $h = $env:USERPROFILE; if (-not $h) { $h = $HOME }
    $cd = if ("$env:CLAUDE_CONFIG_DIR".Trim()) { "$env:CLAUDE_CONFIG_DIR".Trim() } else { Join-Path $h '.claude' }
    $us = Get-Content -LiteralPath (Join-Path $cd 'settings.json') -Raw -ErrorAction Stop | ConvertFrom-Json
    if ($us.hooks) {
      foreach ($pp in $us.hooks.PSObject.Properties) {
        if ($pp.Name -ieq 'PostToolUse' -and (($pp.Value | ConvertTo-Json -Depth 20 -Compress) -match 'pr-closeout-nudge\.ps1')) { $wired = $true }
      }
    }
  } catch { }
  if ($wired) { Exit-Quiet }
}
$tool = "$($in.tool_name)"
$cursor = ($in.PSObject.Properties.Name -contains 'cursor_version') -or ($tool -eq 'Shell')
# Claude sends tool_response (object); Cursor sends tool_output (a JSON string).
$resp = if ($cursor) { "$($in.tool_output)" } else { $in.tool_response | ConvertTo-Json -Depth 6 -Compress }

# True when a command in the line runs `gh pr create` (or `new`), or a `gh api` POST to repos/<o>/<r>/pulls
# (cloud sessions; same rule as hooks/hook_fallback.py). The same words inside a search or a message do not count.
function Test-CreatesPullRequest([string]$Command, [string]$Shell) {
  if ($Command -notmatch '(?i)\bgh\b') { return $false }
  . (Join-Path $PSScriptRoot '..\..\hooks\shell-words.ps1')
  foreach ($c in (Get-ShellCommands $Command $Shell)) {
    if ($c.Name -ne 'gh') { continue }
    $words = New-Object 'System.Collections.Generic.List[string]'
    $all = @($c.Args)
    for ($k = 0; $k -lt $all.Count; $k++) {
      $w = [string]$all[$k]
      if ($w -ceq '-R' -or $w -ceq '--repo' -or $w -ceq '--hostname') { $k++; continue }
      if ($w -cmatch '^(-R.+|--(repo|hostname)=)') { continue }
      $words.Add($w)
    }
    if ($words.Count -ge 2 -and $words[0] -ceq 'pr' -and ($words[1] -ceq 'create' -or $words[1] -ceq 'new')) { return $true }
    if ($words.Count -ge 2 -and $words[0] -ceq 'api') {
      $rest = ' ' + (($words | Select-Object -Skip 1) -join ' ')
      if ($rest -match '(?i)\s/?repos/[^\s/]+/[^\s/]+/pulls(?=[\s?]|$)' -and
          $rest -match '(?i)(\s(-X\s*|--method[\s=]+)POST\b|\s(-[fF]\s*|--(raw-)?field[\s=]+)title=)') { return $true }
    }
  }
  return $false
}

# After a merge that worked: finish the close-out (D-2026-12-22-closeout-check). Returns @(owner, repo, number) for a
# `gh api` PUT to repos/<o>/<r>/pulls/<n>/merge, @('', '', 0) for `gh pr merge`, else $null. Same rule as
# hooks/hook_fallback.py merges_pull_request.
function Get-MergedPullRequest([string]$Command, [string]$Shell) {
  if ($Command -notmatch '(?i)\bgh\b') { return $null }
  . (Join-Path $PSScriptRoot '..\..\hooks\shell-words.ps1')
  foreach ($c in (Get-ShellCommands $Command $Shell)) {
    if ($c.Name -ne 'gh') { continue }
    $words = New-Object 'System.Collections.Generic.List[string]'
    $all = @($c.Args)
    for ($k = 0; $k -lt $all.Count; $k++) {
      $w = [string]$all[$k]
      if ($w -ceq '-R' -or $w -ceq '--repo') { $k++; continue }
      $words.Add($w)
    }
    if ($words.Count -ge 2 -and $words[0] -ceq 'pr' -and $words[1] -ceq 'merge') { return @('', '', 0) }
    if ($words.Count -ge 2 -and $words[0] -ceq 'api') {
      $rest = ' ' + (($words | Select-Object -Skip 1) -join ' ')
      $m = [regex]::Match($rest, 'repos/([\w.-]+)/([\w.-]+)/pulls/(\d+)/merge(?![\w/-])')
      if ($m.Success -and $rest -match '(?i)\s(-X\s*|--method[\s=]+)PUT\b') {
        return @($m.Groups[1].Value, $m.Groups[2].Value, [int]$m.Groups[3].Value)
      }
    }
  }
  return $null
}

$target = $null
if ($tool -in 'Bash', 'PowerShell', 'Shell') {
  $kindM = if ($tool -eq 'Bash') { 'bash' } elseif ($tool -eq 'PowerShell') { 'powershell' } else { 'any' }
  try { $target = Get-MergedPullRequest "$($in.tool_input.command)" $kindM } catch { $target = $null }
} elseif ($tool -match '(?i)merge_pull_request$') {
  $num = 0; [int]::TryParse("$($in.tool_input.pullNumber)$($in.tool_input.pull_number)", [ref]$num) | Out-Null
  $target = @("$($in.tool_input.owner)", "$($in.tool_input.repo)", $num)
}
if ($null -ne $target -and "$resp" -match '(?i)\\?"merged\\?"\s*:\s*true|successfully merged|merged pull request') {
  $o = $target[0]; $r = $target[1]; $n = $target[2]
  if ($o -and $r -and $n) { $what = "https://github.com/$o/$r/pull/$n" }
  else {
    $u = [regex]::Match("$resp", 'https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)')
    if ($u.Success) { $what = $u.Value; $o = $u.Groups[1].Value; $r = $u.Groups[2].Value; $n = $u.Groups[3].Value }
    else { $what = '(the one you just merged)'; $o = '<owner>'; $r = '<repo>'; $n = '<n>' }
  }
  $check = ((Join-Path $PSScriptRoot '..\..\skills\git-checker\hooks\pr-closeout-check.py') -replace '\\', '/')
  try { $check = ([IO.Path]::GetFullPath($check)) -replace '\\', '/' } catch { }
  $mctx = "Pull request $what just merged. Finish its close-out now (pr-closeout, After the merge): delete its branch on GitHub and in every clone unless the branch mode keeps it (a cloud session gets 403 from GitHub: delete it on the owner's PC through Remote Desktop Commander); do any after-merge step your repo or project rules name. Then run the close-out check: python `"$check`" --repo $o/$r --pr $n and put its last line (close-out: complete) in your report. The Stop check holds your turn while the merged branch is still on GitHub."
  if ($cursor) { @{ additional_context = $mctx } | ConvertTo-Json -Compress }
  else { @{ hookSpecificOutput = @{ hookEventName = 'PostToolUse'; additionalContext = $mctx } } | ConvertTo-Json -Compress }
  exit 0
}

if ($tool -in 'Bash', 'PowerShell', 'Shell') {
  $command = "$($in.tool_input.command)"
  $kind = if ($tool -eq 'Bash') { 'bash' } elseif ($tool -eq 'PowerShell') { 'powershell' } else { 'any' }
  $creates = $false
  try { $creates = Test-CreatesPullRequest $command $kind } catch { $creates = $command -match '(?i)\bgh\s+pr\s+create\b' }
  if (-not $creates) { Exit-Quiet }
} elseif ($tool -notmatch '(?i)create_pull_request$') { Exit-Quiet }

$m = [regex]::Match("$resp", 'https://github\.com/[\w.-]+/[\w.-]+/pull/\d+')
if (-not $m.Success) { Exit-Quiet }   # the command ran but no PR was created

$ctx = "A pull request was just opened: $($m.Value). Turn on CI auto-fix for it now, before anything else (the owner's standing rule: auto-fix every PR): in the desktop app call mcp__ccd_pr__bind_pr if get_status does not report this PR, then mcp__ccd_pr__set_monitor with auto_fix true; in a cloud session call subscribe_pr_activity. Then run the pr-closeout skill: live state (status, next step, PR and branch state) goes in this branch's STATE file in the repo (STATE-<branch-slug>.md, committed on this branch), later work in BACKLOG.md, decisions in DECISIONS, via state-closeout; the last commit before merge archives the state file (state_manager.py archive-branch); the PR body gets a State: line. Memory notes (INDEX.md) get only preferences, rules and cross-project facts, each fact once, signed. Run the repo's gates, and report in a few lines. Skip any step that does not apply."
if ($cursor) {
  @{ additional_context = $ctx } | ConvertTo-Json -Compress
} else {
  @{ hookSpecificOutput = @{ hookEventName = 'PostToolUse'; additionalContext = $ctx } } | ConvertTo-Json -Compress
}
exit 0
