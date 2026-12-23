# PreToolUse guard for shell commands: blocks git commands that skip safety steps.
# Deny: --no-verify (and `git commit -n`), `-c core.hooksPath=` overrides, force pushes
# (--force, --force-with-lease, -f, +refspec), commits while on main/master, and pushes to main/master.
# Allowed on main (D-2026-12-19-new-repo-path): the starter commit of a brand-new repo (no commit yet, every remote
# has no branches) and the first push of main into an empty remote. Force pushes and hook skips stay denied.
# Deny (D-2026-12-22-guard-init-hooks-path): `git config` that points core.hooksPath away from a hook folder
# (a path ending in hooks/git or .githooks is fine) or removes it. Ask for the owner's yes: `git init` in a
# folder that is not a repo yet. A repo under the temp folder or a _scratch folder is left alone by both.
# Warn only (decision D-2026-12-02-git-safety-guard): `git pull` without --ff-only, and `git branch -D` /
# `git worktree remove --force` (merged branches are cleaned by the branch-sweep hook; delete by hand only your own merged leftovers).
# The command is split into words by shell-words.ps1, so a quoted option such as "--force" counts, while a
# commit message, comment or heredoc body that mentions --no-verify is allowed. bash -c, pwsh -Command and
# $( ) are read too. The branch checked is the one of the folder the git command runs in (cd, git -C, or a
# `git switch -c name &&` earlier on the line).
# Only the owner can run a blocked command, outside the agent. There is no bypass switch.
# Usage (tests): pipe a hook payload JSON on stdin.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'shell-words.ps1')

function Exit-Allow {
  if ($env:CURSOR_VERSION) { [Console]::Out.WriteLine('{"permission":"allow"}') }
  exit 0
}

function Write-Deny {
  param([string]$Msg)
  $obj = [ordered]@{
    permission = 'deny'
    agent_message = $Msg
    hookSpecificOutput = [ordered]@{
      hookEventName = 'PreToolUse'
      permissionDecision = 'deny'
      permissionDecisionReason = $Msg
    }
  }
  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 5))
  exit 0
}

# Ask: Claude Code and Cursor's shell event both stop and show the owner the question.
function Write-Ask {
  param([string]$Msg)
  $obj = [ordered]@{
    permission = 'ask'
    user_message = $Msg
    agent_message = $Msg
    hookSpecificOutput = [ordered]@{
      hookEventName = 'PreToolUse'
      permissionDecision = 'ask'
      permissionDecisionReason = $Msg
    }
  }
  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 5))
  exit 0
}

function Write-Warn {
  param([string]$Msg)
  if ($env:CURSOR_VERSION) {
    $obj = [ordered]@{ permission = 'allow'; agent_message = $Msg; user_message = $Msg }
  } else {
    $obj = [ordered]@{
      systemMessage = $Msg
      hookSpecificOutput = [ordered]@{
        hookEventName = 'PreToolUse'
        additionalContext = $Msg
      }
    }
  }
  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 5))
  exit 0
}

function Get-CurrentBranch([string]$Cwd) {
  if ([string]::IsNullOrWhiteSpace($Cwd) -or -not (Test-Path -LiteralPath $Cwd)) { return '' }
  try {
    $b = & git -C $Cwd branch --show-current 2>$null
    if ($LASTEXITCODE -ne 0) { return '' }
    return ([string]$b).Trim()
  } catch { return '' }
}

