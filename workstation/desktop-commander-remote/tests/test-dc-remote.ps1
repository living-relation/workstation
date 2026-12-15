# Classification tests for the phone remote. No real processes are touched.
# Usage: pwsh -NoProfile -File workstation/desktop-commander-remote/tests/test-dc-remote.ps1
$ErrorActionPreference = 'Stop'
. (Join-Path (Split-Path -Parent $PSScriptRoot) 'dc-remote-lib.ps1')
. (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'health\orphans.ps1')
$fail = 0
# Copies without an account marker count as the account of the home's sign-in folder: use an empty temp home.
$env:WORKSTATION_DC_HOME = Join-Path ([IO.Path]::GetTempPath()) ('dch-none-' + [guid]::NewGuid().ToString('N'))
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
function P($Id, $Parent, $Name, $Cmd, $Start, $Console) {
    [pscustomobject]@{ ProcessId = $Id; ParentProcessId = $Parent; Name = $Name; CommandLine = $Cmd; CreationDate = $Start; HasConsole = $Console }
}
$term = P 1 0 'claude' 'claude' '2026-01-01T00:00:00Z' $true
$healthy = P 10 1 'node' 'node npx desktop-commander remote' '2026-01-02T00:00:00Z' $true
$older = P 9 1 'node' 'node desktop-commander remote' '2026-01-01T01:00:00Z' $true
$stale = P 11 99 'node' 'node desktop-commander remote' '2026-01-03T00:00:00Z' $false
$mcp = P 12 1 'node' 'node desktop-commander' '2026-01-01T00:00:00Z' $true
$cursor = P 13 0 'Cursor' 'Cursor' '2026-01-01T00:00:00Z' $true
$fusion = P 14 0 'Fusion360' 'Fusion360' '2026-01-01T00:00:00Z' $true
$web = P 15 1 'python' 'python workstation/dashboard/server.py' '2026-01-01T00:00:00Z' $true
$watch = P 16 1 'python' 'python workstation/toggles/watcher.py' '2026-01-01T00:00:00Z' $true
$rcDead = P 17 99 'claude' 'claude --bg --remote-control' '2026-01-01T00:00:00Z' $false
$rcLive = P 18 1 'claude' 'claude --remote-control' '2026-01-01T00:00:00Z' $true

$one = @($term, $healthy, $mcp, $cursor, $fusion, $rcLive)
$rows = @(Get-DcRemoteRows $one)
Check 'mcp is not a remote' @($rows | Where-Object { $_.Pid -eq 12 }).Count 0
Check 'one healthy is online' @($rows | Where-Object { $_.Verdict -eq 'online' }).Count 1
Check 'stop list empty when one healthy' @(Get-DcRemoteStopList $rows).Count 0
Check 'health warns none' @(Get-HealthOrphanWarnings $one).Count 0

$two = @($term, $older, $healthy)
$rows2 = @(Get-DcRemoteRows $two)
Check 'newest healthy kept' (Get-DcRemoteKeep $rows2).Pid 10
Check 'older is duplicate' @($rows2 | Where-Object { $_.Pid -eq 9 }).Verdict 'duplicate'
Check 'one extra to stop' @(Get-DcRemoteStopList $rows2).Count 1
Check 'health warns on the extra only' @(Get-HealthOrphanWarnings $two).Count 1

$dead = @($stale)
$rows3 = @(Get-DcRemoteRows $dead)
Check 'stale verdict' $rows3[0].Verdict 'stale'
Check 'stale is on the stop list' @(Get-DcRemoteStopList $rows3).Count 1
Check 'single copy is not a health warning' @(Get-HealthOrphanWarnings $dead).Count 0

$mixed = @($term, $healthy, $web, $watch, $rcDead, $rcLive, $mcp)
$warn = @(Get-HealthOrphanWarnings $mixed)
Check 'web and watcher and dead session' $warn.Count 3
Check 'live remote-control session stays' @($warn | Where-Object { $_.Pid -eq 18 }).Count 0
Check 'cursor not listed' @($warn | Where-Object { $_.Name -eq 'Cursor' }).Count 0

# One Windows launch is cmd -> npx node -> cmd -> node. That is one copy.
function Chain($Base, $Parent, $Start, $Console) {
    @(
        (P $Base $Parent 'cmd' 'C:\Windows\System32\cmd.exe /c npx.cmd --yes @wonderwhy-er/desktop-commander@latest remote' $Start $Console),
        (P ($Base + 1) $Base 'node' 'node C:\Program Files\nodejs\node_modules\npm\bin\npx-cli.js --yes @wonderwhy-er/desktop-commander@latest remote' $Start $Console),
        (P ($Base + 2) ($Base + 1) 'cmd' 'C:\Windows\System32\cmd.exe /d /s /c desktop-commander.cmd remote' $Start $Console),
        (P ($Base + 3) ($Base + 2) 'node' 'node C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js remote' $Start $Console)
    )
}
$plugin = P 20 1 'node' 'node C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js' '2026-01-01T00:00:00Z' $true
$pluginChild = P 21 20 'node' 'node C:\pkg\@wonderwhy-er\desktop-commander\dist\worker.js' '2026-01-01T00:00:00Z' $true
$chain = Chain 100 1 '2026-01-02T00:00:00Z' $true
$oneChain = @($term) + @($chain) + @($plugin, $pluginChild)
$rowsC = @(Get-DcRemoteRows $oneChain)
Check 'wrapper chain is one copy' $rowsC.Count 1
Check 'copy pid is the node remote' $rowsC[0].Pid 103
Check 'stop target is the outer cmd' $rowsC[0].StopPid 100
Check 'one chain is online' $rowsC[0].Verdict 'online'
Check 'one chain is not stopped' @(Get-DcRemoteStopList $rowsC).Count 0
Check 'one chain health is ok' @(Get-HealthOrphanWarnings $oneChain).Count 0
Check 'plugin stays unlisted' @($rowsC | Where-Object { $_.Pid -eq 20 -or $_.Pid -eq 21 }).Count 0
Check 'wrappers are not leftovers' @($(Get-OrphanCandidates $oneChain) | Where-Object { $_.Kind -eq 'dc-remote' }).Count 0

