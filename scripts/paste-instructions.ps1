#Requires -Version 5.1
<#
.SYNOPSIS
  Copy each instruction file to the clipboard, open it, and ask whether it was pasted.
.DESCRIPTION
  install.ps1 runs this at the end. -Quiet skips it. One app and section at a time.
  Sublime Text is C:\Program Files\Sublime Text\subl.exe. Notepad is the fallback.

  Paste prompt (D-2026-12-17-paste-prompt): after each text, "Pasted? Enter = yes, s = skip". A yes records the
  text's fingerprint from PASTE-ID.json and today's date in %LOCALAPPDATA%\Workstation\paste-ack.json, so the
  SessionStart markers check can say which texts changed since they were last pasted.
    -Only <names>   open just these texts (file names, e.g. cursor-user-rules.md)
    -Ack <names>    record these texts as pasted without opening them (already done on another PC or account)
    -Snooze         put the paste reminder off for 24 hours; opens nothing

  Tests and CI must set WORKSTATION_PASTE_HOOK_DIR. When that directory is set,
  clipboard text is written to clipboard-N.txt and the editor path to editor.log;
  Set-Clipboard, clip.exe, pbcopy, xclip, Start-Process, subl.exe, and notepad
  are never called. Under CI or pytest, a missing hook directory is a hard
  refusal (exit 1) so a real clipboard or editor cannot be touched. Optional
  WORKSTATION_PASTE_SIDE_EFFECT_LOG records any real clipboard or editor call. With the hook directory set,
  paste-ack.json is written there too, never to the real %LOCALAPPDATA%.
#>
[CmdletBinding()]
param(
  [switch]$Quiet,
  [switch]$WhatIf,
  [string]$PackageRoot,
  [string[]]$Only,
  [string[]]$Ack,
  [switch]$Snooze
)

$ErrorActionPreference = 'Stop'
if ($Quiet) {
  Write-Output 'Paste helper skipped (-Quiet).'
  exit 0
}
if (-not $PackageRoot) {
  $PackageRoot = Split-Path -Parent $PSScriptRoot
}

$sections = @(
  @{
    File = 'instructions\instructions-for-claude.md'
    Where = 'Claude (claude.ai or desktop) > Settings > Your Claude > Instructions (each account: personal and work)'
  },
  @{
    File = 'instructions\claude-project-instructions.md'
    Where = 'A Claude Project > Settings > General > Project instructions (each project)'
  },
  @{
    File = 'instructions\claude-project-memory.md'
    Where = 'A Claude Project > Settings > Memory > Initial goal (each project; fill in the <> parts)'
  },
  @{
    File = 'instructions\claude-code-user-claude-md.md'
    Where = 'Claude desktop > Settings > Code > Personal instructions (each PC; it is the file ~/.claude/CLAUDE.md)'
  },
  @{
    File = 'instructions\claude-cloud-environment-setup-script.sh'
    Where = 'Claude Code cloud environment > Setup script (your own environment)'
  },
  @{
    File = 'instructions\cursor-user-rules.md'
    Where = 'Cursor Settings > Rules > User Rules'
  }
)

# Names may come as one comma-joined string (powershell -File) or as an array.
function Split-Names([string[]]$Names) {
  return @($Names | ForEach-Object { "$_" -split ',' } | ForEach-Object { (Split-Path -Leaf $_.Trim()) } | Where-Object { $_ })
}

# Sealed runs (tests, CI) keep the record in the hook folder, never in the real %LOCALAPPDATA%.
function Get-AckPath {
  if (-not [string]::IsNullOrWhiteSpace($env:WORKSTATION_PASTE_HOOK_DIR)) { return (Join-Path $env:WORKSTATION_PASTE_HOOK_DIR 'paste-ack.json') }
  if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { return $null }
  return (Join-Path (Join-Path $env:LOCALAPPDATA 'Workstation') 'paste-ack.json')
}