# A throwaway test repo (D-2026-12-18-throwaway-repos): its top folder sits under the system temp folder and it
# has no remote. Commits and pushes on main are allowed there; force pushes and hook skips are still denied.
function Test-UnderTemp([string]$Path) {
  if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
  $temps = @([IO.Path]::GetTempPath(), $env:TEMP, $env:TMP, $env:TMPDIR) | Where-Object { $_ }
  $p = ([string]$Path -replace '\\', '/').TrimEnd('/') + '/'
  foreach ($t in $temps) {
    $full = $t
    try { $full = [IO.Path]::GetFullPath($t) } catch { }
    $tt = ([string]$full -replace '\\', '/').TrimEnd('/') + '/'
    if ($tt -eq '/') { continue }
    foreach ($cand in @($tt, ('/private' + $tt))) { if ($p.StartsWith($cand, [StringComparison]::OrdinalIgnoreCase)) { return $true } }
  }
  return $false
}
# A folder for throwaway work: under the temp folder, or inside a _scratch folder.
function Test-ScratchPlace([string]$Path) {
  if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
  if (Test-UnderTemp $Path) { return $true }
  return ((([string]$Path -replace '\\', '/').TrimEnd('/') + '/') -match '(?i)/_scratch/')
}
# Why a `git config` call is refused: it points core.hooksPath away from a hook folder, or removes it.
# Reading the value is fine, and so is a path that ends in hooks/git (the hook pack) or .githooks.
function Get-HooksPathChange($Words, [string]$GitDir) {
  $mode = ''; $wide = $false
  $positional = New-Object 'System.Collections.Generic.List[string]'
  $all = @($Words)
  $k = 0
  while ($k -lt $all.Count) {
    $w = [string]$all[$k]; $k++
    if ($w.StartsWith('-') -and $w.Length -gt 1) {
      $low = ($w -split '=')[0].ToLowerInvariant()
      if ($low -eq '--unset' -or $low -eq '--unset-all') { $mode = 'unset' }
      elseif ((@('--get', '--get-all', '--get-regexp', '--get-urlmatch', '--list', '-l', '--show-origin', '--show-scope', '--name-only') -contains $low) -and -not $mode) { $mode = 'read' }
      elseif ($low -eq '--global' -or $low -eq '--system') { $wide = $true }
      if (@('-f', '--file', '--blob', '--type', '--default', '--comment', '--value') -ccontains $w) { $k++ }
      continue
    }
    $positional.Add($w)
  }
  $readVerbs = @('get', 'list', 'get-all', 'get-regexp', 'get-urlmatch', 'get-color', 'get-colorbool')
  if ($positional.Count -and -not $mode) {
    $verb = $positional[0].ToLowerInvariant()
    if ($readVerbs -contains $verb) { $mode = 'read'; $positional.RemoveAt(0) }
    elseif ($verb -eq 'unset') { $mode = 'unset'; $positional.RemoveAt(0) }
    elseif ($verb -eq 'set') { $positional.RemoveAt(0) }
  }
  if (-not $positional.Count -or $positional[0].ToLowerInvariant() -ne 'core.hookspath' -or $mode -eq 'read') { return '' }
  if (-not $wide -and (Test-ScratchPlace $GitDir)) { return '' }
  if ($mode -eq 'unset') { return 'it removes core.hooksPath, which turns the commit checks off' }
  if ($positional.Count -lt 2) { return '' }
  if ((([string]$positional[1]) -replace '\\', '/').TrimEnd('/') -match '(?i)(^|/)(hooks/git|\.githooks)$') { return '' }
  return 'it points core.hooksPath away from the hook pack, which turns the commit checks off'
}
# Why a `git init` needs the owner's yes: the folder is not a repo yet and is not a throwaway place.
# -Known is false when the folder cannot be told (a cd or -C into a variable): then nothing is asked.
function Get-PlainFolderInit($Words, [string]$GitDir, [bool]$Known) {
  $positional = New-Object 'System.Collections.Generic.List[string]'
  $all = @($Words)
  $k = 0
  while ($k -lt $all.Count) {
    $w = [string]$all[$k]; $k++
    if ($w.StartsWith('-') -and $w.Length -gt 1) {
      if (@('--template', '--separate-git-dir', '-b', '--initial-branch', '--object-format', '--ref-format') -ccontains $w) { $k++ }
      continue
    }
    $positional.Add($w)
  }
  $target = $GitDir
  if ($positional.Count) { $target = Resolve-GuardDir $GitDir $positional[0] }
  if (-not $Known -or -not $target) { return '' }
  if ((Test-ScratchPlace $target) -or (Test-Path -LiteralPath (Join-Path $target '.git'))) { return '' }
  return "git init would turn a plain folder into a repo ($target). A new repo is made with the new-repo skill; a throwaway test repo belongs under the temp folder"
}
function Test-ThrowawayRepo([string]$Dir) {
  if ([string]::IsNullOrWhiteSpace($Dir) -or -not (Test-Path -LiteralPath $Dir -PathType Container)) { return $false }
  try {
    $top = & git -C $Dir rev-parse --show-toplevel 2>$null
    if ($LASTEXITCODE -ne 0 -or -not (Test-UnderTemp ([string]$top).Trim())) { return $false }
    $remotes = @(& git -C $Dir remote 2>$null)
    if ($LASTEXITCODE -ne 0) { return $false }
    return (@($remotes | Where-Object { "$_".Trim() }).Count -eq 0)
  } catch { return $false }
}
# A push from a throwaway repo stays local: no destination, or a folder under the temp folder (not a URL).
function Test-LocalTempDestination([string]$Base, $Positional) {
  $dest = @($Positional)
  if (-not $dest.Count) { return $true }
  $d = [string]$dest[0]
  if ($d -match '://|^[^/\\:]+@[^:]+:') { return $false }
  $full = Resolve-GuardDir $Base $d
  return [bool]($full -and (Test-UnderTemp $full))
}

