#Requires -Version 5.1
# Manual Stop. Stops every Desktop Commander remote copy, all accounts (the Stop shortcut), or only -Account <name>.
# A copy started outside the shortcuts counts as the account whose sign-in it uses. Each copy's whole tree goes:
# taskkill /T on its outer cmd (npx wrapper, node remote, the tool server under it), then anything left of that
# tree. Removes the account's pid file. Does not add a sign-in item.
param([switch]$NoPause, [string]$Account = '')
$ErrorActionPreference = 'Continue'
. (Join-Path $PSScriptRoot 'dc-remote-lib.ps1')
$dir = Get-DcStateDir
$fake = [bool]$env:WORKSTATION_FAKE_PROCS
if (-not $fake) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
$log = Join-Path $dir 'start-dc-remote.log'

function Write-Log([string]$msg) {
    if ($fake) { return }
    Add-Content -Path $log -Value ("{0} stop: {1}" -f (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss.fffzzz'), $msg) -Encoding UTF8
}

Write-Host ''
Write-Host '==== Stop Desktop Commander ====' -ForegroundColor Cyan
if ($Account -and -not (Test-DcAccountName $Account)) {
    Write-Host "  account name '$Account' is not allowed (a-z, 0-9 and '-', up to 32)" -ForegroundColor Red
    exit 1
}
$procs = @(Get-TrackedProcesses)
$rows = @(Get-DcRemoteRows $procs)
if ($Account) { $rows = @($rows | Where-Object { $_.Account -eq $Account }) }
$what = if ($Account) { "for $Account" } else { '(all accounts)' }
if (-not $rows.Count) {
    Write-Host "  not running $what" -ForegroundColor DarkGray
    Write-Log "not running $what"
} else {
    foreach ($r in $rows) {
        $name = if ($r.Account) { $r.Account } else { 'unknown account' }
        if ($r.Outside) { $name += ', started outside the shortcuts' }
        $tree = @(Stop-DcCopy $r $procs)
        if ($fake) { Write-Host "  would stop pid $($r.Pid) ($name), tree $($tree -join ',')"; continue }
        $left = @($tree | Where-Object { Get-Process -Id $_ -ErrorAction SilentlyContinue })
        if (-not (Get-Process -Id $r.Pid -ErrorAction SilentlyContinue)) {
            Write-Host "  stopped pid $($r.Pid) ($name)" -ForegroundColor Green
            Write-Log "stopped pid $($r.Pid) ($name), tree $($tree -join ',')"
            if ($left.Count) { Write-Log "  pids still running after stop (reused or not ours): $($left -join ',')" }
        } else {
            Write-Host "  could not stop pid $($r.Pid) ($name)" -ForegroundColor Red
            Write-Log "FAILED pid $($r.Pid) ($name)"
        }
    }
}
if (-not $fake) {
    $accts = if ($Account) { @($Account) } else { @(Get-DcKnownAccounts (Get-DcDeviceHome) $rows) }
    foreach ($a in $accts) { if (-not (Get-DcPidState $a).Valid) { Remove-DcPidFile $a } }
}
Write-Host ''
if (-not $NoPause) {
    Write-Host 'Press any key to close...' -ForegroundColor DarkGray
    try { [void]$Host.UI.RawUI.ReadKey('NoEcho,IncludeKeyDown') } catch { [void](Read-Host) }
}