$oldChain = Chain 90 1 '2026-01-01T01:00:00Z' $true
$newChain = Chain 100 1 '2026-01-02T00:00:00Z' $true
$twoChains = @($term) + @($oldChain) + @($newChain)
$rowsT = @(Get-DcRemoteRows $twoChains)
$extra = @(Get-DcRemoteStopList $rowsT)
Check 'two chains are two copies' $rowsT.Count 2
Check 'newest chain kept' (Get-DcRemoteKeep $rowsT).Pid 103
Check 'one extra chain' $extra.Count 1
Check 'extra chain is the older remote' $extra[0].Pid 93
Check 'extra stop target is its own cmd' $extra[0].StopPid 90
Check 'health warns on the extra chain only' @(Get-HealthOrphanWarnings $twoChains).Count 1
$extraOrph = @($(Get-OrphanCandidates $twoChains) | Where-Object { $_.Kind -eq 'dc-remote' })
Check 'kill list is the extra copy' $extraOrph.Count 1
Check 'kill target is not the healthy chain' $extraOrph[0].StopPid 90

$staleChain = Chain 100 99 '2026-01-03T00:00:00Z' $false
$rowsS = @(Get-DcRemoteRows $staleChain)
Check 'stale chain is one copy' $rowsS.Count 1
Check 'stale chain verdict' $rowsS[0].Verdict 'stale'
Check 'stale chain is offered' @(Get-DcRemoteStopList $rowsS).Count 1
Check 'one stale chain is not a health warning' @(Get-HealthOrphanWarnings $staleChain).Count 0

# The launcher shell has exited. The chain is still cmd -> npx node -> cmd -> node.
# Status and health must count that as one online copy. Claude's MCP process has no remote argument.
function Q($Id, $Parent, $Name, $Cmd, $Start) {
    [pscustomobject]@{ ProcessId = $Id; ParentProcessId = $Parent; Name = $Name; CommandLine = $Cmd; CreationDate = $Start }
}
$real = @(
    (Q 2 0 'claude.exe' 'C:\Program Files\Claude\claude.exe' '2026-01-01T00:00:00Z'),
    (Q 3 2 'node.exe' 'C:\Program Files\nodejs\node.exe C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js' '2026-01-01T00:00:01Z'),
    (Q 10 50 'cmd.exe' 'C:\Windows\System32\cmd.exe /c npx.cmd --yes @wonderwhy-er/desktop-commander@latest remote' '2026-01-02T00:00:01Z'),
    (Q 11 10 'node.exe' 'C:\Program Files\nodejs\node.exe C:\Program Files\nodejs\node_modules\npm\bin\npx-cli.js --yes @wonderwhy-er/desktop-commander@latest remote' '2026-01-02T00:00:02Z'),
    (Q 12 11 'cmd.exe' 'C:\Windows\System32\cmd.exe /d /s /c desktop-commander remote' '2026-01-02T00:00:03Z'),
    (Q 13 12 'node.exe' 'C:\Program Files\nodejs\node.exe C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js remote' '2026-01-02T00:00:04Z')
)
$rowsR = @(Get-DcRemoteRows $real)
Check 'dead launcher chain is one copy' $rowsR.Count 1
Check 'dead launcher copy is the leaf node' $rowsR[0].Pid 13
Check 'dead launcher copy is online' $rowsR[0].Verdict 'online'
Check 'dead launcher console is alive' $rowsR[0].ConsoleAlive True
Check 'mcp without remote stays unlisted' @($rowsR | Where-Object { $_.Pid -eq 3 }).Count 0
Check 'dead launcher health is ok' @(Get-HealthOrphanWarnings $real).Count 0
Check 'dead launcher stop list empty' @(Get-DcRemoteStopList $rowsR).Count 0

$withWeb = @($term) + @($chain) + @($web)
$webWarn = @(Get-HealthOrphanWarnings $withWeb)
Check 'chain plus old server warns once' $webWarn.Count 1
Check 'that warning is the old server' $webWarn[0].Kind 'old-web-server'

