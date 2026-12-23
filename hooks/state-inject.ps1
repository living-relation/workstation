# SessionStart hook. Prints the project's live state from the repo so the agent starts from it:
# STATE.md on a trunk branch (main, master, trunk) or a detached HEAD, else STATE-<branch-slug>.md.
# When the branch file does not exist yet, prints STATE.md with a note. Then one line asks the agent to
# confirm goal, Last_Verified_SHA and next step in 3 lines.
# Silent exit 0 when: not a git repo, no state tools or Python, no STATE.md at the worktree root
# (repo not migrated yet), or no STATE file. Never writes anything. An unexpected error is a loud
# fail (exit 0): Claude Code gets systemMessage plus additionalContext; Cursor sessionStart puts the
# same instruction in additional_context. The agent opens with "WORKSTATION RULES NOT LOADED: <reason>".
# Tests set WORKSTATION_INJECT_FAIL to force that path.
# Claude Code (SessionStart): plain text on stdout. Cursor (sessionStart): one {"additional_context": ...} line.
. (Join-Path $PSScriptRoot 'state-common.ps1')

function Format-StateInjection {
  param([string]$Path, [string]$Text, [string]$Note, [string]$ModeLine)
  $lines = New-Object 'System.Collections.Generic.List[string]'
  [void]$lines.Add("state-inject: live state from $Path")
  if ($Note) { [void]$lines.Add($Note) }
  [void]$lines.Add('```')
  [void]$lines.Add($Text.TrimEnd())
  [void]$lines.Add('```')
  [void]$lines.Add('Before any other work, confirm in 3 lines: (1) the goal, (2) Last_Verified_SHA, (3) the next step, all from this STATE file. Ask only if it is missing or wrong.')
  if ($ModeLine) { [void]$lines.Add($ModeLine) }
  return ($lines -join [Environment]::NewLine)
}

if ($MyInvocation.InvocationName -ne '.') {
  $ErrorActionPreference = 'SilentlyContinue'
  $hookIn = $null
  try {
    try {
      $utf8 = New-Object System.Text.UTF8Encoding $false
      [Console]::OutputEncoding = $utf8
    } catch { }
    $hookIn = Read-StateHookInput
    if ($env:WORKSTATION_INJECT_FAIL) { throw $env:WORKSTATION_INJECT_FAIL }
    $cwd = Get-StateHookCwd $hookIn
    if (-not $cwd) { exit 0 }
    # The live branch mode (D-2026-12-22-live-branch-mode): the trunk is fetched first (at most every 10 minutes),
    # so a mode the owner saved on the trunk after this branch started wins over the branch's older copy. A folder
    # that holds several set-up clones (a cloud or project session's start folder) gets one line per repo.
    $modeText = $null
    $rawModes = Invoke-StateTool 'state_paths.py' @('--modes', '--fetch', '--repo', $cwd, '--json')
    if ($rawModes -and $rawModes.Out) {
      try { $modeText = [string](($rawModes.Out | Out-String) | ConvertFrom-Json).text } catch { $modeText = $null }
    }
    $info = Get-StatePathInfo $cwd
    if (-not $info) {
      # A plain folder with no git (branch mode no-git), or a folder holding set-up clones, still gets its mode text.
      if ($modeText) {
        $only = "state-inject: $modeText"
        if (Test-CursorHook $hookIn) {
          [Console]::Out.WriteLine((@{ additional_context = $only } | ConvertTo-Json -Compress))
        } else {
          [Console]::Out.WriteLine($only)
        }
      }
      exit 0
    }
    # The repo's branch mode rides along with the state (D-2026-12-18-mode-footer).
    $modeLine = $null
    if ($info.state_ready -or $info.has_profile) {
      $modeLine = if ($modeText) { $modeText } else { [string]$info.mode_line }
    }
    $emitOnly = {
      param($HookIn, $Line)
      if (-not $Line) { exit 0 }
      $only = "state-inject: $Line"
      if (Test-CursorHook $HookIn) {
        [Console]::Out.WriteLine((@{ additional_context = $only } | ConvertTo-Json -Compress))
      } else {
        [Console]::Out.WriteLine($only)
      }
      exit 0
    }
    if (-not $info.state_ready -or -not $info.state_file) { & $emitOnly $hookIn $modeLine }
    $target = [string]$info.state_file
    $note = $null
    if (-not (Test-Path -LiteralPath $target -PathType Leaf)) {
      $root = Join-Path $info.state_dir 'STATE.md'
      if ($target -ieq $root -or -not (Test-Path -LiteralPath $root -PathType Leaf)) { & $emitOnly $hookIn $modeLine }
      $note = "No $(Split-Path $target -Leaf) for branch '$($info.branch)' yet; showing the root STATE.md. Create the branch file with: state_manager.py new-branch"
      $target = $root
    }
    $text = [IO.File]::ReadAllText($target)
    if ([string]::IsNullOrWhiteSpace($text)) { & $emitOnly $hookIn $modeLine }
    $injection = Format-StateInjection -Path $target -Text $text -Note $note -ModeLine $modeLine
    if (Test-CursorHook $hookIn) {
      [Console]::Out.WriteLine((@{ additional_context = $injection } | ConvertTo-Json -Compress))
    } else {
      [Console]::Out.WriteLine($injection)
    }
    exit 0
  } catch {
    Write-RulesNotLoaded -HookInput $hookIn -Reason $_.Exception.Message -EventName 'SessionStart'
    exit 0
  }
}
