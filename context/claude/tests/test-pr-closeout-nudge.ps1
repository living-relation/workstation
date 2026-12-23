# Tests for pr-closeout-nudge.ps1. No files written to the real profile.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File context/claude/tests/test-pr-closeout-nudge.ps1
$ErrorActionPreference = 'Stop'
$hook = Join-Path $PSScriptRoot '..\pr-closeout-nudge.ps1'
$fail = 0
function Check([string]$What, $Ok) {
  if ($Ok) { "PASS $What" } else { "FAIL $What"; $script:fail++ }
}
function Is-Quiet($Out) { return ([string]$Out).Trim() -eq '{}' }
$shell = if (Get-Command pwsh -ErrorAction SilentlyContinue) { 'pwsh' } else { 'powershell' }
function Invoke-Hook($Payload) {
  $psi = New-Object Diagnostics.ProcessStartInfo $shell, "-NoProfile -ExecutionPolicy Bypass -File `"$hook`""
  $psi.UseShellExecute = $false
  $psi.RedirectStandardInput = $true
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $p = [Diagnostics.Process]::Start($psi)
  $p.StandardInput.Write(($Payload | ConvertTo-Json -Compress -Depth 8))
  $p.StandardInput.Close()
  $out = $p.StandardOutput.ReadToEnd()
  $null = $p.StandardError.ReadToEnd()
  $p.WaitForExit()
  return [pscustomobject]@{ Code = $p.ExitCode; Out = $out }
}

$r0 = Invoke-Hook @{ hook_event_name = 'PostToolUse'; tool_name = 'Bash'; tool_input = @{ command = 'git status' } }
Check 'unrelated bash quiet {}' (Is-Quiet $r0.Out)
Check 'unrelated bash exit 0' ($r0.Code -eq 0)

$rView = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'Bash'
  tool_input = @{ command = 'gh pr view 12' }
  tool_response = 'https://github.com/org/repo/pull/12'
}
Check 'gh pr view quiet {}' (Is-Quiet $rView.Out)

$rCreate = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'Bash'
  tool_input = @{ command = 'gh pr create --fill' }
  tool_response = "https://github.com/living-relation/workstation/pull/99`n"
}
Check 'gh pr create nudges' ($rCreate.Out -match 'pr-closeout')
Check 'gh pr create includes url' ($rCreate.Out -match 'living-relation/workstation/pull/99')
Check 'nested additionalContext' ($rCreate.Out -match 'hookSpecificOutput' -and $rCreate.Out -match 'additionalContext')
Check 'create exit 0' ($rCreate.Code -eq 0)

$rApi = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'Bash'
  tool_input = @{ command = "gh api repos/org/repo/pulls -X POST -f title='T' -f head=b -f base=main" }
  tool_response = '{"html_url":"https://github.com/org/repo/pull/8"}'
}
Check 'gh api POST pulls nudges' ($rApi.Out -match 'pr-closeout' -and $rApi.Out -match '/pull/8')

$rApiRead = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'Bash'
  tool_input = @{ command = 'gh api repos/org/repo/pulls/8/comments -f body=hi' }
  tool_response = '{"html_url":"https://github.com/org/repo/pull/8"}'
}
Check 'gh api comment on a PR quiet {}' (Is-Quiet $rApiRead.Out)

$rMcp = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'mcp__github__create_pull_request'
  tool_input = @{ title = 'x' }
  tool_response = @{ html_url = 'https://github.com/org/repo/pull/7' }
}
Check 'github mcp create nudges' ($rMcp.Out -match 'pr-closeout' -and $rMcp.Out -match '/pull/7')

$rErr = Invoke-Hook @{
  hook_event_name = 'PostToolUse'
  tool_name = 'Bash'
  tool_input = @{ command = 'gh pr create --fill' }
  tool_response = @{ is_error = $true; stderr = 'failed' }
}
Check 'failed create quiet {}' (Is-Quiet $rErr.Out)