# Launch environment: a PowerShell 7 window's module folders are dropped, Windows PowerShell's come first.
$ps7 = 'C:\Users\A\Documents\PowerShell\Modules;C:\Program Files\PowerShell\Modules;c:\program files\powershell\7\Modules;C:\Program Files\WindowsPowerShell\Modules;C:\Vendor\Modules;C:\WINDOWS\system32\WindowsPowerShell\v1.0\Modules'
$clean = Get-DcRemoteCleanModulePath $ps7 'C:\Users\A\Documents' 'C:\WINDOWS' 'C:\Program Files'
Check 'module path drops PowerShell 7 folders' $clean 'C:\Users\A\Documents\WindowsPowerShell\Modules;C:\Program Files\WindowsPowerShell\Modules;C:\WINDOWS\system32\WindowsPowerShell\v1.0\Modules;C:\Vendor\Modules'
Check 'module path from nothing' (Get-DcRemoteCleanModulePath '' 'D:\Docs\' 'C:\Windows' '') 'D:\Docs\WindowsPowerShell\Modules;C:\Windows\system32\WindowsPowerShell\v1.0\Modules'
Check 'store PowerShell 7 dropped' (Get-DcRemoteCleanModulePath 'C:\Program Files\WindowsApps\Microsoft.PowerShell_7.5.0.0_x64__8wekyb3d8bbwe\Modules' '' '' '') ''

# ---- Accounts side by side (D-2026-12-03-dc-accounts-side-by-side) ----
Check 'account personal ok' (Test-DcAccountName 'personal') True
Check 'account work ok' (Test-DcAccountName 'work') True
Check 'account upper refused' (Test-DcAccountName 'Work') False
Check 'account path refused' (Test-DcAccountName '..\x') False
Check 'account empty refused' (Test-DcAccountName '') False
Check 'bad account not prepared' (Initialize-DcAccountHome '..\x' 'C:\nope' 'C:\nope').Ok False
Check 'marker read' (Get-DcAccountFromCommand 'cmd /d /c set WORKSTATION_DC_ACCOUNT=work&& npx.cmd remote') 'work'
Check 'no marker' (Get-DcAccountFromCommand 'cmd /c npx.cmd remote') ''
Check 'upper marker ignored' (Get-DcAccountFromCommand 'set WORKSTATION_DC_ACCOUNT=Work&&') ''

# A marked launch: cmd (with marker) -> npx node -> cmd -> node remote -> node tool server.
function MChain($Base, $Parent, $Start, $Console, $Acct) {
    @(
        (P $Base $Parent 'cmd.exe' "C:\Windows\System32\cmd.exe /d /c set WORKSTATION_DC_ACCOUNT=$Acct&& npx.cmd --yes @wonderwhy-er/desktop-commander@latest remote" $Start $Console),
        (P ($Base + 1) $Base 'node.exe' 'node C:\Program Files\nodejs\node_modules\npm\bin\npx-cli.js --yes @wonderwhy-er/desktop-commander@latest remote' $Start $Console),
        (P ($Base + 2) ($Base + 1) 'cmd.exe' 'C:\Windows\System32\cmd.exe /d /s /c desktop-commander remote' $Start $Console),
        (P ($Base + 3) ($Base + 2) 'node.exe' 'node C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js remote' $Start $Console),
        (P ($Base + 4) ($Base + 3) 'node.exe' 'node C:\pkg\@wonderwhy-er\desktop-commander\dist\index.js' $Start $Console)
    )
}
$t0 = '2026-01-02T00:00:00Z'
$pers = MChain 200 1 $t0 $true 'personal'
$work = MChain 300 1 '2026-01-02T01:00:00Z' $true 'work'
$both = @($term) + @($pers) + @($work)
$rowsB = @(Get-DcRemoteRows $both 'personal')
Check 'two accounts are two copies' $rowsB.Count 2
Check 'both accounts online' @($rowsB | Where-Object { $_.Verdict -eq 'online' }).Count 2
Check 'personal copy found' @($rowsB | Where-Object { $_.Account -eq 'personal' -and $_.Pid -eq 203 }).Count 1
Check 'work copy found' @($rowsB | Where-Object { $_.Account -eq 'work' -and $_.Pid -eq 303 }).Count 1
Check 'marked copies are not outside' @($rowsB | Where-Object { $_.Outside }).Count 0
Check 'side by side is not a leftover' @(Get-DcRemoteStopList $rowsB).Count 0
Check 'side by side is not a health warning' @(Get-HealthOrphanWarnings $both).Count 0
Check 'side by side kill list empty' @($(Get-OrphanCandidates $both) | Where-Object { $_.Kind -eq 'dc-remote' }).Count 0

# (1) Start twice for the same account: the second says online, starts nothing, stops nothing (the other account neither).
$late = [datetime]'2026-01-03T00:00:00Z'
$plan = Get-DcStartPlan 'work' $rowsB $late
Check 'second start is online' $plan.Action 'online'
Check 'second start keeps the work copy' $plan.Row.Pid 303
Check 'second start stops nothing' @($plan.Stop).Count 0
$plan = Get-DcStartPlan 'personal' $rowsB $late
Check 'personal start online too' $plan.Action 'online'
# Within the start window and not online in its log yet: starting.
$plan = Get-DcStartPlan 'work' $rowsB ([datetime]'2026-01-02T01:01:00Z') $false
Check 'young copy is starting' $plan.Action 'starting'
$plan = Get-DcStartPlan 'work' $rowsB ([datetime]'2026-01-02T01:01:00Z') $true
Check 'young copy online in its log is online' $plan.Action 'online'
# A copy just launched that does not look healthy yet is never stopped and never doubled.
$youngSick = MChain 400 99 '2026-01-02T01:00:00Z' $false 'work'
$rowsY = @(Get-DcRemoteRows (@($term) + @($pers) + @($youngSick)) 'personal')
$plan = Get-DcStartPlan 'work' $rowsY ([datetime]'2026-01-02T01:00:30Z')
Check 'young unhealthy copy is starting' $plan.Action 'starting'
Check 'young unhealthy copy not stopped' @($plan.Stop).Count 0
$plan = Get-DcStartPlan 'work' $rowsY $late
Check 'old unhealthy copy means start' $plan.Action 'start'
Check 'old unhealthy copy is stopped' @($plan.Stop).Count 1
Check 'only the work copy is stopped' $plan.Stop[0].Account 'work'
# Duplicates of one account: the newest healthy stays; the other account is untouched.
$pers2 = MChain 500 1 '2026-01-02T02:00:00Z' $true 'personal'
$rowsD = @(Get-DcRemoteRows (@($term) + @($pers) + @($pers2) + @($work)) 'personal')
$plan = Get-DcStartPlan 'personal' $rowsD $late
Check 'duplicate: newest personal kept' $plan.Row.Pid 503
Check 'duplicate: older personal stopped' (@($plan.Stop | ForEach-Object { $_.Pid }) -join ',') '203'
Check 'duplicate: health warns once' @(Get-HealthOrphanWarnings (@($term) + @($pers) + @($pers2) + @($work))).Count 1
$plan = Get-DcStartPlan 'work' $rowsD $late
Check 'work start does not stop personal duplicates' @($plan.Stop).Count 0

# (4) A copy started outside the shortcuts uses the home's sign-in folder: Start of that account starts nothing.
$plain = Chain 600 1 '2026-01-01T00:00:00Z' $true
$rowsO = @(Get-DcRemoteRows (@($term) + @($plain) + @($work)) 'personal')
$o = @($rowsO | Where-Object { $_.Pid -eq 603 })[0]
Check 'outside copy flagged' $o.Outside True
Check 'outside copy is the sign-in account' $o.Account 'personal'
Check 'outside copy refuses a second personal' (Get-DcStartPlan 'personal' $rowsO $late).Action 'refuse-outside'
Check 'outside personal does not block work' (Get-DcStartPlan 'work' $rowsO $late).Action 'online'
Check 'outside copy goes with the junction' (@(Get-DcRemoteRows (@($term) + @($plain)) 'work')[0]).Account 'work'

# (5) Stop takes the whole tree: outer cmd, npx node, inner cmd, node remote, tool server.
$tree = @(Get-DcTreeIds (@($rowsB | Where-Object { $_.Account -eq 'work' })[0]) $both)
Check 'stop tree is the whole chain' ($tree -join ',') '300,301,302,303,304'
Check 'stop tree leaves personal' @($tree | Where-Object { $_ -ge 200 -and $_ -lt 300 }).Count 0

# (3) Pid file: valid only while that pid is a remote marked for this account.
$st = Join-Path ([IO.Path]::GetTempPath()) ('dcs-' + [guid]::NewGuid().ToString('N'))
Write-DcPidFile 'work' 300 $st
Check 'pid file valid' (Get-DcPidState 'work' $both $st).Valid True
Check 'pid file gone process is stale' (Get-DcPidState 'work' @($term) $st).Stale True
$reused = @($term, (P 300 1 'notepad.exe' 'notepad.exe' $t0 $true))
Check 'pid file reused pid is stale' (Get-DcPidState 'work' $reused $st).Stale True
Write-DcPidFile 'personal' 300 $st
Check 'pid file of another account is stale' (Get-DcPidState 'personal' $both $st).Stale True
Remove-DcPidFile 'personal' $st
Check 'no pid file is neither' "$((Get-DcPidState 'personal' $both $st).Valid)$((Get-DcPidState 'personal' $both $st).Stale)" 'FalseFalse'

# (2) The start lock is exclusive per account.
$l1 = Enter-DcStartLock 'work' 5 $st
Check 'first lock taken' ([bool]$l1) True
$l2 = Enter-DcStartLock 'work' 1 $st
Check 'second lock on the same account waits and fails' ([bool]$l2) False
$l3 = Enter-DcStartLock 'personal' 1 $st
Check 'other account has its own lock' ([bool]$l3) True
Exit-DcStartLock $l1; Exit-DcStartLock $l3
$l4 = Enter-DcStartLock 'work' 1 $st
Check 'lock free after release' ([bool]$l4) True
Exit-DcStartLock $l4
# A second process sees the held lock too.
$l1 = Enter-DcStartLock 'work' 5 $st
$lib = Join-Path (Split-Path -Parent $PSScriptRoot) 'dc-remote-lib.ps1'
$other = & pwsh -NoProfile -Command ". '$lib'; [bool](Enter-DcStartLock 'work' 1 '$st')"
Check 'other process cannot take a held lock' "$other" 'False'
Exit-DcStartLock $l1

# Sign-in info: device id and the email from the session token payload.
$sf = Join-Path $st 'signin'
New-Item -ItemType Directory -Path $sf -Force | Out-Null
$payload = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('{"email":"someone@example.com","sub":"x"}')).TrimEnd('=').Replace('+', '-').Replace('/', '_')
Set-Content -LiteralPath (Join-Path $sf 'device.json') ('{"deviceId":"dev-1","session":{"access_token":"h.' + $payload + '.s","refresh_token":"r"}}')
$si = Get-DcSignInInfo $sf
Check 'device id read' $si.DeviceId 'dev-1'
Check 'email decoded' $si.Email 'someone@example.com'
Check 'no sign-in yet' (Get-DcSignInInfo (Join-Path $st 'none')).SignedIn False

