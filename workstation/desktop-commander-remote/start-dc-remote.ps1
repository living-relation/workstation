#Requires -Version 5.1
# Manual Start. One shortcut per account, no sign-in item. Does not launch or remove the desktop app.
#   1. Stop stale or duplicate phone-remote copies (keep the one healthy copy).
#   2. Say the healthy copy is already online when it serves -Account; otherwise stop it and point
#      <home>\.desktop-commander-device at that account's folder (dc-remote-lib.ps1, Switch-DcSignInAccount).
#   3. Start exactly one phone remote.
# On Windows the remote command is: npx.cmd @wonderwhy-er/desktop-commander@latest remote
# The Desktop Commander MCP plugin is separate. Claude starts that itself.
# The shortcut passes -Show. Logs: %LOCALAPPDATA%\Workstation\desktop-commander-remote
# -Account picks whose sign-in the remote uses (one Start shortcut per account; D-2026-11-30-dc-account-shortcuts).
# Starting another account stops the running copy first. A first start for an account prints a sign-in link.
param([switch]$Show, [switch]$NoPause, [string]$Account = 'personal')
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'dc-remote-lib.ps1')

$dir = Join-Path $env:LOCALAPPDATA 'Workstation\desktop-commander-remote'
if (-not $env:WORKSTATION_FAKE_PROCS) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
$log = Join-Path $dir 'start-dc-remote.log'

function Write-Log([string]$msg) {
    if ($env:WORKSTATION_FAKE_PROCS) { return }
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

if ($Show) {
    Write-Host ''
    Write-Host '==== Start Desktop Commander ====' -ForegroundColor Cyan
    Write-Host 'one copy serves all chats'
}

if (-not (Test-DcAccountName $Account)) {
    Write-Log "refused account name '$Account'"
    if ($Show) { Write-Bad "account name '$Account' is not allowed (a-z, 0-9 and '-', up to 32)" }
    Wait-Close
    exit 1
}
if ($Show) { Write-Host "account: $Account" }

$rows = @(Get-DcRemoteRows)
$keep = Get-DcRemoteKeep $rows
foreach ($extra in @(Get-DcRemoteStopList $rows)) {
    Write-Log ("stop leftover pid $($extra.Pid) $($extra.Verdict)")
    if ($Show) { Write-Off "stopped leftover pid $($extra.Pid) ($($extra.Verdict))" }
    if (-not $env:WORKSTATION_FAKE_PROCS) { Stop-TrackedPid (Get-DcStopPid $extra) | Out-Null }
}
# A real (not yet split) sign-in folder holds the default account.
$signIn = Get-DcSignInState
if ($keep -and $signIn.Account -eq $Account) {
    Write-Log ("already online pid $($keep.Pid) account $Account")
    if ($Show) { Write-Ok "already online for $Account (pid $($keep.Pid)). One copy serves all chats." }
    Wait-Close
    exit 0
}
if ($keep) {
    Write-Log ("stop pid $($keep.Pid) (account '$($signIn.Account)') to switch to $Account")
    if ($Show) { Write-Off "stopped the copy for '$($signIn.Account)' (pid $($keep.Pid)) to switch to $Account" }
    if (-not $env:WORKSTATION_FAKE_PROCS) {
        Stop-TrackedPid (Get-DcStopPid $keep) | Out-Null
        Start-Sleep -Seconds 2
    }
}
if ($env:WORKSTATION_FAKE_PROCS -and -not $env:WORKSTATION_DC_HOME) {
    # Test runs never touch the real sign-in folder.
    $sw = [pscustomobject]@{ Ok = $true; Message = 'test run: sign-in folder left alone'; Moved = $false; Created = $false }
} else { $sw = Switch-DcSignInAccount $Account }
Write-Log ("account ${Account}: $($sw.Message)" + $(if ($sw.Moved) { ' (moved the old sign-in folder to the default account)' } else { '' }))
if (-not $sw.Ok) {
    if ($Show) { Write-Bad $sw.Message }
    Wait-Close
    exit 1
}
if ($Show) {
    if ($sw.Moved) { Write-Off "kept the existing sign-in as the $($script:DcDefaultAccount) account" }
    if ($sw.Created) { Write-Host "  First start for ${Account}: open the sign-in link shown below and sign in to that account." -ForegroundColor Yellow }
}

$npxCmd = $null
$cmd = Get-Command npx.cmd -ErrorAction SilentlyContinue | Select-Object -First 1
if ($cmd) { $npxCmd = $cmd.Source }
if (-not $npxCmd) { $npxCmd = Join-Path $env:ProgramFiles 'nodejs\npx.cmd' }
if (-not (Test-Path -LiteralPath $npxCmd)) {
    Write-Log "launch FAILED: npx.cmd not found at $npxCmd"
    if ($Show) { Write-Bad "npx.cmd not found at $npxCmd" }
    Wait-Close
    exit 1
}
$out = Join-Path $dir 'remote.out.log'
$err = Join-Path $dir 'remote.err.log'
Set-DcRemoteLaunchEnv
try {
    $p = Start-Process -FilePath (Join-Path $env:SystemRoot 'System32\cmd.exe') `
        -ArgumentList @('/c', 'npx.cmd', '--yes', '@wonderwhy-er/desktop-commander@latest', 'remote') `
        -WorkingDirectory (Split-Path $npxCmd -Parent) `
        -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput $out -RedirectStandardError $err -ErrorAction Stop
    Write-Log ("launched pid $($p.Id)")
    if ($Show) {
        Write-Ok "started (pid $($p.Id)); waiting for Online..."
        $ok = $false
        # A first sign-in waits for the browser, so give it longer, and show the sign-in link from the log.
        $waitS = 12; if ($sw.Created) { $waitS = 180 }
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
        if ($ok) { Write-Ok "Desktop Commander remote is online for $Account ($env:COMPUTERNAME). One copy serves all chats." }
        else { Write-Off 'started in the background; check remote.out.log if it does not come online' }
    }
} catch {
    Write-Log ("launch FAILED: {0}" -f $_.Exception.Message)
    if ($Show) { Write-Bad $_.Exception.Message }
    Wait-Close
    exit 1
}
Wait-Close
exit 0
