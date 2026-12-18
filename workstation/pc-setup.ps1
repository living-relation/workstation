#Requires -Version 5.1
<#
.SYNOPSIS
  Workstation PC setup with no clone (D-2026-12-18-no-clone-setup): finds the newest workstation-core on this PC and
  runs its install.ps1.
.DESCRIPTION
  The "Workstation setup" shortcut runs this file. It looks for the package in this order and runs install.ps1 from
  the first one found, passing every parameter on:
    1. the claude.ai synced copy of workstation-core in a Claude config folder (~\.claude, ~\.claude-*), newest first;
    2. a command-line (catalog) copy of workstation-core, newest first;
    3. a fresh download of the main branch from GitHub (public repo, no sign-in), into a temp folder that is deleted
       afterwards;
    4. the package home itself (%LOCALAPPDATA%\Workstation\package), when offline.
  install.ps1 copies the package into the package home and runs from there, so the shortcuts never point at a folder
  that changes with each plugin version. Every part stays optional: install.ps1 shows a menu when started here.

  First run on a new PC, before any shortcut exists: ask Claude "set up this PC" (skill workstation-core:pc-setup),
  or run the one line in INSTALL.md, which downloads this file and runs it.
.PARAMETER WhatIf
  Dry run: install.ps1 -WhatIf (changes nothing).
.PARAMETER Pieces
  Passed to install.ps1 (memory, shortcuts, cursor, cleanup, paste, or all).
.PARAMETER Skip
  Passed to install.ps1.
.PARAMETER UsePackageHome
  Passed to install.ps1: move a PC that runs from a clone to the package home.
.PARAMETER Download
  Skip the copies on this PC and use a fresh download of main.
.PARAMETER Where
  Only print which copy would be used, and exit.
#>
[CmdletBinding()]
param(
  [switch]$WhatIf,
  [string[]]$Pieces,
  [string[]]$Skip,
  [switch]$UsePackageHome,
  [switch]$Download,
  [switch]$Where
)

$ErrorActionPreference = 'Stop'
$Plugin = 'workstation-core'
$ZipUrl = 'https://github.com/living-relation/workstation/archive/refs/heads/main.zip'
$userHome = $env:USERPROFILE; if (-not $userHome) { $userHome = $HOME }
$local = $env:LOCALAPPDATA; if (-not $local) { $local = Join-Path $userHome 'AppData\Local' }
$pkgHome = Join-Path $local 'Workstation\package'

function Read-Json([string]$Path) {
  try { if (Test-Path -LiteralPath $Path) { return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json) } } catch { }
  return $null
}
function Test-Package([string]$Dir) {
  return ($Dir -and (Test-Path -LiteralPath (Join-Path $Dir 'install.ps1')) -and (Test-Path -LiteralPath (Join-Path $Dir 'toolkit.psd1')))
}

function Find-PluginCopy {
  $configs = @()
  if ($env:CLAUDE_CONFIG_DIR) { $configs += $env:CLAUDE_CONFIG_DIR }
  $configs += (Join-Path $userHome '.claude')
  $configs += @(Get-ChildItem -LiteralPath $userHome -Directory -Force -Filter '.claude-*' -ErrorAction SilentlyContinue | ForEach-Object FullName)
  $synced = @(); $cached = @()
  foreach ($cfg in $configs) {
    foreach ($acc in @(Get-ChildItem -LiteralPath (Join-Path $cfg 'plugins\synced') -Directory -ErrorAction SilentlyContinue)) {
      $man = Read-Json (Join-Path $acc.FullName 'manifest.json')
      foreach ($e in @($man.plugins | Where-Object { $_ -and $_.name -eq $Plugin })) {
        $dir = Join-Path $acc.FullName $Plugin
        if ($e.generation -and [int]$e.generation -gt 1) { $dir = Join-Path $acc.FullName ("$Plugin~g$($e.generation)") }
        if (Test-Package $dir) { $synced += [pscustomobject]@{ At = [string]$e.updatedAt; Dir = $dir; Kind = 'claude.ai synced copy' } }
      }
    }
    $inst = Read-Json (Join-Path $cfg 'plugins\installed_plugins.json')
    if ($inst -and $inst.plugins) {
      foreach ($p in @($inst.plugins.PSObject.Properties | Where-Object { $_.Name -like "$Plugin@*" })) {
        foreach ($r in @($p.Value | Where-Object { $_ -and (-not $_.scope -or $_.scope -eq 'user') -and $_.installPath })) {
          if (Test-Package ([string]$r.installPath)) { $cached += [pscustomobject]@{ At = [string]$r.lastUpdated; Dir = [string]$r.installPath; Kind = 'command-line copy' } }
        }
      }
    }
  }
  if ($synced.Count) { return ($synced | Sort-Object At | Select-Object -Last 1) }
  if ($cached.Count) { return ($cached | Sort-Object At | Select-Object -Last 1) }
  return $null
}

$fwd = @{}
if ($WhatIf) { $fwd.WhatIf = $true }
if ($Pieces) { $fwd.Pieces = $Pieces }
if ($Skip) { $fwd.Skip = $Skip }
if ($UsePackageHome) { $fwd.UsePackageHome = $true }

$src = $null
if (-not $Download) { $src = Find-PluginCopy }
$tmp = $null
try {
  if (-not $src) {
    if ($Where) { Write-Output "would download $ZipUrl"; exit 0 }
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ('ws-setup-' + [guid]::NewGuid().ToString('N'))
    try {
      New-Item -ItemType Directory -Path $tmp -Force | Out-Null
      Write-Host "No workstation-core copy found on this PC. Downloading the newest from GitHub ..." -ForegroundColor White
      [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
      Invoke-WebRequest -Uri $ZipUrl -OutFile (Join-Path $tmp 'ws.zip') -UseBasicParsing
      Expand-Archive -LiteralPath (Join-Path $tmp 'ws.zip') -DestinationPath $tmp -Force
      $dir = @(Get-ChildItem -LiteralPath $tmp -Directory | Where-Object { Test-Package $_.FullName }) | Select-Object -First 1
      if ($dir) { $src = [pscustomobject]@{ At = ''; Dir = $dir.FullName; Kind = 'fresh download of main' } }
    } catch { Write-Host "Download failed: $($_.Exception.Message)" -ForegroundColor Yellow }
    if (-not $src -and (Test-Package $pkgHome)) { $src = [pscustomobject]@{ At = ''; Dir = $pkgHome; Kind = 'package home (offline: same version as last time)' } }
  }
  if (-not $src) { Write-Host 'No workstation-core copy found and the download failed. Add workstation-core on claude.ai, start Claude Code once, then try again.' -ForegroundColor Red; exit 1 }
  Write-Host "Using the $($src.Kind): $($src.Dir)" -ForegroundColor White
  if ($Where) { exit 0 }
  & (Join-Path $src.Dir 'install.ps1') @fwd
  $code = $LASTEXITCODE
} finally {
  if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue }
}
if (-not $WhatIf -and [Environment]::UserInteractive -and -not $env:CI) { try { if (-not [Console]::IsInputRedirected) { [void](Read-Host 'Press Enter to close') } } catch { } }
exit $code