# Runs git with no prompts; returns @{ Code; Out } (Code -1 on error). Works on Windows PowerShell 5.1 and pwsh.
function Invoke-GuardGit([string[]]$GitArgs) {
  $saved = @($env:GIT_TERMINAL_PROMPT, $env:GCM_INTERACTIVE)
  try {
    $env:GIT_TERMINAL_PROMPT = '0'; $env:GCM_INTERACTIVE = 'never'
    $out = & git @GitArgs 2>$null
    return @{ Code = $LASTEXITCODE; Out = (@($out) -join "`n") }
  } catch { return @{ Code = -1; Out = '' } }
  finally { $env:GIT_TERMINAL_PROMPT = $saved[0]; $env:GCM_INTERACTIVE = $saved[1] }
}
# True only when `git ls-remote --heads <remote>` answers and lists no branch. Unknown counts as not empty.
function Test-RemoteEmpty([string]$Dir, [string]$Remote) {
  $r = Invoke-GuardGit @('-C', $Dir, 'ls-remote', '--heads', $Remote)
  return ($r.Code -eq 0 -and -not $r.Out.Trim())
}
# Starter commit of a brand-new repo (D-2026-12-19-new-repo-path): no commit yet, it has a remote, and every remote
# answers with no branches. There is nothing to open a pull request against yet.
function Test-NewRepoFirstCommit([string]$Dir) {
  if ([string]::IsNullOrWhiteSpace($Dir) -or -not (Test-Path -LiteralPath $Dir -PathType Container)) { return $false }
  $in = Invoke-GuardGit @('-C', $Dir, 'rev-parse', '--is-inside-work-tree')
  if ($in.Code -ne 0 -or $in.Out.Trim() -ne 'true') { return $false }
  if ((Invoke-GuardGit @('-C', $Dir, 'rev-parse', '--verify', '-q', 'HEAD')).Code -eq 0) { return $false }
  $rem = Invoke-GuardGit @('-C', $Dir, 'remote')
  $names = @($rem.Out -split '\s+' | Where-Object { $_ })
  if ($rem.Code -ne 0 -or -not $names.Count) { return $false }
  foreach ($name in $names) { if (-not (Test-RemoteEmpty $Dir $name)) { return $false } }
  return $true
}
# First push of main into an empty remote (D-2026-12-19-new-repo-path): only main/master (by name, or the current
# branch when it is main), and only when the destination answers with no branches.
function Test-NewRepoFirstPush([string]$Dir, $Positional, [string]$Current) {
  $pos = @($Positional)
  $dest = ''
  if ($pos.Count) { $dest = [string]$pos[0] }
  $specs = @($pos | Select-Object -Skip 1)
  $onMain = $Current -match '^(main|master)$'
  if (-not $specs.Count) { if (-not $onMain) { return $false } }
  else {
    foreach ($sp in $specs) {
      $ok = ($sp -match '(?i)^((HEAD|@|main|master|refs/heads/(main|master)):)?(refs/heads/)?(main|master)$') -or ($sp -match '^(HEAD|@)$' -and $onMain)
      if (-not $ok) { return $false }
    }
  }
  if (-not $dest) {
    $b = $Current; if (-not $b) { $b = 'main' }
    $up = Invoke-GuardGit @('-C', $Dir, 'config', '--get', "branch.$b.remote")
    $dest = $up.Out.Trim(); if (-not $dest) { $dest = 'origin' }
  }
  return (Test-RemoteEmpty $Dir $dest)
}

