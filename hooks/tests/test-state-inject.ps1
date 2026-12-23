# Tests for state-inject.ps1 (SessionStart). Temp repos only; live state is committed in the repo.
# Usage: powershell -NoProfile -File hooks/tests/test-state-inject.ps1  (WORKSTATION_STATE_TOOLS = scripts/state)
. (Join-Path $PSScriptRoot 'state-test-support.ps1')
$hook = Join-Path $script:HooksDir 'state-inject.ps1'
$t = New-TestRoot 'state-inject'
$repo = New-TestRepo $t 'Inject Repo'
Write-TestFile (Join-Path $repo 'STATE.md') (Get-GoodState 'main' 'MAIN-GOAL' 0)
[void](Invoke-Git $repo add STATE.md)
[void](Invoke-Git $repo commit -q -m state)
[void](Invoke-Git $repo checkout -q -b feat/x)
Write-TestFile (Join-Path $repo 'STATE-feat-x.md') (Get-GoodState 'feat/x' 'BRANCH-GOAL' 0)
[void](Invoke-Git $repo add STATE-feat-x.md)
[void](Invoke-Git $repo commit -q -m 'branch state')
[void](Invoke-Git $repo checkout -q main)
$envOk = @{}
function Start-Session([string]$Cwd, [hashtable]$Env) { Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $Cwd } $Env }

$r = Start-Session $repo $envOk
Check 'main: prints root STATE.md' ($r.Out -match 'MAIN-GOAL' -and $r.Out -match 'STATE\.md')
Check 'main: does not print the branch file' ($r.Out -notmatch 'BRANCH-GOAL')
Check 'main: asks for the 3-line confirmation' ($r.Out -match 'confirm in 3 lines' -and $r.Out -match 'Last_Verified_SHA')
Check 'main: exit 0' ($r.Code -eq 0)

[void](Invoke-Git $repo checkout -q feat/x)
$r = Start-Session $repo $envOk
Check 'branch: prints STATE-feat-x.md' ($r.Out -match 'BRANCH-GOAL' -and $r.Out -match 'STATE-feat-x\.md')
Check 'branch: does not print root STATE.md' ($r.Out -notmatch 'MAIN-GOAL')

$sub = Join-Path $repo 'docs'
New-Item -ItemType Directory -Force -Path $sub | Out-Null
$r = Start-Session $sub $envOk
Check 'branch: works from a subfolder' ($r.Out -match 'BRANCH-GOAL')

[void](Invoke-Git $repo checkout -q -b feat/new-thing)
$r = Start-Session $repo $envOk
Check 'branch without its file: falls back to STATE.md with a note' ($r.Out -match 'MAIN-GOAL' -and $r.Out -match 'No STATE-feat-new-thing\.md')

$r = Start-Session $repo @{ WORKSTATION_MEMORY_STORE = (Join-Path $t 'no-such-store') }
Check 'notes store unreachable: state still comes from the repo' ($r.Out -match 'MAIN-GOAL' -and $r.Code -eq 0)

$plain = Join-Path $t 'not-a-repo'
New-Item -ItemType Directory -Force -Path $plain | Out-Null
$r = Start-Session $plain $envOk
Check 'not a git repo: silent exit 0' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$other = New-TestRepo $t 'unmigrated'
$r = Start-Session $other $envOk
Check 'repo with no STATE.md (not migrated): silent exit 0' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

# Branch mode line (D-2026-12-18-mode-footer)
$r = Start-Session $repo $envOk
Check 'mode: not set when the repo has no saved mode' ($r.Out -match 'Mode: not set')
Write-TestFile (Join-Path $repo 'repo-profile.json') '{"version": 1, "branch_mode": "integration", "integration_branch": "feat/x"}'
$r = Start-Session $repo $envOk
Check 'mode: saved mode and the footer rule' ($r.Out -match 'Branch mode for this repo: integration' -and $r.Out -match 'Mode: integration' -and $r.Out -match 'MAIN-GOAL')
Remove-Item -LiteralPath (Join-Path $repo 'repo-profile.json') -Force
$nogit = Join-Path $t 'no-git-folder'
New-Item -ItemType Directory -Force -Path $nogit | Out-Null
Write-TestFile (Join-Path $nogit 'repo-profile.json') '{"version": 1, "branch_mode": "no-git"}'
$r = Start-Session $nogit $envOk
Check 'mode: no-git folder still gets its mode line' ($r.Out -match 'Mode: no-git' -and $r.Code -eq 0)
$r = Start-Session $other $envOk
Check 'mode: unmigrated repo with no profile stays silent' ($r.Out.Trim() -eq '')

