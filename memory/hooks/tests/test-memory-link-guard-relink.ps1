# Test: a note that cannot be moved into the store is never deleted, and PreToolUse warnings reach the model.
# Runs in a temp fake profile; touches nothing real. Usage: powershell -File <this>
$ErrorActionPreference = 'Stop'
$hook = Join-Path $PSScriptRoot '..\memory-link-guard.ps1'
$shell = if (Get-Command powershell -ErrorAction SilentlyContinue) { 'powershell' } else { 'pwsh' }
$roots = @()
$fail = 0
function Check($what, $ok) { if ($ok) { "PASS $what" } else { "FAIL $what"; $script:fail++ } }
function New-Profile {
  $t = Join-Path ([IO.Path]::GetTempPath()) ("mlg-relink-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
  $store = Join-Path $t 'Projects\_claude\mem'
  $link = Join-Path $t '.claude\projects\X\memory'
  New-Item -ItemType Directory -Force $store, (Join-Path $t '.claude\hooks'), (Join-Path $t 'Projects\active') | Out-Null
  Set-Content (Join-Path $store 'MEMORY.md') "# Memory Index`r`n`r`n## Projects`r`n" -Encoding ascii
  '{"autoMemoryDirectory": "' + ($link -replace '\\', '/') + '"}' | Set-Content (Join-Path $t '.claude\settings.json') -Encoding ascii
  '{"storePath": "' + ($store -replace '\\', '/') + '"}' | Set-Content (Join-Path $t '.claude\hooks\memory-link-guard.config.json') -Encoding ascii
  $script:roots += $t
  return [pscustomobject]@{ Home = $t; Store = $store; Link = $link }
}
function Run($p, $payload) {
  $psi = New-Object Diagnostics.ProcessStartInfo $shell, "-NoProfile -ExecutionPolicy Bypass -File `"$hook`""
  $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
  $psi.EnvironmentVariables['USERPROFILE'] = $p.Home
  $psi.EnvironmentVariables['HOME'] = $p.Home
  foreach ($k in @('CLAUDE_CONFIG_DIR', 'CURSOR_VERSION', 'WORKSTATION_MEMORY_STORE')) { $psi.EnvironmentVariables.Remove($k) }
  $proc = [Diagnostics.Process]::Start($psi)
  $proc.StandardInput.Write(($payload | ConvertTo-Json -Compress -Depth 6)); $proc.StandardInput.Close()
  $out = $proc.StandardOutput.ReadToEnd(); $proc.WaitForExit()
  return $out
}

# The store has a file where the link folder has a subfolder, so that move fails.
$p = New-Profile
New-Item -ItemType Directory -Force (Join-Path $p.Link 'sub') | Out-Null
Set-Content (Join-Path $p.Link 'sub\y.md') 'only copy'
Set-Content (Join-Path $p.Link 'ok.md') 'movable'
Set-Content (Join-Path $p.Store 'sub') 'a file'
$out = Run $p @{ hook_event_name = 'SessionStart'; cwd = $p.Home }
Check 'a note that cannot be moved is still there' (Test-Path (Join-Path $p.Link 'sub\y.md'))
Check 'the other note was moved' (Test-Path (Join-Path $p.Store 'ok.md'))
Check 'it says memory is not linked' ($out -match 'MEMORY WARNING' -and $out -match 'NOT linked' -and $out -notmatch 're-linked')

# Everything movable (a hidden note too): moved, then linked.
$p = New-Profile
New-Item -ItemType Directory -Force (Join-Path $p.Link 'demo') | Out-Null
Set-Content (Join-Path $p.Link 'demo\n.md') 'note'
Set-Content (Join-Path $p.Link 'hidden.md') 'hidden note'
(Get-Item (Join-Path $p.Link 'hidden.md')).Attributes = 'Hidden'
$out = Run $p @{ hook_event_name = 'SessionStart'; cwd = $p.Home }
Check 'notes move into the store' ((Test-Path (Join-Path $p.Store 'demo\n.md')) -and (Test-Path (Join-Path $p.Store 'hidden.md') ))
# Junctions exist only on Windows; on Linux (CI) New-Item -ItemType Junction cannot make one, so skip that check there.
if ($env:OS -eq 'Windows_NT') {
  Check 'the folder becomes a junction' ((Get-Item -LiteralPath $p.Link -Force -ErrorAction SilentlyContinue).LinkType -eq 'Junction')
} else { 'SKIP the folder becomes a junction (no junctions on this OS)' }

$out = Run $p @{ hook_event_name = 'PreToolUse'; tool_name = 'Write'; cwd = $p.Home; tool_input = @{ file_path = (Join-Path $p.Store 'demo\STATE.md'); content = 'x' } }
$o = $null; try { $o = $out | ConvertFrom-Json } catch { }
Check 'PreToolUse warning is additionalContext JSON' ($o -and $o.hookSpecificOutput.hookEventName -eq 'PreToolUse' -and $o.hookSpecificOutput.additionalContext -match 'MEMORY WARNING')
Check 'PreToolUse warning makes no permission decision' ($o -and -not $o.hookSpecificOutput.PSObject.Properties['permissionDecision'])

foreach ($t in $roots) {
  Get-ChildItem $t -Recurse -Force -Attributes ReparsePoint -EA 0 | ForEach-Object { [IO.Directory]::Delete($_.FullName) }
  Remove-Item $t -Recurse -Force
}
if ($fail) { exit 1 } else { 'ALL PASS' }
