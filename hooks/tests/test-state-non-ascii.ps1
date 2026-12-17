# SessionStart hooks on Windows PowerShell 5.1: non-ASCII paths in the payload and in workstation.json
# (both UTF-8 without BOM) must survive. Temp folders only.
. (Join-Path $PSScriptRoot 'state-test-support.ps1')
# Code-page decoding only happens on Windows.
if ($env:OS -ne 'Windows_NT') { 'SKIP non-ASCII start hooks (Windows only)'; Complete-StateTest }
$t = New-TestRoot 'non-ascii'
try {
  # built from code points so this file stays ASCII for PowerShell 5.1
  $name = 'Pr' + [char]0x00F6 + 'j ' + [char]0x2014 + ' x'
  $repo = New-TestRepo $t $name
  Write-TestFile (Join-Path $repo 'STATE.md') (Get-GoodState 'main' ('objective ' + $name) 0)
  $utf8 = New-Object Text.UTF8Encoding $false
  $local = Join-Path $t 'local'
  Write-TestFile (Join-Path $local 'Workstation\workstation.json') ('{"projectsRoot":"D:\\' + $name + '"}')

  function Invoke-Utf8Hook([string]$Script, [string]$Json, [hashtable]$Env) {
    $psi = New-Object Diagnostics.ProcessStartInfo $script:HookShell, "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""
    $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true
    $psi.StandardOutputEncoding = $utf8
    foreach ($n in @('CURSOR_VERSION', 'CLAUDE_PLUGIN_ROOT', 'CURSOR_PLUGIN_ROOT', 'WORKSTATION_PROJECTS_ROOT')) { $psi.EnvironmentVariables.Remove($n) }
    foreach ($k in $Env.Keys) { $psi.EnvironmentVariables[[string]$k] = [string]$Env[$k] }
    $p = [Diagnostics.Process]::Start($psi)
    $bytes = $utf8.GetBytes($Json)
    $p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length); $p.StandardInput.Close()
    $out = $p.StandardOutput.ReadToEnd(); $p.WaitForExit()
    return $out
  }

  $payload = @{ hook_event_name = 'SessionStart'; cwd = $repo } | ConvertTo-Json -Compress
  $out = Invoke-Utf8Hook (Join-Path $script:HooksDir 'state-inject.ps1') $payload @{ WORKSTATION_STATE_TOOLS = $script:StateTools }
  Check 'state-inject prints STATE for a non-ASCII repo folder' ($out.Contains('objective ' + $name))
  Write-TestFile (Join-Path $repo 'CLAUDE.md') "x`n"
  $out = Invoke-Utf8Hook (Join-Path $script:HooksDir 'agents-md-only-warn.ps1') $payload @{ USERPROFILE = $t; HOME = $t }
  Check 'agents-md-only-warn lists a CLAUDE.md in a non-ASCII folder' ($out.Contains($name + '\CLAUDE.md') -or $out.Contains($name + '/CLAUDE.md'))
  $out = Invoke-Utf8Hook (Join-Path $script:HooksDir 'rules-inject.ps1') $payload @{ LOCALAPPDATA = $local; USERPROFILE = $t }
  Check 'rules-inject keeps a non-ASCII projects root' ($out.Contains('D:\' + $name))
} finally { Remove-TestRoot $t }
Complete-StateTest