# A folder that holds several set-up clones, the start folder of a cloud or project session (D-2026-12-22-live-branch-mode)
$clones = Join-Path $t 'clones'
New-Item -ItemType Directory -Force -Path $clones | Out-Null
$c1 = New-TestRepo $clones 'alpha'
$c2 = New-TestRepo $clones 'beta'
Write-TestFile (Join-Path $c1 'repo-profile.json') '{"version": 1, "branch_mode": "short-lived"}'
Write-TestFile (Join-Path $c2 'repo-profile.json') '{"version": 1, "branch_mode": "short-lived"}'
$r = Start-Session $clones $envOk
Check 'clones folder: the modes of the repos below it and one footer' ($r.Out -match 'alpha short-lived, beta short-lived' -and $r.Out -match 'last line `Mode: short-lived`' -and $r.Code -eq 0)
Write-TestFile (Join-Path $c2 'repo-profile.json') '{"version": 1, "branch_mode": "integration", "integration_branch": "feat/x"}'
$r = Start-Session $clones $envOk
Check 'clones folder: repos that differ are named in the footer' ($r.Out -match 'Mode: alpha short-lived .{1,3} beta integration')

$r = Invoke-StateHook $hook $null $envOk
Check 'empty stdin: exit 0' ($r.Code -eq 0)

[void](Invoke-Git $repo checkout -q feat/x)
$cursorEnv = @{ CURSOR_VERSION = '1.7.0' }
$r = Invoke-StateHook $hook @{ hook_event_name = 'sessionStart'; session_id = 's1'; workspace_roots = @($repo) } $cursorEnv
$lines = @(Get-OutLines $r.Out)
$parsed = $null
try { $parsed = $lines[0] | ConvertFrom-Json } catch { $parsed = $null }
Check 'cursor: exactly one JSON line' ($r.Code -eq 0 -and $lines.Count -eq 1 -and $parsed)
Check 'cursor: additional_context carries the branch STATE' ($parsed -and "$($parsed.additional_context)" -match 'BRANCH-GOAL' -and "$($parsed.additional_context)" -match 'confirm in 3 lines')
$r = Invoke-StateHook $hook @{ hook_event_name = 'sessionStart'; workspace_roots = @($other) } @{ CURSOR_VERSION = '1.7.0' }
Check 'cursor: unmigrated repo stays silent' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$failLine = 'WORKSTATION RULES NOT LOADED: boom'
$failTell = "Open your reply with this exact line: $failLine"
$r = Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $repo } @{ WORKSTATION_INJECT_FAIL = 'boom' }
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'claude error: loud fail is systemMessage plus SessionStart additionalContext' ($r.Code -eq 0 -and $d.systemMessage -eq $failLine -and $d.hookSpecificOutput.hookEventName -eq 'SessionStart' -and $d.hookSpecificOutput.additionalContext -eq $failTell)
$r = Invoke-StateHook $hook @{ hook_event_name = 'sessionStart'; workspace_roots = @($repo) } @{ CURSOR_VERSION = '1.7.0'; WORKSTATION_INJECT_FAIL = 'boom' }
$d = $null; try { $d = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'cursor error: same instruction in additional_context only' ($r.Code -eq 0 -and $d.additional_context -eq $failTell -and -not $d.systemMessage -and $r.Out -notmatch 'hookSpecificOutput')

Remove-TestRoot $t
Complete-StateTest
