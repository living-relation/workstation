# PreToolUse guard for shell commands: blocks git commands that skip safety steps.
# Deny: --no-verify (and `git commit -n`), `-c core.hooksPath=` overrides, force pushes
# (--force, --force-with-lease, -f, +refspec), commits while on main/master, and pushes to main/master.
# Warn only (decision D-2026-12-02-git-safety-guard): `git pull` without --ff-only, and `git branch -D` /
# `git worktree remove --force` (merged-branch cleanup is left to GitHub/Claude; only your own merged leftovers).
# Quoted text is ignored, so a commit message that mentions --no-verify is allowed.
# Only the owner can run a blocked command, outside the agent. There is no bypass switch.
# Usage (tests): pipe a hook payload JSON on stdin.
$ErrorActionPreference = 'Stop'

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

# Remove quoted text so messages and paths in quotes do not trigger a match.
function Remove-QuotedText([string]$Text) {
  $t = [regex]::Replace($Text, '"(?:[^"\\]|\\.)*"', '""')
  return [regex]::Replace($t, "'[^']*'", "''")
}

# Split a command line into simple commands on ; && || | and new lines.
function Get-CommandParts([string]$Text) {
  return @([regex]::Split($Text, '\r?\n|;|&&|\|\||\|') | ForEach-Object { $_.Trim() } | Where-Object { $_ })
}

function Get-CurrentBranch([string]$Cwd) {
  if ([string]::IsNullOrWhiteSpace($Cwd) -or -not (Test-Path -LiteralPath $Cwd)) { return '' }
  try {
    $b = & git -C $Cwd branch --show-current 2>$null
    if ($LASTEXITCODE -ne 0) { return '' }
    return ([string]$b).Trim()
  } catch { return '' }
}

# Returns @{ Deny = <reason or ''>; Warn = <reason or ''> } for one command line.
function Find-GitSafetyIssue {
  param([string]$Command, [string]$Branch)
  $deny = ''
  $warn = ''
  $clean = Remove-QuotedText $Command
  foreach ($part in (Get-CommandParts $clean)) {
    $m = [regex]::Match($part, '(?i)^(&\s*)?([^\s]*[/\\])?git(\.exe)?\s')
    if (-not $m.Success) { continue }
    $git = ' ' + $part.Substring($m.Index + $m.Length).Trim() + ' '
    if ($git -match '(?i)\s-c\s+core\.hooksPath\s*=') { $deny = 'it overrides core.hooksPath, which skips the repo hooks'; break }
    if ($git -match '(?i)\s--no-verify(\s|=)') { $deny = 'it uses --no-verify, which skips the repo hooks'; break }
    $isCommit = $git -match '(?i)\scommit\s'
    $isPush = $git -match '(?i)\spush\s'
    $isPull = $git -match '(?i)\spull\s'
    if ($isCommit -and $git -match '\s-[a-zA-Z]*n[a-zA-Z]*\s') { $deny = 'git commit -n skips the repo hooks (same as --no-verify)'; break }
    if ($isPush) {
      if ($git -match '(?i)\s--force(-with-lease|-if-includes)?(\s|=)' -or $git -match '\s-[a-zA-Z]*f[a-zA-Z]*\s' -or $git -match '\s\+[^\s]+') {
        $deny = 'it is a force push'; break
      }
      if ($git -match '(?i)\s(\S*:)?(refs/heads/)?(main|master)\s') { $deny = 'it pushes to main/master; open a pull request instead'; break }
      if ($Branch -match '^(main|master)$' -and $git -notmatch '(?i)\s(--tags|--delete|-d)\s') {
        $deny = "the current branch is $Branch; push a feature branch and open a pull request"; break
      }
    }
    if ($isCommit -and $Branch -match '^(main|master)$') {
      $deny = "the current branch is $Branch; make a feature branch first (git switch -c <name>)"; break
    }
    if ($git -cmatch '\sbranch\s(.*\s)?(-D|--delete\s+--force|--force\s+--delete)\s' -or $git -match '(?i)\sworktree\s+remove\s(.*\s)?(--force|-f)\s') {
      $warn = 'force-deleting a branch or worktree loses unmerged work; delete only a branch or worktree you made whose PR merged, never in bulk (no /clean_gone)'
    }
    if ($isPull -and $git -notmatch '(?i)\s--ff-only(\s|=)') {
      $warn = 'git pull without --ff-only can create a merge commit or rewrite local work; the workstation rule is git pull --ff-only'
    }
  }
  return @{ Deny = $deny; Warn = $warn }
}

if ($MyInvocation.InvocationName -ne '.') {
  $raw = ''
  try { $raw = [Console]::In.ReadToEnd() } catch { Exit-Allow }
  if ([string]::IsNullOrWhiteSpace($raw)) { Exit-Allow }
  $in = $null
  try { $in = $raw | ConvertFrom-Json } catch { Exit-Allow }
  $tool = [string]$in.tool_name
  $shellTools = @('Bash', 'PowerShell', 'Shell')
  if ($shellTools -notcontains $tool) { Exit-Allow }
  $cmd = [string]$in.tool_input.command
  if ($cmd -notmatch '(?i)\bgit\b') { Exit-Allow }
  $branch = Get-CurrentBranch ([string]$in.cwd)
  $r = Find-GitSafetyIssue -Command $cmd -Branch $branch
  if ($r.Deny) {
    Write-Deny "Blocked by git-safety-guard: $($r.Deny). Only the owner can run this, outside the agent. Rules: CONTRIBUTING.md (branch -> PR -> owner's yes; no --no-verify; no force-push)."
  }
  if ($r.Warn) { Write-Warn "git-safety-guard warning: $($r.Warn)." }
  Exit-Allow
}
