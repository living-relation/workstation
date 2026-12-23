#Requires -Version 5.1
<#
.SYNOPSIS
  Open the claude.ai Plugins page and copy workstation-core for Cursor.
.DESCRIPTION
  Manual only. Double-click install-plugins.cmd, or run this file.
  A script cannot turn the plugin on at claude.ai. A real run opens the page
  and prints the clicks. It also copies this repo to
  ~\.cursor\plugins\local\workstation-core.
  It does not copy skills into ~\.claude\skills.
  It does not create a scheduled task, a sign-in item, or a Run key.
  Turn Sync automatically on. Nothing runs in the background.
  -WhatIf prints the clicks and changes nothing.
  -UserHome is for tests: the Cursor copy goes under that folder, and the
  browser is not opened.
.PARAMETER Catalog
  GitHub owner/repo pasted into Add marketplace. Default: living-relation/workstation.
.PARAMETER UserHome
  Testing only. Cursor copy destination root. Also skips the browser.
.PARAMETER NoCursor
  Make no Cursor copy (install.ps1 passes it when the "cursor" part is not chosen).
.PARAMETER NoBrowser
  Do not open the Plugins page (install.ps1 passes it when the plugin is already on claude.ai).
.PARAMETER NoPrompt
  Nobody at the window (install.ps1 -Unattended): make the Cursor copy, but open no page or editor, leave the
  clipboard alone and wait for nothing. The Cursor User Rules marker stays as it is, so the next run by a person asks.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
  [string]$Catalog = 'living-relation/workstation',
  [string]$UserHome,
  [switch]$NoCursor,
  [switch]$NoBrowser,
  [switch]$NoPrompt
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'workstation\cursor-copy-lib.ps1')
if ($Catalog -notmatch '^[A-Za-z0-9_./:@\\-]+$') {
  Write-Host "Catalog source has unexpected characters: $Catalog"
  exit 1
}

$Page = 'https://claude.ai/customize/plugins'
$dry = [bool]$WhatIfPreference
$copyHome = $UserHome
if (-not $copyHome) {
  $copyHome = $env:USERPROFILE
  if (-not $copyHome) { $copyHome = $HOME }
}

Write-Output "Catalog to paste: $Catalog"
Write-Output 'Catalog name: workstation-plugins'
Write-Output "Plugin page: $Page"
Write-Output '1. Sign in to the claude.ai account you use for chat.'
Write-Output '2. Open Customize in the left sidebar.'
Write-Output '3. Open Plugins.'
Write-Output '4. Click Add, then Add marketplace.'
Write-Output '5. Choose Add from a repository.'
Write-Output "6. Paste $Catalog."
Write-Output '7. Turn Sync automatically on.'
Write-Output '8. Confirm the add.'
Write-Output '9. Turn on workstation-core.'
Write-Output 'That covers chat signed in to this account.'
Write-Output 'That also covers every Claude Code session signed in to this account (claude.ai sync is the only plugin channel). No command-line install is needed. See INSTALL.md (Claude Code section).'
Write-Output 'Updates later: updates arrive automatically after merges to main. Check for updates in the catalog forces it sooner.'