# Start script in a test run: second Start of an online account says so; outside copy is refused.
$start = Join-Path (Split-Path -Parent $PSScriptRoot) 'start-dc-remote.ps1'
$env:WORKSTATION_FAKE_PROCS = (ConvertTo-Json -Compress -Depth 3 @(@($term) + @($pers) + @($work) | ForEach-Object { $_ | Select-Object ProcessId, ParentProcessId, Name, CommandLine, @{ n = 'CreationDate'; e = { '2020-01-01T00:00:00Z' } }, HasConsole }))
$txt = (& pwsh -NoProfile -File $start -Show -NoPause -Account work 6>&1 | Out-String)
Check 'start script: work already online' ($txt -match 'already online for work \(pid 303\)') True
Check 'start script: personal left alone' ($txt -match 'left alone: personal copy pid 203') True
$env:WORKSTATION_FAKE_PROCS = (ConvertTo-Json -Compress -Depth 3 @(@($term) + @($plain) | ForEach-Object { $_ | Select-Object ProcessId, ParentProcessId, Name, CommandLine, @{ n = 'CreationDate'; e = { '2020-01-01T00:00:00Z' } }, HasConsole }))
$txt = (& pwsh -NoProfile -File $start -Show -NoPause -Account personal 6>&1 | Out-String)
Check 'start script: outside copy, no second copy' ($txt -match 'Not starting a second copy') True
$env:WORKSTATION_FAKE_PROCS = 'none'
$txt = (& pwsh -NoProfile -File $start -Show -NoPause -Account work 6>&1 | Out-String)
Check 'start script: nothing running would start' ($txt -match 'would start a copy for work') True
$stop = Join-Path (Split-Path -Parent $PSScriptRoot) 'stop-dc-remote.ps1'
$env:WORKSTATION_FAKE_PROCS = (ConvertTo-Json -Compress -Depth 3 @(@($term) + @($pers) + @($work) | ForEach-Object { $_ | Select-Object ProcessId, ParentProcessId, Name, CommandLine, CreationDate, HasConsole }))
$txt = (& pwsh -NoProfile -File $stop -NoPause -Account work 6>&1 | Out-String)
Check 'stop -Account work: only work' (($txt -match 'would stop pid 303 \(work\), tree 300,301,302,303,304') -and ($txt -notmatch 'pid 203')) True
$txt = (& pwsh -NoProfile -File $stop -NoPause 6>&1 | Out-String)
Check 'stop all: both accounts' (($txt -match 'pid 203') -and ($txt -match 'pid 303')) True
Remove-Item Env:WORKSTATION_FAKE_PROCS