# The folder a path names, or $null when it cannot be known (a variable, a wildcard, `cd -`).
function Resolve-GuardDir([string]$Base, [string]$Path) {
  if (-not $Path -or $Path -eq '-' -or $Path -match '[$`*?]') { return $null }
  $p = $Path
  if ($p -eq '~' -or $p -match '^~[\\/]') {
    $userHome = $env:USERPROFILE; if (-not $userHome) { $userHome = $HOME }
    $p = $userHome + $p.Substring(1)
  }
  if ($env:OS -eq 'Windows_NT' -and $p -match '^/(?:mnt/)?([a-zA-Z])(/.*)?$') { $p = $Matches[1] + ':' + $(if ($Matches[2]) { $Matches[2] } else { '/' }) }
  try {
    if (-not [IO.Path]::IsPathRooted($p)) {
      if (-not $Base) { return $null }
      $p = [IO.Path]::Combine($Base, $p)
    }
    return [IO.Path]::GetFullPath($p)
  } catch { return $null }
}

# Reads the words after `git <sub>`: option values (a message, a push option) are never read as options.
function Read-GitOptions([string]$Sub, $Words) {
  $all = @($Words)
  $r = @{ NoVerify = $false; Force = $false; Plus = $false; Long = @{}; Short = ''; Positional = (New-Object 'System.Collections.Generic.List[string]') }
  $longValue = @('--message', '--file', '--reuse-message', '--reedit-message', '--template', '--author', '--date', '--fixup', '--squash', '--trailer', '--pathspec-from-file', '--push-option', '--repo', '--receive-pack', '--exec')
  $takesValue = ''
  $attached = ''
  if ($Sub -eq 'commit') { $takesValue = 'mFCct'; $attached = 'Su' }
  elseif ($Sub -eq 'push') { $takesValue = 'o' }
  elseif ($Sub -eq 'merge' -or $Sub -eq 'tag') { $takesValue = 'mF' }
  $k = 0
  $done = $false
  while ($k -lt $all.Count) {
    $w = [string]$all[$k]
    $k++
    if ($done -or -not $w.StartsWith('-') -or $w.Length -lt 2) {
      if ($w.StartsWith('+') -and $w.Length -gt 1) { $r.Plus = $true }
      $r.Positional.Add($w)
      continue
    }
    if ($w -eq '--') { $done = $true; continue }
    if ($w.StartsWith('--')) {
      if ($w -match '(?i)^--no-veri(f|fy)?(=|$)') { $r.NoVerify = $true }
      if ($w -match '(?i)^--force(-with-lease|-if-includes)?(=|$)') { $r.Force = $true }
      $r.Long[($w -split '=')[0].ToLowerInvariant()] = $true
      if ($longValue -contains $w) { $k++ }
      continue
    }
    for ($j = 1; $j -lt $w.Length; $j++) {
      $letter = [string]$w[$j]
      if ($takesValue.Contains($letter)) { if ($j -eq $w.Length - 1) { $k++ }; break }
      if ($attached.Contains($letter)) { break }
      $r.Short += $letter
    }
  }
  if ($Sub -eq 'push' -and $r.Short.Contains('f')) { $r.Force = $true }
  return $r
}

