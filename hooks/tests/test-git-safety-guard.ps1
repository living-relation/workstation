# Tests for git-safety-guard.ps1. Temp folders only; makes throwaway git repos, never touches a real one.
# Usage: pwsh -NoProfile -File hooks/tests/test-git-safety-guard.ps1
$ErrorActionPreference = 'Stop'
$guard = Join-Path (Join-Path $PSScriptRoot '..') 'git-safety-guard.ps1'
. $guard
$fail = 0
function Check([string]$What, $Ok) {
  if ($Ok) { "PASS $What" } else { "FAIL $What"; $script:fail++ }
}
$shell = if (Get-Command pwsh -ErrorAction SilentlyContinue) { 'pwsh' } else { 'powershell' }

function Invoke-Guard($Payload, [hashtable]$Env) {
  $psi = New-Object Diagnostics.ProcessStartInfo $shell, "-NoProfile -ExecutionPolicy Bypass -File `"$guard`""
  $psi.UseShellExecute = $false
  $psi.RedirectStandardInput = $true
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.EnvironmentVariables.Remove('CURSOR_VERSION')
  if ($Env) { foreach ($k in $Env.Keys) { $psi.EnvironmentVariables[[string]$k] = [string]$Env[$k] } }
  $p = [Diagnostics.Process]::Start($psi)
  $p.StandardInput.Write(($Payload | ConvertTo-Json -Compress -Depth 8))
  $p.StandardInput.Close()
  $out = $p.StandardOutput.ReadToEnd()
  $null = $p.StandardError.ReadToEnd()
  $p.WaitForExit()
  return [pscustomobject]@{ Code = $p.ExitCode; Out = $out }
}

# --- rule checks (no git repo needed) ---
function Deny([string]$Cmd, [string]$Branch = 'feat/x') { (Find-GitSafetyIssue -Command $Cmd -Branch $Branch).Deny }
function Warn([string]$Cmd, [string]$Branch = 'feat/x') { (Find-GitSafetyIssue -Command $Cmd -Branch $Branch).Warn }

Check 'deny commit --no-verify' (Deny 'git commit -m "x" --no-verify')
Check 'deny push --no-verify' (Deny 'git push --no-verify origin feat/x')
Check 'deny commit -n' (Deny 'git commit -n -m "x"')
Check 'deny commit -an' (Deny 'git commit -an -m "x"')
Check 'deny core.hooksPath override' (Deny 'git -c core.hooksPath=/dev/null commit -m "x"')
Check 'deny push --force' (Deny 'git push --force origin feat/x')
Check 'deny push --force-with-lease' (Deny 'git push --force-with-lease')
Check 'deny push -f' (Deny 'git push -f origin feat/x')
Check 'deny push -uf' (Deny 'git push -uf origin feat/x')
Check 'deny push +refspec' (Deny 'git push origin +feat/x')
Check 'deny push origin main' (Deny 'git push origin main')
Check 'deny push HEAD:main' (Deny 'git push origin HEAD:main')
Check 'deny push HEAD:refs/heads/master' (Deny 'git push origin HEAD:refs/heads/master')
Check 'deny commit on main' (Deny 'git commit -m "x"' 'main')
Check 'deny plain push on master' (Deny 'git push' 'master')
Check 'deny in a chain' (Deny 'git add . && git commit --no-verify -m "x"')
Check 'deny git path form' (Deny '/usr/bin/git push --force')
Check 'deny git.exe path form' (Deny 'C:\Git\cmd\git.exe push --force')
Check 'deny PowerShell call operator form' (Deny '& git push --force')
Check 'deny after cd in a chain' (Deny 'cd repo; git push -f')

Check 'allow normal commit on a branch' (-not (Deny 'git commit -m "x"'))
Check 'allow push -u on a branch' (-not (Deny 'git push -u origin feat/x'))
Check 'allow push --follow-tags' (-not (Deny 'git push --follow-tags origin feat/x'))
Check 'allow branch name containing main' (-not (Deny 'git push origin feat/main-fix'))
Check 'allow message that mentions --no-verify' (-not (Deny 'git commit -m "explain why --no-verify is banned"'))
Check 'allow single-quoted message with --force' (-not (Deny "git commit -m 'no --force here'"))
Check 'allow push -n (dry run)' (-not (Deny 'git push -n origin feat/x'))
Check 'allow status on main' (-not (Deny 'git status' 'main'))
Check 'allow switch -c on main' (-not (Deny 'git switch -c feat/new' 'main'))
Check 'allow pull --ff-only on main' (-not (Deny 'git pull --ff-only' 'main'))
Check 'allow tag push on main' (-not (Deny 'git push --tags' 'main'))
Check 'allow non-git command' (-not (Deny 'echo git push --force is bad'))

Check 'warn pull without --ff-only' ((Warn 'git pull') -match 'ff-only')
Check 'warn pull --rebase' ((Warn 'git pull --rebase origin main') -match 'ff-only')
Check 'no warn pull --ff-only' (-not (Warn 'git pull --ff-only'))
Check 'warn is not a deny' (-not (Deny 'git pull'))
Check 'warn branch -D' ((Warn 'git branch -D old') -match 'clean_gone')
Check 'warn worktree remove --force' ((Warn 'git worktree remove --force ../wt') -match 'clean_gone')
Check 'no warn branch -d' (-not (Warn 'git branch -d old'))
Check 'branch -D is not a deny' (-not (Deny 'git branch -D old'))

# --- process: real branch detection, output shapes ---
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("git-guard-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
& git -C $tmp init -q -b main 2>$null
if ($LASTEXITCODE -ne 0) { & git -C $tmp init -q; & git -C $tmp checkout -q -b main }
& git -C $tmp -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m init

$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git commit -m "x"' } }
Check 'process denies commit on main' ($r.Code -eq 0 -and $r.Out -match '"permissionDecision"\s*:\s*"deny"' -and $r.Out -match 'CONTRIBUTING.md')

& git -C $tmp checkout -q -b feat/demo
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git commit -m "x"' } }
Check 'process allows commit on a feature branch' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')

$r = Invoke-Guard @{ tool_name = 'PowerShell'; cwd = $tmp; tool_input = @{ command = 'git pull' } }
Check 'process warn uses systemMessage, no deny' ($r.Out -match 'systemMessage' -and $r.Out -notmatch 'deny')

$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git push --force' } } @{ CURSOR_VERSION = '1.7.0' }
Check 'cursor deny uses permission deny' ($r.Out -match '"permission"\s*:\s*"deny"')

$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git status' } } @{ CURSOR_VERSION = '1.7.0' }
Check 'cursor allow is the permission line' ($r.Out.Trim() -eq '{"permission":"allow"}')

$r = Invoke-Guard @{ tool_name = 'Write'; cwd = $tmp; tool_input = @{ file_path = 'x.txt' } }
Check 'non-shell tool is silent' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = (Join-Path $tmp 'missing'); tool_input = @{ command = 'git commit -m "x"' } }
Check 'missing cwd skips branch checks' ($r.Out.Trim() -eq '' -and $r.Code -eq 0)

Remove-Item $tmp -Recurse -Force
if ($fail) { exit 1 } else { 'ALL PASS' }