# Account home: junctions to the real sign-in folder and the shared settings. Windows only.
if ($env:OS -eq 'Windows_NT') {
    $h = Join-Path $st 'home'
    $s2 = Join-Path $st 'state'
    New-Item -ItemType Directory -Path (Join-Path $h '.claude-server-commander') -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $h '.claude-server-commander\config.json') '{"allowedDirectories":[]}'
    $link = Join-Path $h '.desktop-commander-device'
    $persF = Join-Path $h '.desktop-commander-device-personal'
    $workF = Join-Path $h '.desktop-commander-device-work'

    # One-time migration: a never-split real folder holds personal. Work does not move it.
    New-Item -ItemType Directory -Path $link -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $link 'device.json') 'P'
    $r = Initialize-DcAccountHome 'work' $h $s2
    Check 'work home ok' $r.Ok True
    Check 'work does not move the real folder' $r.Moved False
    Check 'work sign-in is new' $r.FirstSignIn True
    Check 'real folder untouched by work' (Get-DcSignInState $h).Kind 'folder'
    $r = Initialize-DcAccountHome 'personal' $h $s2
    Check 'personal home ok' $r.Ok True
    Check 'personal moved the real folder' $r.Moved True
    Check 'personal not a first sign-in' $r.FirstSignIn False
    Check 'old path now links personal' (Get-DcSignInState $h).Account 'personal'
    Check 'personal sign-in kept' (Get-Content -LiteralPath (Join-Path $persF 'device.json')) 'P'
    $ph = Get-DcAccountHome 'personal' $s2
    $wh = Get-DcAccountHome 'work' $s2
    Check 'personal home sees its sign-in' (Get-Content -LiteralPath (Join-Path $ph '.desktop-commander-device\device.json')) 'P'
    Set-Content -LiteralPath (Join-Path $wh '.desktop-commander-device\device.json') 'W'
    Check 'work sign-in lands in its real folder' (Get-Content -LiteralPath (Join-Path $workF 'device.json')) 'W'
    Check 'personal untouched by work' (Get-Content -LiteralPath (Join-Path $persF 'device.json')) 'P'
    Check 'work sees the shared settings' (Test-Path -LiteralPath (Join-Path $wh '.claude-server-commander\config.json')) True
    Check 'personal sees the shared settings' (Test-Path -LiteralPath (Join-Path $ph '.claude-server-commander\config.json')) True
    Check 'missing optional folder not linked' (Test-Path -LiteralPath (Join-Path $wh '.desktop-commander')) False
    # Again: nothing changes, nothing is lost.
    $r = Initialize-DcAccountHome 'personal' $h $s2
    Check 'second run ok' $r.Ok True
    Check 'second run moves nothing' $r.Moved False
    Check 'old junction still personal' (Get-DcSignInState $h).Account 'personal'
    Check 'known accounts' ((Get-DcKnownAccounts $h) -join ',') 'personal,work'

    # A real folder at a link's place is refused, never deleted.
    $real = Join-Path $st 'realdir'
    New-Item -ItemType Directory -Path $real -Force | Out-Null
    Check 'real folder refused by link remover' (Remove-DcLinkOnly $real) False
    Check 'real folder kept by junction setter' ([bool](Set-DcJunction $real $persF)) True
    Check 'real folder still there' (Test-Path -LiteralPath $real) True

    # Never-split real folder plus an existing personal folder: refuse and touch nothing.
    $h2 = Join-Path $st 'home2'
    New-Item -ItemType Directory -Path (Join-Path $h2 '.desktop-commander-device'), (Join-Path $h2 '.desktop-commander-device-personal') -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $h2 '.desktop-commander-device\device.json') 'X'
    $r = Initialize-DcAccountHome 'personal' $h2 (Join-Path $st 'state2')
    Check 'both exist is refused' $r.Ok False
    Check 'real folder untouched' (Get-Content -LiteralPath (Join-Path $h2 '.desktop-commander-device\device.json')) 'X'
} else { 'SKIP junction tests (Windows only)' }