function Read-PasteAck {
  $o = [ordered]@{ texts = [ordered]@{}; snooze_until = $null }
  $path = Get-AckPath
  if ($path -and (Test-Path -LiteralPath $path)) {
    try {
      $j = [IO.File]::ReadAllText($path) | ConvertFrom-Json
      if ($j.texts) { foreach ($p in $j.texts.PSObject.Properties) { $o.texts[$p.Name] = [ordered]@{ id = "$($p.Value.id)"; date = "$($p.Value.date)" } } }
      # PowerShell 7 turns ISO date strings into DateTime: write them back in the same ISO form.
      $sz = $j.snooze_until
      if ($sz -is [datetime]) { $o.snooze_until = $sz.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ') }
      elseif ($sz) { $o.snooze_until = "$sz" }
    } catch { }
  }
  return $o
}

function Write-PasteAck($Data) {
  $path = Get-AckPath
  if (-not $path) { Write-Output 'No LOCALAPPDATA here: paste confirmation not recorded.'; return }
  if (Test-PasteMustRefuseRealTools) { Write-Output 'CI or pytest without WORKSTATION_PASTE_HOOK_DIR: paste confirmation not recorded.'; return }
  $dir = Split-Path -Parent $path
  if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
  [IO.File]::WriteAllText($path, ((ConvertTo-Json -InputObject $Data -Depth 5) + "`r`n"), (New-Object Text.UTF8Encoding $false))
}

function Get-PasteIds {
  $file = Join-Path $PackageRoot 'PASTE-ID.json'
  $ids = @{}
  if (Test-Path -LiteralPath $file) {
    try { foreach ($p in ([IO.File]::ReadAllText($file) | ConvertFrom-Json).PSObject.Properties) { $ids[$p.Name] = "$($p.Value)" } } catch { }
  }
  return $ids
}

# Record that the owner pasted these texts: the fingerprint each was pasted at, and today's date.
function Save-PasteConfirmed([string[]]$Names) {
  $ids = Get-PasteIds
  if (-not $ids.Count) { Write-Output 'WARN PASTE-ID.json not found in the package: paste confirmation not recorded.'; return }
  $data = Read-PasteAck
  foreach ($n in $Names) {
    if (-not $ids.ContainsKey($n)) { Write-Output "WARN not a paste text: $n"; continue }
    $data.texts[$n] = [ordered]@{ id = $ids[$n]; date = (Get-Date -Format 'yyyy-MM-dd') }
    Write-Output "Recorded as pasted: $n"
  }
  Write-PasteAck $data
}

function Test-PasteSealed {
  return -not [string]::IsNullOrWhiteSpace($env:WORKSTATION_PASTE_HOOK_DIR)
}

function Test-PasteMustRefuseRealTools {
  if (Test-PasteSealed) { return $false }
  $ci = "$env:CI"
  if ($ci -eq 'true' -or $ci -eq 'True' -or $ci -eq '1') { return $true }
  if (-not [string]::IsNullOrWhiteSpace($env:PYTEST_CURRENT_TEST)) { return $true }
  return $false
}

function Write-SideEffectLog([string]$What) {
  $log = $env:WORKSTATION_PASTE_SIDE_EFFECT_LOG
  if ([string]::IsNullOrWhiteSpace($log)) { return }
  $dir = Split-Path -Parent $log
  if ($dir -and -not (Test-Path -LiteralPath $dir)) {
    New-Item -ItemType Directory -Path $dir | Out-Null
  }
  [IO.File]::AppendAllText($log, $What + [Environment]::NewLine)
}

function Get-HookDir {
  $hook = $env:WORKSTATION_PASTE_HOOK_DIR
  if ([string]::IsNullOrWhiteSpace($hook)) { return $null }
  if (-not (Test-Path -LiteralPath $hook)) {
    New-Item -ItemType Directory -Path $hook | Out-Null
  }
  return $hook
}

function Write-RefuseAndExit {
  Write-Output 'Refusing to write the clipboard or open an editor in CI or pytest without WORKSTATION_PASTE_HOOK_DIR.'
  exit 1
}

function Copy-InstructionText([string]$Text) {
  $hook = Get-HookDir
  if ($hook) {
    $n = 1
    while (Test-Path -LiteralPath (Join-Path $hook "clipboard-$n.txt")) { $n++ }
    [IO.File]::WriteAllText((Join-Path $hook "clipboard-$n.txt"), $Text)
    Write-Output 'Copied to the clipboard.'
    Write-Output 'Clipboard write was sealed (no real clipboard).'
    return
  }
  if (Test-PasteMustRefuseRealTools) { Write-RefuseAndExit }
  try {
    if (Get-Command Set-Clipboard -ErrorAction SilentlyContinue) {
      Write-SideEffectLog 'Set-Clipboard'
      Set-Clipboard -Value $Text
      Write-Output 'Copied to the clipboard.'
      return
    }
  } catch { }
  Write-Output 'Could not copy to the clipboard. Copy the open file yourself.'
}

function Open-InstructionFile([string]$Path) {
  $hook = Get-HookDir
  if ($hook) {
    [IO.File]::AppendAllText((Join-Path $hook 'editor.log'), $Path + [Environment]::NewLine)
    Write-Output "Opened in sealed editor: $Path"
    return
  }
  if (Test-PasteMustRefuseRealTools) { Write-RefuseAndExit }
  $subl = 'C:\Program Files\Sublime Text\subl.exe'
  if (Test-Path -LiteralPath $subl) {
    Write-SideEffectLog "Start-Process $subl"
    Start-Process -FilePath $subl -ArgumentList $Path
    Write-Output "Opened in Sublime Text: $Path"
    return
  }
  $notepad = Get-Command notepad -ErrorAction SilentlyContinue
  if ($notepad) {
    Write-SideEffectLog "Start-Process $($notepad.Source)"
    Start-Process -FilePath $notepad.Source -ArgumentList $Path
    Write-Output "Opened in notepad: $Path"
    return
  }
  Write-Output "Sublime Text and notepad were not found. Open this file yourself: $Path"
}

$known = @($sections | ForEach-Object { Split-Path -Leaf $_.File })
if ($Snooze) {
  $data = Read-PasteAck
  $data.snooze_until = (Get-Date).ToUniversalTime().AddHours(24).ToString('yyyy-MM-ddTHH:mm:ssZ')
  Write-PasteAck $data
  Write-Output "Paste reminder snoozed until $($data.snooze_until) (UTC)."
  exit 0
}
if ($Ack) {
  $names = Split-Names $Ack
  $bad = @($names | Where-Object { $known -notcontains $_ })
  foreach ($b in $bad) { Write-Output "WARN not a paste text: $b (known: $($known -join ', '))" }
  $good = @($names | Where-Object { $known -contains $_ })
  if ($good.Count -and -not $WhatIf) { Save-PasteConfirmed $good }
  elseif ($good.Count) { Write-Output ("Would record as pasted: " + ($good -join ', ')) }
  exit 0
}
$pick = $sections
if ($Only) {
  $names = Split-Names $Only
  foreach ($b in @($names | Where-Object { $known -notcontains $_ })) { Write-Output "WARN not a paste text: $b (known: $($known -join ', '))" }
  $pick = @($sections | Where-Object { $names -contains (Split-Path -Leaf $_.File) })
}

foreach ($section in $pick) {
  $path = Join-Path $PackageRoot $section.File
  Write-Output ''
  Write-Output ("Paste into: " + $section.Where)
  Write-Output "File: $path"
  if ($WhatIf) {
    Write-Output 'Would copy the file to the clipboard, open it, and ask whether it was pasted.'
    continue
  }
  if (-not (Test-Path -LiteralPath $path)) {
    Write-Output "WARN missing file: $path"
    continue
  }
  $text = [IO.File]::ReadAllText($path)
  Copy-InstructionText $text
  Open-InstructionFile $path
  # Only a person's Enter counts as a yes: no input at all (an agent's shell, -NonInteractive) records nothing.
  $answer = $null
  try { $answer = Read-Host 'Pasted? Enter = yes, s = skip' } catch { $answer = $null }
  if ($null -eq $answer) { Write-Output 'No answer: not recorded as pasted.' }
  elseif ("$answer".Trim() -match '^(s|skip|n|no)$') { Write-Output 'Skipped: not recorded as pasted.' }
  else { Save-PasteConfirmed @(Split-Path -Leaf $section.File) }
}

# Setup checklist: one copy, in instructions/README.md between the setup-checklist markers.
$readme = Join-Path $PackageRoot 'instructions\README.md'
if (Test-Path -LiteralPath $readme) {
  $m = [regex]::Match([IO.File]::ReadAllText($readme), '(?s)<!-- setup-checklist -->\s*(.*?)\s*<!-- /setup-checklist -->')
  if ($m.Success) {
    Write-Output ''
    Write-Output 'Setup checklist (each place, once):'
    $m.Groups[1].Value -split "\r?\n" | ForEach-Object { Write-Output $_ }
  }
}
exit 0
