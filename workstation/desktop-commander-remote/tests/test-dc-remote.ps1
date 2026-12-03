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
import { spawnSync } from 'child_process';
const me = os.homedir() + '|' + homedir() + '|' + (process.env.NODE_OPTIONS ?? '') + '|' + (process.env.WORKSTATION_DC_HOME_DIR ?? '');
if (process.argv.includes('remote')) {
  const r = spawnSync(process.execPath, [process.argv[1]], { env: process.env, encoding: 'utf8' });
  console.log(me + '#' + r.stdout.trim());
} else { console.log(me); }
"@
    $pre = (Join-Path (Split-Path -Parent $PSScriptRoot) 'dc-home-preload.cjs') -replace '\\', '/'
    $env:WORKSTATION_DC_HOME_DIR = 'X:\acct-home'
    $env:WORKSTATION_DC_NODE_OPTIONS_ORIG = ''
    $env:NODE_OPTIONS = "--require `"$pre`""
    $outR = (& $node.Source (Join-Path $pkg 'index.js') remote | Out-String).Trim()
    $outN = (& $node.Source (Join-Path $pkg 'index.js') | Out-String).Trim()
    Remove-Item Env:WORKSTATION_DC_HOME_DIR, Env:NODE_OPTIONS -ErrorAction SilentlyContinue
    $real = [Environment]::GetFolderPath('UserProfile')
    if (-not $real) { $real = $HOME }
    $parts = $outR -split '#'
    Check 'preload: remote gets the account home' ($parts[0] -split '\|')[0] 'X:\acct-home'
    Check 'preload: named import too' ($parts[0] -split '\|')[1] 'X:\acct-home'
    Check 'preload: remote env cleaned' (($parts[0] -split '\|')[2..3] -join '') ''
    Check 'preload: child gets the real home' (($parts[1] -split '\|')[0] -ne 'X:\acct-home') True
    Check 'preload: child has no preload' ($parts[1] -match 'dc-home-preload') False
    Check 'preload: not the remote, home unchanged' (($outN -split '\|')[0] -ne 'X:\acct-home') True
} else { 'SKIP preload test (no node)' }

Remove-Item -LiteralPath $st -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item Env:WORKSTATION_DC_HOME -ErrorAction SilentlyContinue
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
