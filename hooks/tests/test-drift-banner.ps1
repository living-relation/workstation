# Tests for drift-banner.ps1 (SessionStart). Temp LOCALAPPDATA only; never reads the real drift.json.
# Usage: powershell -NoProfile -File hooks/tests/test-drift-banner.ps1
. (Join-Path $PSScriptRoot 'state-test-support.ps1')
$hook = Join-Path $script:HooksDir 'drift-banner.ps1'
$t = New-TestRoot 'drift-banner'
$local = Join-Path $t 'local'
$file = Join-Path (Join-Path $local 'Workstation') 'drift.json'
function Write-Drift([double]$AgeDays, $Findings, [string]$Recheck = 'powershell -File "C:\w\drift-check.ps1"') {
  $o = [ordered]@{ timestamp = (Get-Date).AddDays(-$AgeDays).ToString('o'); warnCount = @($Findings | Where-Object { $_.level -eq 'WARN' }).Count; recheck = $Recheck; findings = @($Findings) }
  Write-TestFile $file ($o | ConvertTo-Json -Depth 5)
}
function Start-Session([hashtable]$Extra) {
  $e = @{ LOCALAPPDATA = $local }
  if ($Extra) { foreach ($k in $Extra.Keys) { $e[$k] = $Extra[$k] } }
  return (Invoke-StateHook $hook @{ hook_event_name = 'SessionStart'; cwd = $t } $e)
}
function W([string]$Msg) { return [ordered]@{ check = 'plugins'; level = 'WARN'; message = $Msg } }

$r = Start-Session
Check 'no drift.json: silent exit 0' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')

Write-Drift 1 @((W 'plugin a@m differs'), (W 'broken link X -> Y (target missing)'), [ordered]@{ check = 'claude'; level = 'INFO'; message = 'bundled not found' })
$r = Start-Session
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'findings: exit 0 and one JSON object' ($r.Code -eq 0 -and $j -ne $null)
Check 'findings: systemMessage shown to the user' ($j -and $j.systemMessage -match 'Workstation drift check \(\d{4}-\d{2}-\d{2}, 2 findings\)')
Check 'findings: one line per WARN finding' ($j -and $j.systemMessage -match '- plugin a@m differs' -and $j.systemMessage -match '- broken link X')
Check 'findings: INFO lines are not shown' ($j -and $j.systemMessage -notmatch 'bundled not found')
Check 'findings: re-check command printed' ($j -and $j.systemMessage -match 'Re-check: powershell -File')
Check 'findings: SessionStart additionalContext carries the same text' ($j -and $j.hookSpecificOutput.hookEventName -eq 'SessionStart' -and $j.hookSpecificOutput.additionalContext -match 'plugin a@m differs')

Write-Drift 1 @((W 'only one'))
$r = Start-Session
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check 'one finding: singular wording' ($j -and $j.systemMessage -match '1 finding\)')

Write-Drift 7 @((W 'seven days old'))
$r = Start-Session
Check '7 days old: still shown' ($r.Out -match 'seven days old')
Write-Drift 9 @((W 'nine days old'))
$r = Start-Session
Check '9 days old: silent' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')

Write-Drift 0 @()
$r = Start-Session
Check 'no findings: silent' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')
Write-Drift 0 @([ordered]@{ check = 'claude'; level = 'INFO'; message = 'info only' })
$r = Start-Session
Check 'INFO findings only: silent' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')

Write-Drift 0 @(1..11 | ForEach-Object { W "finding number $_" })
$r = Start-Session
$j = $null; try { $j = $r.Out.Trim() | ConvertFrom-Json } catch { }
Check '11 findings: first 8 listed, then a count' ($j -and $j.systemMessage -match 'finding number 8' -and $j.systemMessage -notmatch 'finding number 9' -and $j.systemMessage -match 'and 3 more')

Write-TestFile $file '{ not json'
$r = Start-Session
Check 'corrupt drift.json: silent exit 0' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')
Write-TestFile $file '{"findings":[{"level":"WARN","message":"no timestamp"}]}'
$r = Start-Session
Check 'no timestamp: silent exit 0' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')
Write-Drift 0 @((W 'x'))
$r = Start-Session @{ LOCALAPPDATA = $null }
Check 'no LOCALAPPDATA: silent exit 0' ($r.Code -eq 0 -and $r.Out.Trim() -eq '')

Write-Drift 0 @((W 'timing'))
$sw = [Diagnostics.Stopwatch]::StartNew()
$r = Start-Session
$sw.Stop()
Check 'fast: one PowerShell start, no scanning (under 10 s)' ($sw.Elapsed.TotalSeconds -lt 10)

Remove-TestRoot $t
Complete-StateTest
