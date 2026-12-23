# Tests for rules-inject.ps1 (SessionStart). Temp profile + temp LOCALAPPDATA only; never the real profile.
# Usage: powershell -NoProfile -File hooks/tests/test-rules-inject.ps1
. (Join-Path $PSScriptRoot 'state-test-support.ps1')
$hook = Join-Path $script:HooksDir 'rules-inject.ps1'
$t = New-TestRoot 'rules-inject'
$home1 = Join-Path $t 'home'
$local = Join-Path $t 'local'
$projects = 'C:\Test Projects'
Write-TestFile (Join-Path $local 'Workstation\workstation.json') (@{ projectsRoot = $projects } | ConvertTo-Json)
$envBase = @{ USERPROFILE = $home1; HOME = $home1; LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null; CLAUDE_CODE_REMOTE = $null }
function Start-Session([hashtable]$Extra, $Payload) {
  $e = @{}; foreach ($k in $envBase.Keys) { $e[$k] = $envBase[$k] }
  if ($Extra) { foreach ($k in $Extra.Keys) { $e[$k] = $Extra[$k] } }
  if ($null -eq $Payload) { $Payload = @{ hook_event_name = 'SessionStart'; cwd = $t } }
  Invoke-StateHook $hook $Payload $e
}

$r = Start-Session
Check 'claude: exit 0' ($r.Code -eq 0)
Check 'claude: prints the memory section' ($r.Out -match 'shared-memory:v1' -and $r.Out -match 'Read before you ask')
Check 'claude: no app lock rule (moved out of this package)' ($r.Out -notmatch 'app-locks:v1' -and $r.Out -notmatch 'app-lock\.ps1' -and $r.Out -notmatch 'fusion-desktop')
Check 'claude: placeholders filled from workstation.json' ($r.Out -match [regex]::Escape('C:\Test Projects\_claude') -and $r.Out -notmatch '\{\{')
Check 'claude: project key filled' ($r.Out -match 'C--Test-Projects')
Check 'claude: no retired Fusion rule line' ($r.Out -notmatch 'official Fusion MCP')
Check 'claude: prints the question-format rule' ($r.Out -match 'questions:v1' -and $r.Out -match 'one capital letter and one digit' -and $r.Out -match 'lower-case letter')
Check 'claude: prints the plain-reporting rule' ($r.Out -match 'plain-reporting:v1' -and $r.Out -match 'no code jargon')
Check 'claude: prints the PR-watch rule' ($r.Out -match 'pr-watch:v1' -and $r.Out -match 'subscribe_pr_activity' -and $r.Out -match 'auto_fix')
Check 'claude: prints the question-card rule' ($r.Out -match 'question-cards:v1' -and $r.Out -match 'request_decision' -and $r.Out -match 'AskUserQuestion')
Check 'claude: prints the merge-list rule' ($r.Out -match 'pr-merges:v1' -and $r.Out -match 'Waiting for your merge' -and $r.Out -match 'merge order')
Check 'claude: prints the coordinator duties' ($r.Out -match 'coordinator:v1' -and $r.Out -match 'coordinator-kit' -and $r.Out -match 'start_thread')
Check 'claude: prints the plugin-problems rule' ($r.Out -match 'plugin-problems:v1' -and $r.Out -match 'HB and WS Plugins' -and $r.Out -match 'Plugin problem: workstation-core')

