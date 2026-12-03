# SessionStart hook (Claude Code): banner of the weekly drift check's WARN findings; reads only drift.json.
# It lists one line per WARN finding in %LOCALAPPDATA%\Workstation\drift.json, plus the command that re-checks. Decision D-2026-12-03-drift-checks.
# Only reads that one file: no scanning, no other files, no git. Silent exit 0 when the file is missing, unreadable, older
# than 8 days, or has no WARN findings. Never fails the session: any error is swallowed and the exit code is always 0.
# Claude Code: one JSON line with systemMessage (shown to the user) and additionalContext (the same text for the agent).
# Cursor does not show the banner yet (BACKLOG).
$ErrorActionPreference = 'SilentlyContinue'
try {
  $local = $env:LOCALAPPDATA
  if (-not $local) { exit 0 }
  $file = Join-Path (Join-Path $local 'Workstation') 'drift.json'
  if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { exit 0 }
  $j = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8) | ConvertFrom-Json
  if (-not $j -or -not $j.timestamp) { exit 0 }
  $when = [DateTimeOffset]::Parse([string]$j.timestamp, [Globalization.CultureInfo]::InvariantCulture)
  $age = [DateTimeOffset]::Now - $when
  if ($age.TotalDays -ge 8 -or $age.TotalDays -lt -1) { exit 0 }
  $warn = @(@($j.findings) | Where-Object { $_ -and $_.level -eq 'WARN' -and $_.message })
  if (-not $warn.Count) { exit 0 }
  $lines = New-Object 'System.Collections.Generic.List[string]'
  $noun = 'finding'; if ($warn.Count -ne 1) { $noun = 'findings' }
  [void]$lines.Add(('Workstation drift check ({0}, {1} {2}):' -f $when.ToString('yyyy-MM-dd'), $warn.Count, $noun))
  foreach ($w in @($warn | Select-Object -First 8)) { [void]$lines.Add(('- ' + (([string]$w.message) -replace '[\r\n]+', ' '))) }
  if ($warn.Count -gt 8) { [void]$lines.Add(('- ... and {0} more (see the re-check output)' -f ($warn.Count - 8))) }
  if ($j.recheck) { [void]$lines.Add(('Re-check: ' + [string]$j.recheck)) }
  $text = ($lines -join "`n")
  try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false } catch { }
  $obj = [ordered]@{
    systemMessage = $text
    hookSpecificOutput = [ordered]@{ hookEventName = 'SessionStart'; additionalContext = ("drift-banner (already shown to the user):`n" + $text) }
  }
  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 6))
} catch { }
exit 0