# The preload changes the home of the remote process only; its children get the real home back.
$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) {
    $pkg = Join-Path $st 'pkg\desktop-commander\dist'
    New-Item -ItemType Directory -Path $pkg -Force | Out-Null
    Set-Content -LiteralPath (Join-Path $st 'pkg\desktop-commander\package.json') '{"type":"module"}'
    Set-Content -LiteralPath (Join-Path $pkg 'index.js') @"
import os from 'os';
import { homedir } from 'os';
import { spawnSync, spawn } from 'child_process';
const hooked = spawn.dcChromeHook ? '1' : '0';
const me = [os.homedir(), homedir(), process.env.NODE_OPTIONS ?? '', process.env.WORKSTATION_DC_HOME_DIR ?? '', process.env.WORKSTATION_DC_CHROME_EXE ?? '', process.env.WORKSTATION_DC_CHROME_PROFILE ?? '', hooked].join('|');
if (process.argv.includes('remote')) {
  const r = spawnSync(process.execPath, [process.argv[1]], { env: process.env, encoding: 'utf8' });
  console.log(me + '#' + r.stdout.trim());
} else { console.log(me); }
"@
    $pre = (Join-Path (Split-Path -Parent $PSScriptRoot) 'dc-home-preload.cjs') -replace '\\', '/'
    $env:WORKSTATION_DC_HOME_DIR = 'X:\acct-home'
    $env:WORKSTATION_DC_NODE_OPTIONS_ORIG = ''
    $env:NODE_OPTIONS = "--require `"$pre`""
    $env:WORKSTATION_DC_CHROME_EXE = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
    $env:WORKSTATION_DC_CHROME_PROFILE = 'Profile 1'
    $outR = (& $node.Source (Join-Path $pkg 'index.js') remote | Out-String).Trim()
    $outN = (& $node.Source (Join-Path $pkg 'index.js') | Out-String).Trim()
    $env:WORKSTATION_DC_CHROME_PROFILE = '..\Default'
    $outBad = (& $node.Source (Join-Path $pkg 'index.js') remote | Out-String).Trim()
    Remove-Item Env:WORKSTATION_DC_HOME_DIR, Env:NODE_OPTIONS, Env:WORKSTATION_DC_CHROME_EXE, Env:WORKSTATION_DC_CHROME_PROFILE -ErrorAction SilentlyContinue
    $real = [Environment]::GetFolderPath('UserProfile')
    if (-not $real) { $real = $HOME }
    $parts = $outR -split '#'
    $fields = @($parts[0] -split '\|')
    Check 'preload: remote gets the account home' $fields[0] 'X:\acct-home'
    Check 'preload: named import too' $fields[1] 'X:\acct-home'
    Check 'preload: remote env cleaned' (($fields[2..5] -join '')) ''
    Check 'preload: chrome hook installed' $fields[6] '1'
    Check 'preload: child gets the real home' (($parts[1] -split '\|')[0] -ne 'X:\acct-home') True
    Check 'preload: child has no preload' ($parts[1] -match 'dc-home-preload') False
    Check 'preload: not the remote, home unchanged' (($outN -split '\|')[0] -ne 'X:\acct-home') True
    Check 'preload: not the remote, no chrome hook' (($outN -split '\|')[6]) '0'
    $badFields = @((($outBad -split '#')[0] -split '\|'))
    Check 'preload: bad profile does not hook' $badFields[6] '0'
    Check 'preload: bad profile env cleaned' (($badFields[4..5] -join '')) ''

    $swapJs = Join-Path $st 'chrome-swap-test.js'
    Set-Content -LiteralPath $swapJs -Value @'
'use strict';
const dc = require(process.argv[2]);
const exe = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const x86 = 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe';
const profile = 'Profile 1';
const url = 'https://mcp.desktopcommander.app/device/verify?user_code=ABCD-EF12';
const ps = 'C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe';

function enc(text) { return Buffer.from(text, 'utf16le').toString('base64'); }
function dec(b64) { return Buffer.from(b64, 'base64').toString('utf16le'); }
function openText(target) { return "$ProgressPreference = 'SilentlyContinue'; Start " + dc.psQuote(target); }
function openArgs(target) {
  return ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', enc(openText(target))];
}
function fail(msg) { console.error(msg); process.exit(1); }

const goodProfiles = ['Default', 'Profile 1', 'Profile.1', 'a', 'A_b-c', 'a'.repeat(64)];
const badProfiles = ['', ' Profile 1', 'Profile 1 ', 'Profile.', '..', 'a..b', 'a/b', 'a\\b', 'a"b', "a'b", 'a;b', 'x'.repeat(65)];
goodProfiles.forEach(function (p) { if (!dc.isValidChromeProfile(p)) fail('good profile rejected: ' + JSON.stringify(p)); });
badProfiles.forEach(function (p) { if (dc.isValidChromeProfile(p)) fail('bad profile accepted: ' + JSON.stringify(p)); });

[exe, x86, '/tmp/chrome-test/chrome.exe'].forEach(function (p) {
  if (!dc.isValidChromeExe(p)) fail('good exe rejected: ' + p);
});
['chrome.exe', 'C:\\Windows\\System32\\cmd.exe', 'C:\\a\\..\\chrome.exe', "C:\\a\\chrome.exe'", 'C:\\Program Files\\Google\\Chrome\\Application$\\chrome.exe'].forEach(function (p) {
  if (dc.isValidChromeExe(p)) fail('bad exe accepted: ' + p);
});

const cfg = { exe: exe, profile: profile, fileOk: true };
const swapped = dc.planDcVerifySwap(ps, openArgs(url), { stdio: 'ignore', windowsVerbatimArguments: true }, cfg);
if (!swapped) fail('verify url should swap');
const script = dec(swapped.args[swapped.args.length - 1]);
if (script.indexOf("Start '" + exe + "'") < 0) fail('missing exe start: ' + script);
const listMatch = script.match(/-ArgumentList ('(?:''|[^'])*')\s*$/);
if (!listMatch) fail('ArgumentList is not one string: ' + script);
if (/-ArgumentList\s+'(?:''|[^'])*'\s*,/.test(script)) fail('ArgumentList is still an array: ' + script);
const argLine = listMatch[1].slice(1, -1).replace(/''/g, "'");
function parseCommandLine(line) {
  const out = [];
  let i = 0;
  while (i < line.length) {
    while (i < line.length && (line[i] === ' ' || line[i] === '\t')) i++;
    if (i >= line.length) break;
    let cur = '';
    let inQuotes = false;
    while (i < line.length) {
      const c = line[i];
      if (c === '\\') {
        let slashes = 0;
        while (i < line.length && line[i] === '\\') { slashes++; i++; }
        if (i < line.length && line[i] === '"') {
          cur += '\\'.repeat(Math.floor(slashes / 2));
          if (slashes % 2 === 1) { cur += '"'; i++; }
          else { inQuotes = !inQuotes; i++; }
        } else {
          cur += '\\'.repeat(slashes);
        }
        continue;
      }
      if (c === '"') { inQuotes = !inQuotes; i++; continue; }
      if (!inQuotes && (c === ' ' || c === '\t')) break;
      cur += c;
      i++;
    }
    out.push(cur);
  }
  return out;
}
const argv = parseCommandLine(argLine);
if (argv.length !== 2) fail('chrome argc ' + argv.length + ' from ' + argLine);
if (argv[0] !== '--profile-directory=Profile 1') fail('profile split: ' + JSON.stringify(argv));
if (argv[1] !== url) fail('url changed: ' + JSON.stringify(argv[1]));
if (url.indexOf('/') < 0 || url.indexOf('?') < 0) fail('fixture url lost / or ?');
const tricky = 'https://mcp.desktopcommander.app/device/verify?user_code=AB&CD/EF?x=1';
const trickyArgv = parseCommandLine(dc.chromeArgumentsString('Profile 1', tricky));
if (trickyArgv.length !== 2 || trickyArgv[0] !== '--profile-directory=Profile 1' || trickyArgv[1] !== tricky) {
  fail('space profile or &/? url was split: ' + JSON.stringify(trickyArgv));
}
const splitBy51 = parseCommandLine('--profile-directory=Profile 1 ' + tricky);
if (splitBy51[0] === '--profile-directory=Profile 1') fail('the unquoted form should show the 5.1 split');
if (dc.verifyUrlFromOpenText(script) !== null) fail('rewritten command still looks like a verify open');
if (swapped.options.stdio !== 'ignore' || swapped.options.windowsVerbatimArguments !== true) fail('options not kept');
if (swapped.command !== ps) fail('command changed');

function expectNull(name, command, args, c) {
  const got = dc.planDcVerifySwap(command, args, {}, c || cfg);
  if (got !== null) fail(name + ' should fall back');
}
expectNull('other host', ps, openArgs('https://example.com/device/verify?user_code=ABCD-EF12'));
expectNull('http', ps, openArgs('http://mcp.desktopcommander.app/device/verify?user_code=ABCD-EF12'));
expectNull('wrong path', ps, openArgs('https://mcp.desktopcommander.app/other?user_code=ABCD-EF12'));
expectNull('extra query', ps, openArgs(url + '&next=1'));
expectNull('empty code', ps, openArgs('https://mcp.desktopcommander.app/device/verify?user_code='));
expectNull('quote in code', ps, openArgs("https://mcp.desktopcommander.app/device/verify?user_code=ABCD'EF"));
expectNull('not powershell', 'C:\\Windows\\System32\\cmd.exe', openArgs(url));
expectNull('no encoded flag', ps, ['-NoProfile', '-Command', 'Get-Date']);
expectNull('bad base64', ps, ['-EncodedCommand', '!!!']);
expectNull('file missing', ps, openArgs(url), { exe: exe, profile: profile, fileOk: false });
expectNull('bad profile', ps, openArgs(url), { exe: exe, profile: '..\\Default', fileOk: true });
expectNull('bad exe', ps, openArgs(url), { exe: 'C:\\Windows\\System32\\cmd.exe', profile: profile, fileOk: true });
expectNull('extra statement', ps, ['-EncodedCommand', enc(openText(url) + '; Remove-Item C:\\temp')]);
expectNull('not a url', ps, ['-EncodedCommand', enc("$ProgressPreference = 'SilentlyContinue'; Start " + dc.psQuote('C:\\notes.txt'))]);

if (!dc.planDcVerifySwap(ps, ['-EncodedCommand', enc("Start '" + url + "'")], {}, cfg)) fail('bare Start should swap');
if (!dc.planDcVerifySwap(ps, ['-EncodedCommand', enc('Start "' + url + '"')], {}, cfg)) fail('double quoted Start should swap');
if (!dc.planDcVerifySwap('pwsh.exe', openArgs('https://mcp.desktopcommander.app/device/verify?user_code=Ab_cd-12.x~y'), {}, cfg)) fail('pwsh and punctuation code should swap');

function recorder() {
  const calls = [];
  function orig(command, args, options) {
    calls.push({ command: command, args: args.slice(), options: options });
    return { ok: true };
  }
  return { calls: calls, orig: orig };
}
function lastScript(calls) { return dec(calls[calls.length - 1].args[calls[calls.length - 1].args.length - 1]); }

const rec = recorder();
const cp = { spawn: rec.orig };
dc.installDcChromeHook(cp, function () { return { exe: exe, profile: profile, fileOk: true }; });
const liveArgs = openArgs(url);
const before = liveArgs[liveArgs.length - 1];
cp.spawn(ps, liveArgs, { stdio: 'ignore' });
if (liveArgs[liveArgs.length - 1] !== before) fail('hook mutated caller args');
if (lastScript(rec.calls).indexOf('--profile-directory="Profile 1"') < 0) fail('hook did not rewrite: ' + lastScript(rec.calls));

cp.spawn(ps, openArgs('https://example.com'), {});
if (lastScript(rec.calls).indexOf('example.com') < 0 || lastScript(rec.calls).indexOf('profile-directory') >= 0) fail('non-verify url was rewritten');

cp.spawn(process.execPath, ['-e', 'process.exit(0)'], { windowsHide: true });
const plain = rec.calls[rec.calls.length - 1];
if (plain.command !== process.execPath || plain.args[0] !== '-e' || plain.options.windowsHide !== true) fail('unrelated spawn was changed');

const cpMiss = { spawn: rec.orig };
dc.installDcChromeHook(cpMiss, function () { return { exe: exe, profile: profile, fileOk: false }; });
cpMiss.spawn(ps, openArgs(url), {});
if (lastScript(rec.calls).indexOf('profile-directory') >= 0) fail('missing chrome.exe should fall back');

const cpBoom = { spawn: rec.orig };
dc.installDcChromeHook(cpBoom, function () { throw new Error('boom'); });
cpBoom.spawn(ps, openArgs(url), {});
if (lastScript(rec.calls).indexOf('profile-directory') >= 0) fail('throwing config should fall back');

console.log('URL-SWAP PASS');

'@ -Encoding utf8
    $swapOut = & $node.Source $swapJs (Join-Path (Split-Path -Parent $PSScriptRoot) 'dc-home-preload.cjs') 2>&1 | Out-String
    if ($LASTEXITCODE -ne 0 -or $swapOut -notmatch 'URL-SWAP PASS') {
        Check 'url swap tests' ($swapOut.Trim()) 'URL-SWAP PASS'
    } else {
        Check 'url swap tests' 'URL-SWAP PASS' 'URL-SWAP PASS'
    }
} else { 'SKIP preload test (no node)' }

# Chrome profile map: optional local file. No file and no entry leave the launch alone.
$mapDir = Join-Path $st 'chromemap'
New-Item -ItemType Directory -Path $mapDir -Force | Out-Null
$chromeRoot = Join-Path $st 'fakec'
$chromeRoot2 = Join-Path $st 'fakec2'
$chromeExe = Join-Path $chromeRoot 'Google\Chrome\Application\chrome.exe'
$chromeExe2 = Join-Path $chromeRoot2 'Google\Chrome\Application\chrome.exe'
New-Item -ItemType Directory -Path (Split-Path -Parent $chromeExe) -Force | Out-Null
New-Item -ItemType Directory -Path (Split-Path -Parent $chromeExe2) -Force | Out-Null
Set-Content -LiteralPath $chromeExe -Value 'fake' -Encoding ascii
Set-Content -LiteralPath $chromeExe2 -Value 'fake' -Encoding ascii
function Write-ChromeMap([string]$Json) {
    Set-Content -LiteralPath (Join-Path $mapDir 'chrome-profiles.json') -Value $Json -Encoding utf8
}
Check 'profile Default ok' (Test-DcChromeProfileName 'Default') True
Check 'profile Profile 1 ok' (Test-DcChromeProfileName 'Profile 1') True
Check 'profile rejects a path' (Test-DcChromeProfileName 'C:\Chrome\Profile 1') False
Check 'profile rejects dotdot' (Test-DcChromeProfileName '..\Default') False
Check 'profile rejects a quote' (Test-DcChromeProfileName 'Pro"file') False
Check 'exe path ok' (Test-DcChromeExePath 'C:\Program Files\Google\Chrome\Application\chrome.exe') True
Check 'exe x86 ok' (Test-DcChromeExePath 'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe') True
Check 'exe rejects dotdot' (Test-DcChromeExePath 'C:\Program Files\..\chrome.exe') False
Check 'exe rejects other name' (Test-DcChromeExePath 'C:\Windows\System32\cmd.exe') False
Check 'no file' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'no-file'
$env:WORKSTATION_DC_CHROME_EXE = 'preset'
$env:WORKSTATION_DC_CHROME_PROFILE = 'preset'
$cleared = Set-DcChromeSignInEnv 'work' $mapDir @($chromeRoot)
Check 'no file reason' $cleared.Reason 'no-file'
Check 'no file clears exe env' "$env:WORKSTATION_DC_CHROME_EXE" ''
Check 'no file clears profile env' "$env:WORKSTATION_DC_CHROME_PROFILE" ''
Write-ChromeMap '{"personal":"Default"}'
Check 'no entry for work' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'no-entry'
Write-ChromeMap '{"Work":"Profile 1"}'
Check 'account key is case sensitive' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'no-entry'
Write-ChromeMap '{"work":"Profile 1","personal":"Default","other":"ignored"}'
$ok = Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)
Check 'work profile' $ok.Profile 'Profile 1'
Check 'work reason' $ok.Reason 'ok'
Check 'work exe is the first chrome' $ok.Exe $chromeExe
Check 'personal profile' (Resolve-DcChromeSignInLaunch 'personal' $mapDir @($chromeRoot2, $chromeRoot)).Profile 'Default'
Check 'second root used when the first has no chrome' (Get-DcChromeExe @((Join-Path $st 'empty-root'), $chromeRoot2)) $chromeExe2
$set = Set-DcChromeSignInEnv 'work' $mapDir @($chromeRoot)
Check 'env exe set' $env:WORKSTATION_DC_CHROME_EXE $chromeExe
Check 'env profile set' $env:WORKSTATION_DC_CHROME_PROFILE 'Profile 1'
$gone = Set-DcChromeSignInEnv 'Work' $mapDir @($chromeRoot)
Check 'upper-case account is refused' $gone.Reason 'bad-account'
Check 'bad account clears env' "$env:WORKSTATION_DC_CHROME_PROFILE" ''
Write-ChromeMap '{"work":"..\\Default"}'
Check 'bad profile reason' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'bad-profile'
Write-ChromeMap '{"work":1}'
Check 'number is not a profile' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'bad-profile'
Write-ChromeMap '{'
Check 'bad json reason' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'bad-json'
Write-ChromeMap '[]'
Check 'array json is bad' (Resolve-DcChromeSignInLaunch 'work' $mapDir @($chromeRoot)).Reason 'bad-json'
Write-ChromeMap '{"work":"Profile 1"}'
Check 'no chrome.exe' (Resolve-DcChromeSignInLaunch 'work' $mapDir @((Join-Path $st 'empty-root'))).Reason 'no-chrome'
$realChrome = "$(Get-DcChromeExe)"
$realOk = ($realChrome -eq '') -or ($realChrome -match '(?i)[/\\]chrome\.exe$')
Check 'default chrome search is empty or chrome.exe' $realOk True
Remove-Item Env:WORKSTATION_DC_CHROME_EXE, Env:WORKSTATION_DC_CHROME_PROFILE -ErrorAction SilentlyContinue

Remove-Item -LiteralPath $st -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item Env:WORKSTATION_DC_HOME -ErrorAction SilentlyContinue
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
