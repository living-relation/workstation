# Test: autoMemoryDirectory set straight to a custom store (a plain folder, no junction, no config)
# is accepted as the store: no "shared memory folder is missing" warning, and nothing is moved.
# Runs in a temp fake profile; touches nothing real. Usage: powershell -File <this>
$ErrorActionPreference = 'Stop'
$hook = Join-Path $PSScriptRoot '..\memory-link-guard.ps1'
$shell = if (Get-Command powershell -ErrorAction SilentlyContinue) { 'powershell' } else { 'pwsh' }
$fail = 0
function Check($what, $ok) { if ($ok) { "PASS $what" } else { "FAIL $what"; $script:fail++ } }
function Run($t, $payload) {
  $psi = New-Object Diagnostics.ProcessStartInfo $shell, "-NoProfile -ExecutionPolicy Bypass -File `"$hook`" -FromPlugin"
  $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
  $psi.EnvironmentVariables['USERPROFILE'] = $t
  $psi.EnvironmentVariables['HOME'] = $t
  foreach ($k in @('CLAUDE_CONFIG_DIR', 'CURSOR_VERSION', 'WORKSTATION_MEMORY_STORE')) { $psi.EnvironmentVariables.Remove($k) }
  $proc = [Diagnostics.Process]::Start($psi)
  $proc.StandardInput.Write(($payload | ConvertTo-Json -Compress -Depth 6)); $proc.StandardInput.Close()
  $out = $proc.StandardOutput.ReadToEnd(); $proc.WaitForExit()
  return $out
}

$t = Join-Path ([IO.Path]::GetTempPath()) ("mlg-custom-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
$custom = Join-Path $t 'MyStore'
New-Item -ItemType Directory -Force $custom, (Join-Path $t '.claude') | Out-Null
Set-Content (Join-Path $custom 'note.md') 'a note'
'{"autoMemoryDirectory": "' + ($custom -replace '\\', '/') + '"}' | Set-Content (Join-Path $t '.claude\settings.json') -Encoding ascii
try {
  $out = Run $t @{ hook_event_name = 'SessionStart'; cwd = $t }
  Check 'no missing-store warning' ($out -notmatch 'shared memory folder is missing')
  Check 'no not-linked warning' ($out -notmatch 'NOT linked')
  Check 'the note stays in the custom store' (Test-Path (Join-Path $custom 'note.md'))
  Check 'the custom store is still a plain folder' (-not (Get-Item -LiteralPath $custom -Force).LinkType)

  # A progress note written into the custom store is still flagged (the hook knows it is the store).
  $out = Run $t @{ hook_event_name = 'PreToolUse'; tool_name = 'Write'; cwd = $t; tool_input = @{ file_path = (Join-Path $custom 'demo\STATE.md'); content = 'x' } }
  Check 'a live-state file in the custom store is warned about' ($out -match 'MEMORY WARNING' -and $out -match 'live-state')
} finally { Remove-Item $t -Recurse -Force -ErrorAction SilentlyContinue }
if ($fail) { exit 1 } else { 'ALL PASS' }
