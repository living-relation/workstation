#Requires -Version 5.1
# Manual Start. One shortcut per account, no sign-in item. Does not launch or remove the desktop app.
# The accounts run side by side, each as its own copy with its own home (D-2026-12-03-dc-accounts-side-by-side).
#   1. Take the per-account start lock, so two Starts of the same account cannot both launch.
#   2. Stop this account's stale or duplicate copies only. Another account's copy is never touched.
#   3. This account already has a copy: say "already online" (or "starting" while it is still coming up).
#      A copy started outside the shortcuts already uses this account's sign-in: start nothing, say so.
#   4. Build the account home (dc-remote-lib.ps1, Initialize-DcAccountHome) and start exactly one copy:
#      cmd /c set WORKSTATION_DC_ACCOUNT=<account>&& npx.cmd --yes @wonderwhy-er/desktop-commander@latest remote
#      with NODE_OPTIONS=--require dc-home-preload.cjs and WORKSTATION_DC_HOME_DIR=<account home>.
# The Desktop Commander MCP plugin is separate. Claude starts that itself.
# The shortcut passes -Show. Logs: %LOCALAPPDATA%\Workstation\desktop-commander-remote (start-dc-remote.log),
# and accounts\<account>\remote.out.log / remote.err.log per account. A first start for an account prints a sign-in link.
# Optional file chrome-profiles.json in that same folder maps an account to a Chrome profile
# directory. When it matches, the first sign-in link opens in that profile. No file, no match,
# or no chrome.exe: the link opens in the default browser, as before. Delete the file to go back.
param([switch]$Show, [switch]$NoPause, [string]$Account = 'personal')
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'dc-remote-lib.ps1')

$dir = Get-DcStateDir
$fake = [bool]$env:WORKSTATION_FAKE_PROCS
if (-not $fake) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
$log = Join-Path $dir 'start-dc-remote.log'