# Returns @{ Deny = <reason or ''>; Warn = <reason or ''>; Ask = <reason or ''> } for one command line. -Branch is the branch of
# -Cwd when the caller knows it; other folders (cd, git -C) are asked with git.
function Find-GitSafetyIssue {
  param([string]$Command, [string]$Branch, [string]$Cwd, [string]$Shell = 'any')
  $deny = ''
  $warn = ''
  $ask = ''
  $branches = @{}
  if ($PSBoundParameters.ContainsKey('Branch')) { $branches["$Cwd"] = $Branch }
  $dir = "$Cwd"
  $known = -not [string]::IsNullOrWhiteSpace($dir)
  $switched = $null
  $stack = New-Object 'System.Collections.Generic.Stack[object]'
  foreach ($c in (Get-ShellCommands $Command $Shell)) {
    if ($c.Mark -eq 'push') { $stack.Push(@($dir, $switched, $known)); continue }
    if ($c.Mark -eq 'pop') { if ($stack.Count) { $saved = $stack.Pop(); $dir = $saved[0]; $switched = $saved[1]; $known = $saved[2] }; continue }
    $words = @($c.Args)
    if (@('cd', 'chdir', 'pushd', 'set-location', 'sl', 'push-location') -contains $c.Name) {
      $to = @($words | Where-Object { -not ([string]$_).StartsWith('-') -and $_ -ne '/d' })
      if ($to.Count) {
        $new = Resolve-GuardDir $dir ([string]$to[0])
        if ($new -and ($c.Sep -eq '&&' -or (Test-Path -LiteralPath $new -PathType Container))) { $dir = $new; $switched = $null; $known = $true }
        else { $known = $false }
      }
    }
    if ($c.Name -ne 'git') {
      if ($switched -and $c.Sep -ne '&&' -and $c.Sep -ne '|' -and $switched.Branch -notmatch '^(main|master)$') { $switched = $null }
      continue
    }
    # Global options come before the subcommand.
    $gitDir = $dir
    $gitKnown = $known
    $k = 0
    while ($k -lt $words.Count -and ([string]$words[$k]).StartsWith('-')) {
      $opt = [string]$words[$k]
      $value = ''
      if (($k + 1) -lt $words.Count) { $value = [string]$words[$k + 1] }
      if ($opt -ceq '-C') { $new = Resolve-GuardDir $gitDir $value; if ($new) { $gitDir = $new } else { $gitKnown = $false }; $k += 2; continue }
      if (($opt -ceq '-c' -and $value -match '(?i)^core\.hooksPath(=|$)') -or $opt -match '(?i)^--config-env=core\.hooksPath=') { $deny = 'it overrides core.hooksPath, which skips the repo hooks' }
      if (@('-c', '--git-dir', '--work-tree', '--namespace', '--config-env') -ccontains $opt) { $k += 2; continue }
      $k++
    }
    if ($deny) { break }
    if ($k -ge $words.Count) { continue }
    $sub = ([string]$words[$k]).ToLowerInvariant()
    $rest = @()
    if (($k + 1) -lt $words.Count) { $rest = @($words[($k + 1)..($words.Count - 1)]) }
    $o = Read-GitOptions $sub $rest
    if ($o.NoVerify) { $deny = 'it uses --no-verify, which skips the repo hooks'; break }
    if ($sub -eq 'commit' -and $o.Short.Contains('n')) { $deny = 'git commit -n skips the repo hooks (same as --no-verify)'; break }
    if ($sub -eq 'config') { $why = Get-HooksPathChange $rest $gitDir; if ($why) { $deny = $why; break } }
    if ($sub -eq 'init' -and -not $ask) { $ask = Get-PlainFolderInit $rest $gitDir $gitKnown }

    $current = ''
    if ($sub -eq 'commit' -or $sub -eq 'push') {
      if ($switched -and $switched.Dir -eq $gitDir) { $current = $switched.Branch }
      else {
        if (-not $branches.ContainsKey($gitDir)) { $branches[$gitDir] = Get-CurrentBranch $gitDir }
        $current = [string]$branches[$gitDir]
      }
    }
    $throwaway = $false
    if (($sub -eq 'commit' -or $sub -eq 'push') -and (Test-ThrowawayRepo $gitDir)) {
      $throwaway = ($sub -eq 'commit') -or (Test-LocalTempDestination $gitDir $o.Positional)
    }
    if ($sub -eq 'push') {
      # main/master by any spelling, or a refspec that takes every branch with it (`:` or a wildcard).
      $toMain = '(?i)^\+?(:|([^:]*:)?((refs/)?heads/)?(main|master)|([^:]*:)?(refs/heads/)?\*)$'
      if ($o.Force -or $o.Plus -or $o.Long.ContainsKey('--mirror')) { $deny = 'it is a force push'; break }
      $namesMain = @($o.Positional | Where-Object { $_ -match $toMain }).Count -gt 0
      if ($throwaway) { }
      elseif ($o.Long.ContainsKey('--all') -or $o.Long.ContainsKey('--branches')) { $deny = 'it pushes to main/master; open a pull request instead'; break }
      elseif (($namesMain -or $current -match '^(main|master)$') -and (Test-NewRepoFirstPush $gitDir $o.Positional $current)) { }
      elseif ($namesMain) {
        $deny = 'it pushes to main/master; open a pull request instead'; break
      }
      elseif ($current -match '^(main|master)$' -and -not ($o.Long.ContainsKey('--tags') -or $o.Long.ContainsKey('--delete') -or $o.Short.Contains('d'))) {
        # From main, only a push that names what it sends is safe.
        $specs = @($o.Positional | Select-Object -Skip 1)
        if (-not $specs.Count -or @($specs | Where-Object { $_ -match '^(HEAD|@)$|[$`]' }).Count) {
          $deny = "the current branch is $current; push a feature branch and open a pull request"; break
        }
      }
    }
    if ($sub -eq 'commit' -and $current -match '^(main|master)$' -and -not $throwaway -and -not (Test-NewRepoFirstCommit $gitDir)) {
      $deny = "the current branch is $current; make a feature branch first (git switch -c <name>)"; break
    }
    $forced = $o.Short.Contains('f') -or $o.Long.ContainsKey('--force')
    if (($sub -eq 'branch' -and ($o.Short.Contains('D') -or (($o.Short.Contains('d') -or $o.Long.ContainsKey('--delete')) -and $forced))) -or
        ($sub -eq 'worktree' -and $o.Positional.Count -and $o.Positional[0] -eq 'remove' -and $forced)) {
      $warn = 'force-deleting a branch or worktree loses unmerged work; delete only a branch or worktree you made whose PR merged, never in bulk (no /clean_gone)'
    }
    if ($sub -eq 'pull' -and -not $o.Long.ContainsKey('--ff-only')) {
      $warn = 'git pull without --ff-only can create a merge commit or rewrite local work; the workstation rule is git pull --ff-only'
    }

    # A branch switch earlier on the line decides what a later commit lands on. A new or other branch counts
    # only along an && chain (if the switch fails nothing else runs); a switch to main always counts.
    if ($sub -eq 'switch' -or $sub -eq 'checkout') {
      $target = $null
      for ($j = 0; $j -lt $rest.Count - 1; $j++) {
        if (@('-c', '-C', '-b', '-B', '--create', '--force-create', '--orphan') -ccontains [string]$rest[$j]) { $target = [string]$rest[$j + 1]; break }
      }
      if (-not $target -and $o.Positional.Count -eq 1 -and ($sub -eq 'switch' -or $o.Positional[0] -match '^(main|master)$')) { $target = $o.Positional[0] }
      if ($target -and $target -ne '-' -and ($c.Sep -eq '&&' -or $target -match '^(main|master)$')) { $switched = @{ Dir = $gitDir; Branch = $target } }
    }
    if ($switched -and $c.Sep -ne '&&' -and $c.Sep -ne '|' -and $switched.Branch -notmatch '^(main|master)$') { $switched = $null }
  }
  return @{ Deny = $deny; Warn = $warn; Ask = $ask }
}