$dest = Join-Path $copyHome '.cursor\plugins\local\workstation-core'
$src = $PSScriptRoot
if (-not $src) { $src = Split-Path -Parent $MyInvocation.MyCommand.Path }
$fullDest = [IO.Path]::GetFullPath($dest)
$fullSrc = [IO.Path]::GetFullPath($src)
if ($fullDest.TrimEnd('\','/').StartsWith($fullSrc.TrimEnd('\','/'), [StringComparison]::OrdinalIgnoreCase)) {
  Write-Host 'Refusing to copy the plugin into its own folder.'
  exit 1
}
Write-Output "Cursor copy: $fullDest"

if ($dry) {
  Write-Output 'WhatIf: browser was not opened. Nothing was copied. Cursor User Rules paste skipped. Nothing was scheduled.'
  exit 0
}
if ($NoCursor) {
  Write-Output 'Cursor copy skipped (not chosen). Cursor User Rules paste skipped.'
  if (-not $NoBrowser -and -not $NoPrompt -and -not $UserHome -and $env:OS -eq 'Windows_NT') { try { Start-Process $Page; Write-Output "Opened $Page" } catch { Write-Output "Open this page yourself: $Page" } }
  exit 0
}

# Wipe the destination first so renamed/removed skills (and other leftovers) cannot linger.
# Skip names come from cursor-copy-lib.ps1 (the health check uses that same list).
if (Test-Path -LiteralPath $fullDest) {
  Remove-Item -LiteralPath $fullDest -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $fullDest | Out-Null
Get-WsCursorCopyTopLevel -Root $fullSrc | ForEach-Object {
  # Copy into the empty destination folder (not into Join-Path $fullDest $_.Name),
  # so a re-run never nests hooks\hooks or skills\skills.
  Copy-Item -LiteralPath $_.FullName -Destination $fullDest -Recurse -Force
}
Remove-WsCursorCopyNested -Dest $fullDest
Write-Output "Copied workstation-core to $fullDest. Fully quit and reopen Cursor."

# Cursor User Rules live in the account cloud (not a disk file). Prompt once when the source changes.
$userRulesSrc = Join-Path $fullSrc 'instructions\cursor-user-rules.md'
$markerDir = Join-Path $copyHome 'AppData\Local\Workstation'
if ($env:LOCALAPPDATA -and -not $UserHome) { $markerDir = Join-Path $env:LOCALAPPDATA 'Workstation' }
$markerPath = Join-Path $markerDir 'cursor-user-rules.sha256'
function Get-UserRulesHash([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path)) { return '' }
  return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}
$wantHash = Get-UserRulesHash $userRulesSrc
$haveHash = ''
if (Test-Path -LiteralPath $markerPath) {
  $haveHash = ((Get-Content -LiteralPath $markerPath -Raw -ErrorAction SilentlyContinue) + '').Trim().ToLowerInvariant()
}

if ($UserHome) {
  Write-Output 'browser was not opened (test home). Cursor User Rules paste skipped (test home). Nothing was scheduled.'
  exit 0
}

if ($NoPrompt) {
  if ($wantHash -and $wantHash -ne $haveHash) { Write-Output 'Cursor User Rules text changed: not opened now (nobody at the window). The session-start paste notice names it.' }
  Write-Output 'Unattended: no page, editor or prompt opened. Nothing was scheduled.'
  exit 0
}

$opened = $false
if ($NoBrowser) { Write-Output 'Plugins page not opened: the plugin is already on claude.ai.' }
else { try {
  if ($env:OS -eq 'Windows_NT') {
    Start-Process $Page
    $opened = $true
  } else {
    $xdg = Get-Command xdg-open -ErrorAction SilentlyContinue
    if ($xdg) {
      & $xdg.Source $Page
      if ($LASTEXITCODE -eq 0) { $opened = $true }
    }
  }
} catch {
  $opened = $false
}
if ($opened) { Write-Output "Opened $Page" }
else { Write-Output "Could not open a browser. Open this page yourself: $Page" } }

Write-Output 'Cursor User Rules: paste instructions\cursor-user-rules.md into Cursor > Settings > Rules > User Rules (account cloud; a script cannot write it).'
if (-not $wantHash) {
  Write-Output "WARN missing $userRulesSrc"
} elseif ($wantHash -eq $haveHash) {
  Write-Output 'Cursor User Rules marker matches this clone; paste skipped.'
} else {
  Write-Output "Open and paste: $userRulesSrc"
  try {
    if (Get-Command Set-Clipboard -ErrorAction SilentlyContinue) {
      Set-Clipboard -Value ([IO.File]::ReadAllText($userRulesSrc))
      Write-Output 'Copied to the clipboard.'
    }
  } catch { }
  $subl = 'C:\Program Files\Sublime Text\subl.exe'
  if (Test-Path -LiteralPath $subl) { Start-Process -FilePath $subl -ArgumentList $userRulesSrc }
  elseif (Get-Command notepad -ErrorAction SilentlyContinue) { Start-Process notepad -ArgumentList $userRulesSrc }
  Read-Host 'Press Enter after pasting into Cursor > Settings > Rules > User Rules' | Out-Null
  New-Item -ItemType Directory -Force -Path $markerDir | Out-Null
  Set-Content -LiteralPath $markerPath -Value $wantHash -Encoding ascii -NoNewline
  Write-Output "Wrote marker $markerPath"
}

Write-Output 'Nothing was scheduled.'
exit 0
