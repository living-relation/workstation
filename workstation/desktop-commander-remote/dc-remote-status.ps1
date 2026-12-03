#Requires -Version 5.1
# DC remote status. Read-only. Accounts run side by side, one copy each.
# (D-2026-12-03-dc-accounts-side-by-side) Per account: running or stopped, pid, device id, and the signed-in
# email (from the saved session token). Also lists copies started outside the shortcuts.
param([switch]$NoPause)
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'dc-remote-lib.ps1')

function Wait-Close([switch]$NoPause) {
    if ($NoPause) { return }
    Write-Host ''
    Write-Host 'Press any key to close...' -ForegroundColor DarkGray
    try { [void]$Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown') } catch { [void](Read-Host) }
}

Write-Host ''
Write-Host '==== DC remote status ====' -ForegroundColor Cyan
Write-Host 'one copy per account; each serves all chats of that account'
Write-Host ''

$homeDir = Get-DcDeviceHome
$procs = @(Get-TrackedProcesses)
$rows = @(Get-DcRemoteRows $procs)
foreach ($a in @(Get-DcKnownAccounts $homeDir $rows)) {
    $info = Get-DcSignInInfo (Get-DcAccountFolder $homeDir $a)
    $who = if ($info.Email) { $info.Email } elseif ($info.SignedIn) { 'signed in' } else { 'not signed in yet (its first Start shows a sign-in link)' }
    $dev = if ($info.DeviceId) { "device $($info.DeviceId)" } else { 'no device yet' }
    $mine = @($rows | Where-Object { $_.Account -eq $a })
    $keep = @($mine | Where-Object { $_.Keep }) | Select-Object -First 1
    if ($keep) {
        $how = if ($keep.Outside) { ', started outside the shortcuts' } else { '' }
        Write-Host ("  {0}: RUNNING pid {1}{2}  {3}  {4}" -f $a, $keep.Pid, $how, $who, $dev) -ForegroundColor Green
    } elseif ($mine.Count) {
        Write-Host ("  {0}: NOT HEALTHY ({1} copy(ies), none healthy)  {2}  {3}" -f $a, $mine.Count, $who, $dev) -ForegroundColor Yellow
    } else {
        Write-Host ("  {0}: stopped  {1}  {2}" -f $a, $who, $dev) -ForegroundColor DarkGray
    }
    $ps = Get-DcPidState $a $procs
    if ($ps.Stale) { Write-Host "      pid file is stale (pid $($ps.Pid) is gone or is not this account's remote); the next Start removes it" -ForegroundColor DarkGray }
}

$signIn = Get-DcSignInState $homeDir
switch ($signIn.Kind) {
    'link'   { Write-Host "  copies started outside the shortcuts use: account $($signIn.Account) (~\.desktop-commander-device)" -ForegroundColor DarkGray }
    'folder' { Write-Host '  copies started outside the shortcuts use: ~\.desktop-commander-device (not split yet; personal)' -ForegroundColor DarkGray }
    'other'  { Write-Host "  ~\.desktop-commander-device links to $($signIn.Target) (not an account folder)" -ForegroundColor Yellow }
}

if ($rows.Count) {
    Write-Host ''
    Write-Host '  copies:'
    foreach ($r in $rows) {
        $started = if ($r.StartTime -and $r.StartTime.Year -gt 2000) { $r.StartTime.ToString('yyyy-MM-dd HH:mm:ss') } else { 'unknown' }
        $parent = if ($r.ParentAlive) { 'parent alive' } else { 'parent gone' }
        $console = if ($r.ConsoleAlive) { 'console alive' } else { 'console gone' }
        $acct = if ($r.Account) { $r.Account } else { 'unknown account' }
        if ($r.Outside) { $acct += ' (outside the shortcuts)' }
        $color = if ($r.Verdict -eq 'online') { 'Green' } else { 'Yellow' }
        Write-Host ("  pid {0}  {1}  started {2}  {3}  {4}  {5}" -f $r.Pid, $acct, $started, $parent, $console, $r.Verdict) -ForegroundColor $color
    }
} else {
    Write-Host ''
    Write-Host '  no remote copy is running. A Start Desktop Commander shortcut (one per account) starts one. It does not start at sign-in.' -ForegroundColor DarkGray
}
Wait-Close -NoPause:$NoPause
exit 0