$rCursor = Invoke-Hook @{
  hook_event_name = 'postToolUse'
  tool_name = 'Shell'
  cursor_version = '1.0'
  tool_input = @{ command = 'gh pr create --fill' }
  tool_output = 'https://github.com/org/repo/pull/3'
}
Check 'cursor Shell uses additional_context' ($rCursor.Out -match 'additional_context' -and $rCursor.Out -match '/pull/3' -and $rCursor.Out -notmatch 'hookSpecificOutput')

function Run-Command([string]$Command, [string]$Tool = 'Bash') {
  (Invoke-Hook @{ hook_event_name = 'PostToolUse'; tool_name = $Tool; tool_input = @{ command = $Command }; tool_response = 'https://github.com/org/repo/pull/5' }).Out
}
foreach ($cmd in @(
  'grep -rn "gh pr create" docs/',
  'git log --grep="gh pr create"',
  'echo "run gh pr create later"; gh pr view 5',
  'git commit -m "docs: when to run gh pr create"',
  'gh pr view 5 # not gh pr create'
)) { Check "mention only is quiet: $cmd" (Is-Quiet (Run-Command $cmd)) }
foreach ($cmd in @(
  'gh -R org/repo pr create --fill',
  'gh pr new --fill',
  'git push -u origin feat && gh pr create --fill',
  'url=$(gh pr create --fill); echo "$url"',
  "gh pr create --body `"`$(cat <<'EOF'`nbody`nEOF`n)`"",
  'gh api -X POST repos/org/repo/pulls --input body.json',
  'gh api repos/org/repo/pulls --method=POST -F title=T'
)) { Check "create nudges: $cmd" ((Run-Command $cmd) -match 'pr-closeout') }
Check 'PowerShell create nudges' ((Run-Command 'gh.exe pr create --fill' 'PowerShell') -match 'pr-closeout')

# After a merge that worked: finish the close-out (D-2026-12-22-closeout-check)
function Run-Merge([string]$Command, $Response, [string]$Tool = 'Bash', $ToolInput = $null) {
  if ($null -eq $ToolInput) { $ToolInput = @{ command = $Command } }
  (Invoke-Hook @{ hook_event_name = 'PostToolUse'; tool_name = $Tool; tool_input = $ToolInput; tool_response = $Response }).Out
}
$ok = '{"sha":"abc","merged":true,"message":"Pull Request successfully merged"}'
$mApi = Run-Merge 'gh api -X PUT repos/org/repo/pulls/9/merge -f merge_method=merge' $ok
Check 'api merge nudges after-merge close-out' ($mApi -match 'just merged' -and $mApi -match 'org/repo/pull/9' -and $mApi -match 'pr-closeout-check\.py' -and $mApi -match '--repo org/repo --pr 9' -and $mApi -match 'Remote Desktop Commander')
Check 'failed merge is quiet' (Is-Quiet (Run-Merge 'gh api -X PUT repos/org/repo/pulls/9/merge' '{"message":"Pull Request is not mergeable"}'))
Check 'merge mention is quiet' (Is-Quiet (Run-Merge 'echo "gh api -X PUT repos/org/repo/pulls/9/merge"' $ok))
Check 'read of the merge endpoint is quiet' (Is-Quiet (Run-Merge 'gh api repos/org/repo/pulls/9/merge' $ok))
$mPr = Run-Merge 'gh pr merge 9 --merge' 'Merged pull request org/repo#9 https://github.com/org/repo/pull/9'
Check 'gh pr merge nudges with the URL from its output' ($mPr -match 'just merged' -and $mPr -match '--repo org/repo --pr 9')
$mMcp = Run-Merge '' @{ merged = $true } 'mcp__github__merge_pull_request' @{ owner = 'org'; repo = 'repo'; pullNumber = 9 }
Check 'MCP merge nudges' ($mMcp -match 'just merged' -and $mMcp -match '--repo org/repo --pr 9')

if ($fail) { exit 1 } else { 'ALL PASS' }
