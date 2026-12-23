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
foreach ($spec in @(':', 'refs/heads/*:refs/heads/*', 'feat:heads/main', ':main', 'feat:main')) {
  Check "deny push origin $spec" (Deny "git push origin $spec")
  Check "deny push origin $spec while on main" (Deny "git push origin $spec" 'main')
}
Check 'allow push of a tag wildcard' (-not (Deny 'git push origin refs/tags/*'))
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

# --- the commit checks stay on; git init needs the owner's yes (D-2026-12-22-guard-init-hooks-path) ---
function Ask([string]$Cmd, [string]$Cwd) { (Find-GitSafetyIssue -Command $Cmd -Branch 'feat/x' -Cwd $Cwd).Ask }
Check 'deny config core.hooksPath elsewhere' ((Deny 'git config core.hooksPath /dev/null') -match 'away from the hook pack')
Check 'deny config --global core.hooksPath elsewhere' (Deny 'git config --global core.hooksPath C:\none')
Check 'deny config --unset core.hooksPath' ((Deny 'git config --unset core.hooksPath') -match 'removes core.hooksPath')
Check 'deny config unset core.hooksPath (new form)' (Deny 'git config unset core.hooksPath')
Check 'deny config set core.hooksPath elsewhere (new form)' (Deny 'git config set core.hooksPath /srv/none')
Check 'deny config with a quoted key and value' (Deny 'git config "core.hooksPath" "/dev/null"')
Check 'deny config in a chain' (Deny 'git status && git config core.hookspath none')
Check 'allow config core.hooksPath to the hook pack' (-not (Deny 'git config core.hooksPath C:\projects\active\workstation\hooks\git'))
Check 'allow config core.hooksPath to the hook pack (forward slashes)' (-not (Deny 'git config core.hooksPath "$WS/hooks/git"'))
Check 'allow config core.hooksPath .githooks' (-not (Deny 'git config core.hooksPath .githooks'))
Check 'allow reading core.hooksPath' (-not (Deny 'git config --get core.hooksPath'))
Check 'allow reading core.hooksPath (bare key)' (-not (Deny 'git config core.hooksPath'))
Check 'allow reading core.hooksPath (new form)' (-not (Deny 'git config get core.hooksPath'))
Check 'allow another config key' (-not (Deny 'git config user.name x'))
$tempRepo = Join-Path ([IO.Path]::GetTempPath()) 'guard-test-not-made'
Check 'allow config core.hooksPath in a repo under the temp folder' (-not (Find-GitSafetyIssue -Command 'git config core.hooksPath none' -Branch 'feat/x' -Cwd $tempRepo).Deny)
Check 'deny config --global even from the temp folder' ((Find-GitSafetyIssue -Command 'git config --global core.hooksPath none' -Branch 'feat/x' -Cwd $tempRepo).Deny)
$plain = if ($env:OS -eq 'Windows_NT') { 'C:\plain-folder-for-guard-test' } else { '/srv/plain-folder-for-guard-test' }
Check 'ask git init in a plain folder' ((Ask 'git init' $plain) -match 'plain folder')
Check 'ask git init <new folder>' ((Ask 'git init -b main newthing' $plain) -match 'newthing')
Check 'ask git init after cd to a plain folder' ((Ask "cd `"$plain`" && git init" $tempRepo) -match 'plain folder')
Check 'ask is not a deny' (-not (Find-GitSafetyIssue -Command 'git init' -Branch 'feat/x' -Cwd $plain).Deny)
Check 'no ask: git init under the temp folder' (-not (Ask 'git init' $tempRepo))
Check 'no ask: git init <temp folder> from a plain folder' (-not (Ask ('git init "' + ($tempRepo -replace '\\', '/') + '"') $plain))
Check 'no ask: a _scratch folder' (-not (Ask 'git init' (Join-Path (Join-Path $plain '_scratch') 'try')))
Check 'no ask: the folder is a variable' (-not (Ask 'git init "$d"' $plain))
Check 'no ask: cd into a variable first' (-not (Ask 'cd "$d"; git init' $plain))
Check 'no ask: git -C into a variable' (-not (Ask 'git -C $d init' $plain))
Check 'no ask: folder not known' (-not (Ask 'git init' ''))
Check 'no ask: other git commands' (-not (Ask 'git status' $plain))
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (Test-Path -LiteralPath (Join-Path $repoRoot '.git')) { Check 'no ask: the folder is already a repo' (-not (Ask 'git init' $repoRoot)) }
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $plain; tool_input = @{ command = 'git init' } }
Check 'process: git init in a plain folder asks (Claude Code shape)' ($r.Code -eq 0 -and $r.Out -match '"permissionDecision":"ask"' -and $r.Out -match "owner's yes")
$r = Invoke-Guard @{ tool_name = 'Shell'; cwd = $plain; tool_input = @{ command = 'git init' } } @{ CURSOR_VERSION = '1.0' }
Check 'process: git init in a plain folder asks (Cursor shape)' ($r.Code -eq 0 -and $r.Out -match '"permission":"ask"')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $plain; tool_input = @{ command = 'git config --unset core.hooksPath' } }
Check 'process: removing core.hooksPath is denied' ($r.Code -eq 0 -and $r.Out -match '"permissionDecision":"deny"')

# --- word reading: quoted options, wrappers, comments, heredocs, other folders ---
Check 'deny quoted "--force"' (Deny 'git push "--force"')
Check 'deny quoted "HEAD:main"' (Deny 'git push origin "HEAD:main"')
Check 'deny quoted "--no-verify"' (Deny 'git commit "--no-verify" -m x')
Check 'deny quoted -c core.hooksPath' (Deny 'git -c "core.hooksPath=/dev/null" commit -m x')
Check 'deny push --mirror' (Deny 'git push --mirror')
Check 'deny push --all' (Deny 'git push --all')
Check 'deny bash -c' (Deny "bash -c 'git push -f'")
Check 'deny pwsh -c' (Deny 'pwsh -c "git push -f"')
Check 'deny VAR= prefix' (Deny 'FOO=1 git push -f')
Check 'deny command prefix' (Deny 'command git push -f')
Check 'deny sudo prefix' (Deny 'sudo git push -f')
Check 'deny subshell' (Deny '(git push -f)')
Check 'deny script block' (Deny 'if ($true) { git push -f }')
Check 'deny after single &' (Deny 'true & git push -f')
Check 'deny $( ) inside quotes' (Deny 'echo "$(git push -f)"')
Check 'deny quoted git.exe path' (Deny "& 'C:\Program Files\Git\cmd\git.exe' push -f")
Check 'deny bash line continuation' (Deny "git push \`n  --force")
Check 'deny PowerShell line continuation' (Deny "git push ```n  --force")
Check 'deny heredoc fed to bash' (Deny "bash <<'EOF'`ngit push -f`nEOF")
Check 'deny switch main then commit' (Deny 'git switch main && git commit -m x')
Check 'allow comment' (-not (Deny 'git status # git push --force is banned'))
Check 'allow heredoc message' (-not (Deny "git commit -F - <<'EOF'`ndocs`n`ngit push --force is banned`nEOF"))
Check 'allow heredoc with an odd quote' (-not (Deny "git commit -m `"`$(cat <<'EOF'`nan odd `" quote`ngit commit --no-verify`nEOF`n)`""))
Check 'allow heredoc fed to python' (-not (Deny "python - <<'EOF'`nx = 'git push -f'`ngit push -f`nEOF"))
Check 'allow PowerShell here-string' (-not (Deny "`$m = @'`nit's done`ngit push -f is banned`n'@`ngit commit -m `$m"))
Check 'allow attached message -m"note"' (-not (Deny 'git commit -m"note"'))
Check 'allow commit -uno' (-not (Deny 'git commit -uno -m x'))
Check 'allow stash push on main' (-not (Deny 'git stash push -m wip' 'main'))
Check 'allow log mentioning commit on main' (-not (Deny 'git log --grep commit' 'main'))
Check 'allow feature push while on main' (-not (Deny 'git push -u origin feat/x' 'main'))
Check 'deny push HEAD while on main' (Deny 'git push origin HEAD' 'main')
Check 'allow switch -c && commit on main' (-not (Deny 'git switch -c feat/n && git commit -m x' 'main'))
Check 'deny switch -c ; commit on main' (Deny 'git switch -c feat/n; git commit -m x' 'main')

$two = Join-Path ([IO.Path]::GetTempPath()) ("git-guard2-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$onMain = Join-Path $two 'on-main'
$onFeat = Join-Path $two 'on-feat'
$accent = Join-Path $two ('main-' + [char]0x00E9)
foreach ($pair in @(@($onMain, 'main'), @($onFeat, 'feat'), @($accent, 'main'))) {
  New-Item -ItemType Directory -Force -Path $pair[0] | Out-Null
  & git -C $pair[0] init -q 2>$null
  & git -C $pair[0] symbolic-ref HEAD ("refs/heads/" + $pair[1])
  # A remote makes it a real repo; a temp repo with no remote is a throwaway (allowed, tested below).
  & git -C $pair[0] remote add origin https://example.invalid/r.git
}
$m = $onMain -replace '\\', '/'
$f = $onFeat -replace '\\', '/'
function DenyAt([string]$Cmd, [string]$Cwd) { (Find-GitSafetyIssue -Command $Cmd -Cwd $Cwd -Shell 'bash').Deny }
Check 'git -C <main repo> commit is denied from a feature folder' (DenyAt "git -C `"$m`" commit -m x" $onFeat)
Check 'git -C <feature repo> commit is allowed from a main folder' (-not (DenyAt "git -C `"$f`" commit -m x" $onMain))
Check 'cd <feature repo> && commit is allowed from a main folder' (-not (DenyAt "cd `"$f`" && git commit -m x" $onMain))
Check 'cd <main repo> && commit is denied from a feature folder' (DenyAt "cd `"$m`" && git commit -m x" $onFeat)
Check 'a cd inside ( ) does not leak' (DenyAt "(cd `"$f`" && git status); git commit -m x" $onMain)
$json = @{ tool_name = 'Bash'; cwd = $accent; tool_input = @{ command = 'git commit -m "x"' } } | ConvertTo-Json -Compress
$psi = New-Object Diagnostics.ProcessStartInfo $shell, "-NoProfile -ExecutionPolicy Bypass -File `"$guard`""
$psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true
$psi.EnvironmentVariables.Remove('CURSOR_VERSION')
$p = [Diagnostics.Process]::Start($psi)
$bytes = [Text.Encoding]::UTF8.GetBytes($json)
$p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length); $p.StandardInput.Close()
$out = $p.StandardOutput.ReadToEnd(); $p.WaitForExit()
Check 'process denies commit on main in a non-ASCII folder (UTF-8 payload)' ($out -match 'deny')
Remove-Item $two -Recurse -Force

# --- process: real branch detection, output shapes ---
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("git-guard-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
& git -C $tmp init -q -b main 2>$null
if ($LASTEXITCODE -ne 0) { & git -C $tmp init -q; & git -C $tmp checkout -q -b main }
& git -C $tmp -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m init

# Throwaway test repo (D-2026-12-18-throwaway-repos): under the temp folder, no remote.
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git commit -m "x"' } }
Check 'throwaway temp repo: commit on main is allowed' ($r.Code -eq 0 -and $r.Out -notmatch 'deny')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git push' } }
Check 'throwaway temp repo: push on main is allowed' ($r.Out -notmatch 'deny')
$bare = ($tmp -replace '\\', '/') + '-bare'
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = "git push `"$bare`" main" } }
Check 'throwaway temp repo: push main to a temp folder is allowed' ($r.Out -notmatch 'deny')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git push https://github.com/o/r.git main' } }
Check 'throwaway temp repo: push to a URL is still denied' ($r.Out -match 'deny')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git push --force' } }
Check 'throwaway temp repo: force push is still denied' ($r.Out -match 'deny')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $tmp; tool_input = @{ command = 'git commit --no-verify -m x' } }
Check 'throwaway temp repo: --no-verify is still denied' ($r.Out -match 'deny')

& git -C $tmp remote add origin https://example.invalid/r.git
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

# --- brand-new repo (D-2026-12-19-new-repo-path): starter commit and first push of main into an empty remote ---
$nr = Join-Path ([IO.Path]::GetTempPath()) ("git-guard-new-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$nrBare = Join-Path $nr 'remote.git'
$nrRepo = Join-Path $nr 'new'
New-Item -ItemType Directory -Force -Path $nrRepo | Out-Null
& git init -q --bare $nrBare 2>$null
& git -C $nrRepo init -q 2>$null
& git -C $nrRepo symbolic-ref HEAD refs/heads/main
& git -C $nrRepo remote add origin ($nrBare -replace '\\', '/')
function DenyNew([string]$Cmd) { (Find-GitSafetyIssue -Command $Cmd -Cwd $nrRepo -Shell 'bash').Deny }
Check 'new repo: starter commit on main is allowed' (-not (DenyNew 'git commit -m start'))
Check 'new repo: starter commit --no-verify is still denied' (DenyNew 'git commit --no-verify -m start')
$r = Invoke-Guard @{ tool_name = 'Bash'; cwd = $nrRepo; tool_input = @{ command = 'git commit -m "start"' } }
Check 'new repo: process allows the starter commit' ($r.Code -eq 0 -and $r.Out -notmatch 'deny')
& git -C $nrRepo -c user.name=t -c user.email=t@example.com commit -q --allow-empty -m start
Check 'new repo: second commit on main is denied' ((DenyNew 'git commit -m second') -match 'feature branch')
Check 'new repo: first push of main is allowed' (-not (DenyNew 'git push -u origin main'))
Check 'new repo: plain first push from main is allowed' (-not (DenyNew 'git push'))
Check 'new repo: push HEAD:main is allowed' (-not (DenyNew 'git push origin HEAD:main'))
Check 'new repo: force push is still denied' (DenyNew 'git push --force -u origin main')
Check 'new repo: +main is still denied' (DenyNew 'git push origin +main')
Check 'new repo: --no-verify push is still denied' (DenyNew 'git push --no-verify origin main')
Check 'new repo: --all is still denied' (DenyNew 'git push --all origin')
Check 'new repo: feat:main is still denied' (DenyNew 'git push origin feat:main')
& git -C $nrRepo push -q origin main 2>$null
Check 'new repo: push to main after the first is denied' (DenyNew 'git push origin main')
$late = Join-Path $nr 'late'
New-Item -ItemType Directory -Force -Path $late | Out-Null
& git -C $late init -q 2>$null
& git -C $late symbolic-ref HEAD refs/heads/main
& git -C $late remote add origin ($nrBare -replace '\\', '/')
Check 'new repo: unborn clone of a remote that has branches is denied' ((Find-GitSafetyIssue -Command 'git commit -m x' -Cwd $late -Shell 'bash').Deny)
Remove-Item $nr -Recurse -Force

Remove-Item $tmp -Recurse -Force
if ($fail) { exit 1 } else { 'ALL PASS' }