function Write-Log([string]$msg) {
    if ($fake) { return }
    Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss.fffzzz'), $msg) -Encoding UTF8
    try {
        $lines = @(Get-Content $log -Encoding UTF8)
        if ($lines.Count -gt 200) { Set-Content $log ($lines | Select-Object -Last 200) -Encoding UTF8 }
    } catch { }
}
function Write-Ok([string]$m)  { Write-Host "  [ OK ] $m" -ForegroundColor Green }
function Write-Off([string]$m) { Write-Host "  [ -- ] $m" -ForegroundColor DarkGray }
function Write-Bad([string]$m) { Write-Host "  [FAIL] $m" -ForegroundColor Red }
function Wait-Close {
    if (-not $Show -or $NoPause) { return }
    Write-Host ''
    Write-Host 'Press any key to close...' -ForegroundColor DarkGray
    try { [void]$Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown') } catch { [void](Read-Host) }
}
function Exit-Start([int]$Code) {
    Exit-DcStartLock $script:lock
    Wait-Close
    exit $Code
}

if ($Show) {
    Write-Host ''
    Write-Host '==== Start Desktop Commander ====' -ForegroundColor Cyan
    Write-Host 'one copy per account; each serves all chats of that account'
}

if (-not (Test-DcAccountName $Account)) {
    Write-Log "refused account name '$Account'"
    if ($Show) { Write-Bad "account name '$Account' is not allowed (a-z, 0-9 and '-', up to 32)" }
    Wait-Close
    exit 1
}
if ($Show) { Write-Host "account: $Account" }

$script:lock = $null
if (-not $fake) {
    $script:lock = Enter-DcStartLock $Account
    if (-not $script:lock) {
        Write-Log "account ${Account}: another Start for this account is still running"
        if ($Show) { Write-Bad "another Start for $Account is still running. Wait for it, then check DC remote status." }
        Wait-Close
        exit 1
    }
}

$acctDir = Get-DcAccountDir $Account
$out = Join-Path $acctDir 'remote.out.log'
$err = Join-Path $acctDir 'remote.err.log'
$procs = @(Get-TrackedProcesses)
$rows = @(Get-DcRemoteRows $procs)
$pidState = Get-DcPidState $Account $procs
if ($pidState.Stale -and -not $fake) {
    Write-Log "account ${Account}: removed stale pid file (pid $($pidState.Pid) is gone or is not this account's remote)"
    Remove-DcPidFile $Account
}
$logOnline = $false
if (Test-Path -LiteralPath $out) { $logOnline = [bool]("$(Get-Content $out -Raw -ErrorAction SilentlyContinue)" -match 'Status: Online|Device ready|Remote is connected') }
$plan = Get-DcStartPlan $Account $rows (Get-Date) $logOnline

foreach ($extra in @($plan.Stop)) {
    Write-Log ("account ${Account}: stop leftover pid $($extra.Pid) $($extra.Verdict)")
    if ($Show) { Write-Off "stopped leftover $Account copy pid $($extra.Pid) ($($extra.Verdict))" }
    if (-not $fake) { Stop-DcCopy $extra $procs | Out-Null }
}
foreach ($o in @($rows | Where-Object { $_.Account -ne $Account -and $_.Keep })) {
    if ($Show) { Write-Off "left alone: $(if ($o.Account) { $o.Account } else { 'unknown account' }) copy pid $($o.Pid)" }
}

switch ($plan.Action) {
    'refuse-outside' {
        Write-Log ("account ${Account}: pid $($plan.Row.Pid) ($($plan.Row.Verdict)) started outside the shortcuts already uses this sign-in; not starting a second copy")
        if ($plan.Row.Verdict -ne 'online') {
            if ($Show) { Write-Bad "a copy started outside the shortcuts (pid $($plan.Row.Pid), $($plan.Row.Verdict)) uses the $Account sign-in. Use Stop Desktop Commander first, then this Start." }
            Exit-Start 1
        }
        if ($Show) {
            Write-Ok "already online for $Account, started outside the shortcuts (pid $($plan.Row.Pid), uses $(Join-Path (Get-DcDeviceHome) '.desktop-commander-device'))."
            Write-Host '  Not starting a second copy for the same sign-in. To run it from the shortcuts instead:' -ForegroundColor Yellow
            Write-Host '  use Stop Desktop Commander, then this Start again.' -ForegroundColor Yellow
        }
        Exit-Start 0
    }
    'online' {
        Write-Log ("account ${Account}: already online pid $($plan.Row.Pid)")
        if ($Show) { Write-Ok "already online for $Account (pid $($plan.Row.Pid)). One copy serves all chats of this account." }
        Exit-Start 0
    }
    'starting' {
        Write-Log ("account ${Account}: still starting pid $($plan.Row.Pid)")
        if ($Show) { Write-Ok "starting for $Account (pid $($plan.Row.Pid)): it is still coming up or waiting for its sign-in. Not starting a second copy." }
        Exit-Start 0
    }
}

if ($fake -and -not $env:WORKSTATION_DC_STATE) {
    # Test runs never touch the real homes.
    $prep = [pscustomobject]@{ Ok = $true; Message = 'test run: account home left alone'; Moved = $false; Created = $false; FirstSignIn = $false; Home = 'C:\fake' }
} else {
    # A copy outside the shortcuts would have stopped us above, so the one-time move of a never-split
    # sign-in folder (Initialize-DcAccountHome) never moves a folder that is in use.
    $prep = Initialize-DcAccountHome $Account
}
Write-Log ("account ${Account}: $($prep.Message)" + $(if ($prep.Moved) { ' (moved the old sign-in folder to the personal account)' } else { '' }))
if (-not $prep.Ok) {
    if ($Show) { Write-Bad $prep.Message }
    Exit-Start 1
}
if ($Show) {
    if ($prep.Moved) { Write-Off 'kept the existing sign-in as the personal account' }
    if ($prep.FirstSignIn) { Write-Host "  First start for ${Account}: open the sign-in link shown below and sign in to that account." -ForegroundColor Yellow }
}
if ($fake) {
    if ($Show) { Write-Off "test run: would start a copy for $Account" }
    Exit-Start 0
}

$npxCmd = $null
$cmd = Get-Command npx.cmd -ErrorAction SilentlyContinue | Select-Object -First 1
if ($cmd) { $npxCmd = $cmd.Source }
if (-not $npxCmd) { $npxCmd = Join-Path $env:ProgramFiles 'nodejs\npx.cmd' }
if (-not (Test-Path -LiteralPath $npxCmd)) {
    Write-Log "launch FAILED: npx.cmd not found at $npxCmd"
    if ($Show) { Write-Bad "npx.cmd not found at $npxCmd" }
    Exit-Start 1
}
Set-DcRemoteLaunchEnv
# Chrome profile for the device-verify link only. Cleared after the copy starts; the preload
# reads it and then drops it, so the shells the remote opens do not keep it.
$chromeSignIn = Set-DcChromeSignInEnv $Account
if ($chromeSignIn.Reason -eq 'ok') {
    Write-Log "account ${Account}: first sign-in link opens in Chrome profile $($chromeSignIn.Profile)"
} elseif ($chromeSignIn.Reason -eq 'bad-json' -or $chromeSignIn.Reason -eq 'bad-profile' -or $chromeSignIn.Reason -eq 'no-chrome') {
    Write-Log "account ${Account}: chrome-profiles.json not used ($($chromeSignIn.Reason)); sign-in link uses the default browser"
}
# Node reads a backslash inside a quoted NODE_OPTIONS value as an escape, so the path uses forward slashes.
$preload = (Join-Path $PSScriptRoot 'dc-home-preload.cjs') -replace '\\', '/'
$userNodeOptions = "$env:NODE_OPTIONS"
$env:WORKSTATION_DC_NODE_OPTIONS_ORIG = $userNodeOptions
$env:NODE_OPTIONS = ("$userNodeOptions --require `"$preload`"").Trim()
$env:WORKSTATION_DC_HOME_DIR = $prep.Home
try {
    $p = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\cmd.exe') `
        -ArgumentList @('/d', '/c', "set WORKSTATION_DC_ACCOUNT=$Account&&", 'npx.cmd', '--yes', '@wonderwhy-er/desktop-commander@latest', 'remote') `
        -WorkingDirectory (Split-Path $npxCmd -Parent) `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err -ErrorAction Stop
    Write-DcPidFile $Account $p.Id
    Write-Log ("account ${Account}: launched pid $($p.Id), home $($prep.Home)")
} catch {
    Write-Log ("launch FAILED: {0}" -f $_.Exception.Message)
    if ($Show) { Write-Bad $_.Exception.Message }
    Exit-Start 1
} finally {
    Clear-DcChromeSignInEnv
}
# The copy is visible now (its outer cmd carries the account marker), so a second Start sees it: release the lock.
Exit-DcStartLock $script:lock
$script:lock = $null
if ($Show) {
    if ($chromeSignIn.Reason -eq 'ok') {
        Write-Host "  sign-in link, when one is shown, opens in Chrome profile $($chromeSignIn.Profile)" -ForegroundColor DarkGray
    } elseif ($chromeSignIn.Reason -eq 'bad-json' -or $chromeSignIn.Reason -eq 'bad-profile' -or $chromeSignIn.Reason -eq 'no-chrome') {
        Write-Host "  chrome-profiles.json was not used ($($chromeSignIn.Reason)); the sign-in link opens in the default browser" -ForegroundColor Yellow
    }
    Write-Ok "started for $Account (pid $($p.Id)); waiting for Online..."
    $ok = $false
    # A first sign-in waits for the browser, so give it longer, and show the sign-in link from the log.
    $waitS = 12; if ($prep.FirstSignIn) { $waitS = 180 }
    $shown = @{}
    for ($i = 0; $i -lt $waitS; $i++) {
        Start-Sleep -Seconds 1
        $text = if (Test-Path $out) { "$(Get-Content $out -Raw -ErrorAction SilentlyContinue)" } else { '' }
        foreach ($ln in @($text -split "`r?`n")) {
            if ($ln -notmatch 'https?://\S+' -or $ln -match '(?i)connecting to') { continue }
            $url = $Matches[0]
            if ($ln -notmatch '(?i)auth|sign|log ?in|device|code|verif|open' -or $shown.ContainsKey($url)) { continue }
            $shown[$url] = $true
            Write-Host "  sign-in link: $url" -ForegroundColor Yellow
        }
        if ($text -match 'Status: Online|Device ready|Remote is connected') {
            $ok = $true; break
        }
        if ((Test-Path $err) -and ((Get-Content $err -Raw -ErrorAction SilentlyContinue) -match 'Error|FAILED|Cannot find')) { break }
    }
    if ($ok) { Write-Ok "Desktop Commander remote is online for $Account ($env:COMPUTERNAME). One copy serves all chats of this account." }
    else { Write-Off "started in the background; check $out if it does not come online" }
}
Wait-Close
exit 0
