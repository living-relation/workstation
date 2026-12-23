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

$pluginRoot = Split-Path -Parent $script:HooksDir
$r = Start-Session
Check 'claude: exit 0' ($r.Code -eq 0)
Check 'claude: prints the one page' ($r.Out -match 'rules-page:v1' -and $r.Out -match 'workstation-core rules \(one page\)')
Check 'claude: no app lock rule (moved out of this package)' ($r.Out -notmatch 'app-locks:v1' -and $r.Out -notmatch 'app-lock\.ps1' -and $r.Out -notmatch 'fusion-desktop')
Check 'claude: placeholders filled from workstation.json' ($r.Out -match [regex]::Escape('C:\Test Projects\_claude') -and $r.Out -notmatch '\{\{')
Check 'claude: plugin folder filled' ($r.Out -match [regex]::Escape("$pluginRoot/skills/<skill>/references/"))
Check 'claude: no retired Fusion rule line' ($r.Out -notmatch 'official Fusion MCP')
Check 'claude: replies first' ($r.Out.IndexOf('Every reply to the owner') -ge 0 -and $r.Out.IndexOf('Every reply to the owner') -lt $r.Out.IndexOf('### 2. Questions'))
Check 'claude: open questions in full, merge now, Mode line' ($r.Out -match 'Open questions: none' -and $r.Out -match 'Merge now' -and $r.Out -match 'Mode: <live branch mode>')
Check 'claude: question shape, cards and Checked line' ($r.Out -match 'one capital letter and one digit' -and $r.Out -match 'request_decision' -and $r.Out -match 'AskUserQuestion' -and $r.Out -match 'Checked:')
Check 'claude: PR watch and merge when green' ($r.Out -match 'subscribe_pr_activity' -and $r.Out -match 'auto_fix' -and $r.Out -match 'never wait for the owner')
Check 'claude: plugin problems and direct handoffs' ($r.Out -match 'Plugin problem: workstation-core' -and $r.Out -match 'HB and WS Plugins' -and $r.Out -match 'resolve_project_session')
Check 'claude: coordinator section' ($r.Out -match 'Coordinator only' -and $r.Out -match 'coordinator-kit')
Check 'claude: full text moved out of the page' ($r.Out -notmatch 'shared-memory:v1' -and $r.Out -notmatch 'questions:v1' -and $r.Out -notmatch 'coordinator:v1')
Check 'claude: one page under the 10,000 character hook cap' ($r.Out.Length -lt 9500 -and ($r.Out -split "`n").Count -lt 60)

Write-TestFile (Join-Path $home1 '.claude\CLAUDE.md') "# mine`n<!-- shared-memory:v1 -->`nold`n<!-- /shared-memory:v1 -->`n"
$r = Start-Session
Check 'claude: an older memory block in CLAUDE.md does not stop the page' ($r.Out -match 'rules-page:v1')
Write-TestFile (Join-Path $home1 '.claude\CLAUDE.md') "<!-- rules-page:v1 -->`n<!-- /rules-page:v1 -->`n"
$r = Start-Session
Check 'claude: silent when CLAUDE.md has the page' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)
Remove-Item -LiteralPath (Join-Path $home1 '.claude\CLAUDE.md') -Force

$p1 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '1')
$p2 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '2')
$p3 = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } @{ USERPROFILE = (Join-Path $t 'home2'); HOME = (Join-Path $t 'home2'); LOCALAPPDATA = $local; WORKSTATION_PROJECTS_ROOT = $null } @('-Part', '3')
Check 'claude -Part 1 (older hooks.json): the page' ($p1.Out -match 'rules-page:v1')
Check 'claude -Part 2 and -Part 3 (older hooks.json): nothing' ($p2.Out.Trim() -eq '' -and $p3.Out.Trim() -eq '' -and $p2.Code -eq 0 -and $p3.Code -eq 0)
$cursorPayload = @{ hook_event_name = 'sessionStart'; workspace_roots = @($t) }
$r = Start-Session @{ CURSOR_VERSION = '1.7.0' } $cursorPayload
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor: one additional_context JSON line' ($j -and $j.additional_context)
Check 'cursor: the same page' ($j -and $j.additional_context -match 'rules-page:v1' -and $j.additional_context -match 'Every reply to the owner' -and $j.additional_context -notmatch 'alwaysApply')
Check 'cursor: no app lock rule' ($j -and $j.additional_context -notmatch 'app-locks:v1')
Write-TestFile (Join-Path $home1 '.cursor\rules\claude-shared-memory.mdc') "---`nalwaysApply: true`n---`n<!-- shared-memory:v1 -->`nx`n<!-- /shared-memory:v1 -->`n"
$r = Start-Session @{ CURSOR_VERSION = '1.7.0' } $cursorPayload
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor: an older memory rule file does not stop the page' ($j -and $j.additional_context -match 'rules-page:v1')
Write-TestFile (Join-Path $home1 '.cursor\rules\workstation.mdc') "<!-- rules-page:v1 -->`n<!-- /rules-page:v1 -->`n"
$r = Start-Session @{ CURSOR_VERSION = '1.7.0' } $cursorPayload
Check 'cursor: silent when a rule file has the page' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local') }
Check 'no projects root: silent exit 0' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)
$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local'); CLAUDE_CODE_REMOTE = 'true' }
Check 'cloud, no projects root: still prints the rules' ($r.Code -eq 0 -and $r.Out -match 'rules-page:v1' -and $r.Out -match 'request_decision')
Check 'cloud, no projects root: labels instead of paths' ($r.Out -match '<Projects>' -and $r.Out -notmatch '\{\{' -and $r.Out -match 'cloud session')
$r = Start-Session @{ LOCALAPPDATA = (Join-Path $t 'no-local'); WORKSTATION_PROJECTS_ROOT = 'D:\P' }
Check 'WORKSTATION_PROJECTS_ROOT wins' ($r.Out -match [regex]::Escape('D:\P\_claude'))

$failLine = 'WORKSTATION RULES NOT LOADED: boom'
$failTell = "Open your reply with this exact line: $failLine"
$r = Start-Session @{ WORKSTATION_INJECT_FAIL = 'boom' }
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'claude error: loud fail is systemMessage plus SessionStart additionalContext' ($r.Code -eq 0 -and $d.systemMessage -eq $failLine -and $d.hookSpecificOutput.hookEventName -eq 'SessionStart' -and $d.hookSpecificOutput.additionalContext -eq $failTell)
Check 'claude error: does not print the rules' ($r.Out -notmatch 'rules-page:v1')
$r = Start-Session @{ CURSOR_VERSION = '1.7.0'; WORKSTATION_INJECT_FAIL = 'boom' } $cursorPayload
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor error: same instruction in additional_context only' ($r.Code -eq 0 -and $d.additional_context -eq $failTell -and -not $d.systemMessage -and $r.Out -notmatch 'hookSpecificOutput')

Remove-TestRoot $t
Complete-StateTest