Write-TestFile (Join-Path $home1 '.claude\CLAUDE.md') "# mine`n<!-- shared-memory:v1 -->`nold`n<!-- /shared-memory:v1 -->`n"
$r = Start-Session
Check 'claude: memory part skipped when CLAUDE.md already has it' ($r.Out -notmatch 'shared-memory:v1' -and $r.Out -match 'questions:v1')
Write-TestFile (Join-Path $home1 '.claude\CLAUDE.md') "<!-- shared-memory:v1 -->`n<!-- /shared-memory:v1 -->`n<!-- app-locks:v1 -->`n<!-- /app-locks:v1 -->`n"
$r = Start-Session
Check 'claude: only the question rule when CLAUDE.md has the memory block' ($r.Out -match 'questions:v1' -and $r.Out -notmatch 'shared-memory:v1')
Write-TestFile (Join-Path $home1 '.claude\CLAUDE.md') "<!-- shared-memory:v1 -->`n<!-- /shared-memory:v1 -->`n<!-- app-locks:v1 -->`n<!-- /app-locks:v1 -->`n<!-- questions:v1 -->`n<!-- /questions:v1 -->`n<!-- plugin-problems:v1 -->`n<!-- /plugin-problems:v1 -->`n<!-- pr-watch:v1 -->`n<!-- /pr-watch:v1 -->`n<!-- plain-reporting:v1 -->`n<!-- /plain-reporting:v1 -->`n<!-- pr-merges:v1 -->`n<!-- /pr-merges:v1 -->`n<!-- question-cards:v1 -->`n<!-- /question-cards:v1 -->`n<!-- coordinator:v1 -->`n<!-- /coordinator:v1 -->`n"
$r = Start-Session
Check 'claude: silent when CLAUDE.md has every block' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$p1 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '1')
$p2 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '2')
$p3 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '3')
Check 'claude -Part 1: memory, questions only' ($p1.Out -match 'part 1 of 3' -and $p1.Out -match 'shared-memory:v1' -and $p1.Out -match 'questions:v1' -and $p1.Out -notmatch 'plugin-problems:v1' -and $p1.Out -notmatch 'pr-watch:v1' -and $p1.Out -notmatch 'pr-merges:v1')
Check 'claude -Part 2: plugin problems, PR watch, plain reporting only' ($p2.Out -match 'part 2 of 3' -and $p2.Out -match 'plugin-problems:v1' -and $p2.Out -match 'pr-watch:v1' -and $p2.Out -match 'plain-reporting:v1' -and $p2.Out -notmatch 'pr-merges:v1' -and $p2.Out -notmatch 'shared-memory:v1')
Check 'claude -Part 3: merge list, question cards, coordinator duties only' ($p3.Out -match 'part 3 of 3' -and $p3.Out -match 'pr-merges:v1' -and $p3.Out -match 'question-cards:v1' -and $p3.Out -match 'coordinator:v1' -and $p2.Out -notmatch 'coordinator:v1' -and $p1.Out -notmatch 'coordinator:v1' -and $p3.Out -notmatch 'pr-watch:v1' -and $p3.Out -notmatch 'questions:v1')
Check 'claude parts: each under the 10,000 character hook cap' ($p1.Out.Length -lt 9500 -and $p2.Out.Length -lt 9500 -and $p3.Out.Length -lt 9500)
$cursorPayload = @{ hook_event_name = 'sessionStart'; workspace_roots = @($t) }
$r = Start-Session @{ CURSOR_VERSION = '1.7.0' } $cursorPayload
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor: one additional_context JSON line' ($j -and $j.additional_context)
Check 'cursor: uses the Cursor memory text' ($j -and $j.additional_context -match 'Shared Claude memory' -and $j.additional_context -notmatch 'alwaysApply')
Check 'cursor: no app lock rule' ($j -and $j.additional_context -notmatch 'app-locks:v1')
Check 'cursor: includes the question rule' ($j -and $j.additional_context -match 'questions:v1')
Check 'cursor: includes the plugin-problems rule' ($j -and $j.additional_context -match 'plugin-problems:v1')
Check 'cursor: includes the PR-watch rule' ($j -and $j.additional_context -match 'pr-watch:v1')
Check 'cursor: includes the plain-reporting rule' ($j -and $j.additional_context -match 'plain-reporting:v1')
Check 'cursor: includes the merge-list rule' ($j -and $j.additional_context -match 'pr-merges:v1')
Check 'cursor: includes the question-card rule' ($j -and $j.additional_context -match 'question-cards:v1')
Check 'cursor: includes the coordinator duties' ($j -and $j.additional_context -match 'coordinator:v1')
Write-TestFile (Join-Path $home1 '.cursor\rules\claude-shared-memory.mdc') "---`nalwaysApply: true`n---`n<!-- shared-memory:v1 -->`nx`n<!-- /shared-memory:v1 -->`n<!-- app-locks:v1 -->`n<!-- /app-locks:v1 -->`n<!-- questions:v1 -->`n<!-- /questions:v1 -->`n<!-- plugin-problems:v1 -->`n<!-- /plugin-problems:v1 -->`n<!-- pr-watch:v1 -->`n<!-- /pr-watch:v1 -->`n<!-- plain-reporting:v1 -->`n<!-- /plain-reporting:v1 -->`n<!-- pr-merges:v1 -->`n<!-- /pr-merges:v1 -->`n<!-- question-cards:v1 -->`n<!-- /question-cards:v1 -->`n<!-- coordinator:v1 -->`n<!-- /coordinator:v1 -->`n"
$r = Start-Session @{ CURSOR_VERSION = '1.7.0' } $cursorPayload
Check 'cursor: silent when the rule file has every block' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local') }
Check 'no projects root: silent exit 0' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)
Remove-Item -LiteralPath (Join-Path $home1 '.claude\CLAUDE.md') -Force
$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local'); CLAUDE_CODE_REMOTE = 'true' }
Check 'cloud, no projects root: still prints the rules' ($r.Code -eq 0 -and $r.Out -match 'questions:v1' -and $r.Out -match 'question-cards:v1')
Check 'cloud, no projects root: labels instead of paths' ($r.Out -match '<Projects>' -and $r.Out -notmatch '\{\{' -and $r.Out -match 'cloud session')
$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local'); WORKSTATION_PROJECTS_ROOT = 'D:\P' }
Check 'WORKSTATION_PROJECTS_ROOT wins' ($r.Out -match [regex]::Escape('D:\P\_claude'))

$failLine = 'WORKSTATION RULES NOT LOADED: boom'
$failTell = "Open your reply with this exact line: $failLine"
$r = Start-Session @{ WORKSTATION_INJECT_FAIL = 'boom' }
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'claude error: loud fail is systemMessage plus SessionStart additionalContext' ($r.Code -eq 0 -and $d.systemMessage -eq $failLine -and $d.hookSpecificOutput.hookEventName -eq 'SessionStart' -and $d.hookSpecificOutput.additionalContext -eq $failTell)
Check 'claude error: does not print the rules' ($r.Out -notmatch 'shared-memory:v1')
$r = Start-Session @{ CURSOR_VERSION = '1.7.0'; WORKSTATION_INJECT_FAIL = 'boom' } $cursorPayload
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor error: same instruction in additional_context only' ($r.Code -eq 0 -and $d.additional_context -eq $failTell -and -not $d.systemMessage -and $r.Out -notmatch 'hookSpecificOutput')

Remove-TestRoot $t
Complete-StateTest
