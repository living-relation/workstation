#Requires -Version 5.1
# Opens Claude Code for the personal or work account on this PC. No Startup item, no Run key, no scheduled task.
# Personal sets CLAUDE_CONFIG_DIR to $HOME\.claude-personal. Work clears it.
# Windows Terminal (wt.exe) when it is installed; otherwise PowerShell. -Wsl uses the default (or first) distro.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('personal', 'work')]
    [string]$Account,
    [switch]$Wsl,
    [switch]$WhatIf
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'claude-launch-lib.ps1')
if ($env:OS -ne 'Windows_NT') {
    Write-Host 'Claude Code shortcuts run on Windows. Nothing was started.'
    exit 0
}
$packageDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$root = Get-WorkstationProjectsRoot -PackageDir $packageDir
$distros = @()
if ($Wsl) { $distros = Get-WslDistroNames }
$plan = Get-ClaudeLaunchPlan -Account $Account -Wsl:$Wsl -ProjectsRoot $root -WslDistros $distros
if (-not $plan.Ok) {
    Write-Host $plan.Message
    if ($plan.Message -match 'No WSL distro') { exit 0 }
    exit 1
}
if ($WhatIf) {
    Write-Host ("WOULD open {0}" -f $plan.Title)
    Write-Host ("projects root: {0}" -f $plan.ProjectsRoot)
    if ($plan.Wsl) { Write-Host ("wsl distro: {0}  cd: {1}" -f $plan.Distro, $plan.WslPath) }
    Write-Host $plan.ShellCommand
    if (Find-WindowsTerminal) { Write-Host (Format-ClaudeWindowsTerminalArgs $plan) }
    else { Write-Host 'Windows Terminal (wt.exe) was not found. Would open PowerShell instead.' }
    exit 0
}
if ($Account -eq 'personal') { $env:CLAUDE_CONFIG_DIR = Join-Path $HOME '.claude-personal' }
else { Remove-Item Env:CLAUDE_CONFIG_DIR -ErrorAction SilentlyContinue }
$wt = Find-WindowsTerminal
if ($wt) {
    Start-Process -FilePath $wt -ArgumentList (Format-ClaudeWindowsTerminalArgs $plan)
    exit 0
}
if ($plan.Wsl) {
    Write-Host 'Windows Terminal (wt.exe) was not found. Opening WSL instead.'
    $wsl = $null
    foreach ($n in @('wsl.exe', 'wsl')) {
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c -and $c.Source) { $wsl = $c.Source; break }
    }
    if (-not $wsl) {
        Write-Host 'wsl.exe was not found. Claude Code was not started.'
        exit 0
    }
    # Single-quoted -f so $HOME in the bash command is not expanded before WSL.
    $bash = ([string]$plan.ShellCommand) -replace '"', '\"'
    $arg = '-d "{0}" --cd "{1}" -- bash -lc "{2}"' -f $plan.Distro, $plan.WslPath, $bash
    Start-Process -FilePath $wsl -ArgumentList $arg
    exit 0
}
Write-Host 'Windows Terminal (wt.exe) was not found. Opening PowerShell instead.'
$psExe = $null
if ($env:SystemRoot) { $psExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }
if (-not $psExe -or -not (Test-Path -LiteralPath $psExe)) {
    $self = Get-Process -Id $PID -ErrorAction SilentlyContinue
    if ($self -and $self.Path) { $psExe = $self.Path }
}
if (-not $psExe) {
    Write-Host 'powershell.exe was not found. Claude Code was not started.'
    exit 1
}
Start-Process -FilePath $psExe -WorkingDirectory $plan.ProjectsRoot -ArgumentList ('-NoExit -Command "{0}"' -f $plan.ShellCommand)
exit 0