if ($MyInvocation.InvocationName -ne '.') {
  $raw = ''
  # Hook payloads are UTF-8; [Console]::In decodes with the OEM code page, which broke non-ASCII cwd paths.
  try { $raw = (New-Object IO.StreamReader([Console]::OpenStandardInput(), (New-Object Text.UTF8Encoding $false))).ReadToEnd() } catch { Exit-Allow }
  if ([string]::IsNullOrWhiteSpace($raw)) { Exit-Allow }
  $in = $null
  try { $in = $raw | ConvertFrom-Json } catch { Exit-Allow }
  $tool = [string]$in.tool_name
  $shellTools = @('Bash', 'PowerShell', 'Shell')
  if ($shellTools -notcontains $tool) { Exit-Allow }
  $cmd = [string]$in.tool_input.command
  if ($cmd -notmatch '(?i)\bgit\b') { Exit-Allow }
  $r = Find-GitSafetyIssue -Command $cmd -Cwd ([string]$in.cwd) -Shell (Get-ShellKind $tool)
  if ($r.Deny) {
    Write-Deny "Blocked by git-safety-guard: $($r.Deny). Only the owner can run this, outside the agent. Rules: CONTRIBUTING.md (branch -> PR -> owner's yes; no --no-verify; no force-push)."
  }
  if ($r.Ask) { Write-Ask "git-safety-guard: $($r.Ask). It runs only on the owner's yes." }
  if ($r.Warn) { Write-Warn "git-safety-guard warning: $($r.Warn)." }
  Exit-Allow
}
