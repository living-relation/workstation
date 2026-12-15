# Shared rules for the Desktop Commander phone remote. Dot-source only.
# One remote per account; the accounts run side by side (D-2026-12-03-dc-accounts-side-by-side).
# Each copy serves every chat and project of its account. Manual start only.
# Windows PowerShell 5.1, ASCII only.
# On Windows one copy is a chain: cmd -> npx node -> cmd -> node remote.
# That chain is one copy. The wrappers are not extra copies.
# A copy is healthy when the remote's parent is alive AND its console is alive.
# Leave a working copy alone. Offer to stop a copy whose terminal is gone,
# or an extra copy when an account has more than one remote running (keep its newest).
# Stopping uses taskkill /T on that copy's own outer cmd, never on a wrapper
# of the copy we are keeping. Claude's Desktop Commander plugin (no remote
# argument) is not a copy.

function Get-TrackedProcesses {
    if ($env:WORKSTATION_FAKE_PROCS) {
        if ($env:WORKSTATION_FAKE_PROCS -eq 'none') { return @() }
        # Windows PowerShell 5.1 returns a JSON array as one object; the ForEach-Object unrolls it.
        try { $parsed = $env:WORKSTATION_FAKE_PROCS | ConvertFrom-Json; return @($parsed | ForEach-Object { $_ }) } catch { return @() }
    }
    if (-not (Get-Command Get-CimInstance -ErrorAction SilentlyContinue)) { return @() }
    return @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
}

function Test-DcRemoteCommand([string]$Cmd) {
    if (-not $Cmd) { return $false }
    # The launcher, status, and orphan tools mention the script names. They are not the remote.
    if ($Cmd -match 'start-dc-remote|stop-dc-remote|dc-remote-status|dc-remote-lib|kill-orphans') { return $false }
    if ($Cmd -notmatch 'desktop-commander') { return $false }
    # The Claude plugin's MCP server has no remote argument. Leave it alone.
    return [bool]($Cmd -match '(^|[\s''"=])remote([\s''"]|$)')
}

function Get-ProcStartTime($Proc) {
    $raw = $null
    foreach ($name in @('CreationDate', 'StartTime')) {
        if ($Proc.PSObject.Properties.Name -contains $name -and $Proc.$name) { $raw = $Proc.$name; break }
    }
    if (-not $raw) { return [datetime]::MinValue }
    try { return [datetime]$raw } catch { return [datetime]::MinValue }
}

function Test-ParentAlive($Proc, $Procs) {
    $pp = 0
    try { $pp = [int]$Proc.ParentProcessId } catch { return $false }
    if ($pp -le 0) { return $false }
    return [bool]@($Procs | Where-Object { [int]$_.ProcessId -eq $pp }).Count
}

function Test-ConsoleAlive($Proc, $Procs) {
    if ($Proc.PSObject.Properties.Name -contains 'HasConsole') { return [bool]$Proc.HasConsole }
    $id = [int]$Proc.ProcessId
    foreach ($p in @($Procs)) {
        if ([int]$p.ParentProcessId -eq $id -and "$($p.Name)" -match '^(conhost|OpenConsole)(\.exe)?$') { return $true }
    }
    $terminal = '^(conhost|OpenConsole|WindowsTerminal|wt|cmd|powershell|pwsh|claude|Claude)(\.exe)?$'
    $cur = $Proc
    for ($i = 0; $i -lt 8; $i++) {
        $pp = 0
        try { $pp = [int]$cur.ParentProcessId } catch { return $false }
        if ($pp -le 0 -or $pp -eq $id) { return $false }
        $parent = @($Procs | Where-Object { [int]$_.ProcessId -eq $pp }) | Select-Object -First 1
        if (-not $parent) { return $false }
        if ("$($parent.Name)" -match $terminal) { return $true }
        $cur = $parent
    }
    return $false
}

function Get-DcProcIndex($Procs) {
    $byId = @{}
    $kids = @{}
    foreach ($p in @($Procs)) {
        $id = 0
        try { $id = [int]$p.ProcessId } catch { continue }
        if ($id -le 0) { continue }
        $byId["$id"] = $p
        $pp = 0
        try { $pp = [int]$p.ParentProcessId } catch { $pp = 0 }
        $pk = "$pp"
        if (-not $kids.ContainsKey($pk)) { $kids[$pk] = New-Object System.Collections.Generic.List[string] }
        [void]$kids[$pk].Add("$id")
    }
    return @{ ById = $byId; Kids = $kids }
}

# Descendant process ids (not including StartId). Keys are strings.
function Get-DcDescendantIds([int]$StartId, $Kids) {
    $seen = @{}
    $pending = New-Object System.Collections.Generic.List[string]
    [void]$pending.Add("$StartId")
    $i = 0
    $guard = 0
    while ($i -lt $pending.Count -and $guard -lt 10000) {
        $guard++
        $id = $pending[$i]
        $i++
        if (-not $Kids.ContainsKey($id)) { continue }
        foreach ($c in @($Kids[$id])) {
            $ck = "$c"
            if ($ck -eq "$StartId" -or $seen.ContainsKey($ck)) { continue }
            $seen[$ck] = $true
            [void]$pending.Add($ck)
        }
    }
    return $seen
}

# A candidate with another candidate under it is a wrapper, not its own copy.
function Get-DcLeafProcs($Candidates, $Index) {
    $ids = @($Candidates | ForEach-Object { "$([int]$_.ProcessId)" })
    $leaves = @()
    foreach ($c in @($Candidates)) {
        $id = "$([int]$c.ProcessId)"
        $desc = Get-DcDescendantIds ([int]$id) $Index.Kids
        $child = $false
        foreach ($other in $ids) {
            if ($other -ne $id -and $desc.ContainsKey($other)) { $child = $true; break }
        }
        if (-not $child) { $leaves += $c }
    }
    return @($leaves)
}

# Outer cmd of this copy only. Does not climb into another copy or into Claude.
function Get-DcChainRootId([int]$LeafId, $Index, [string[]]$LeafIds) {
    $root = $LeafId
    $cur = "$LeafId"
    for ($n = 0; $n -lt 8; $n++) {
        $proc = $Index.ById[$cur]
        if (-not $proc) { break }
        $pp = 0
        try { $pp = [int]$proc.ParentProcessId } catch { break }
        if ($pp -le 0 -or "$pp" -eq $cur) { break }
        $parent = $Index.ById["$pp"]
        if (-not $parent) { break }
        $pname = "$($parent.Name)"
        $isCmd = $pname -match '^(cmd|npx)(\.exe)?$'
        $isNode = $pname -match '^node(\.exe)?$'
        if (-not $isCmd -and -not $isNode) { break }
        if ($isNode -and -not (Test-DcRemoteCommand "$($parent.CommandLine)")) { break }
        $desc = Get-DcDescendantIds $pp $Index.Kids
        $foreign = $false
        foreach ($lid in @($LeafIds)) {
            if ($lid -and $lid -ne "$LeafId" -and $desc.ContainsKey($lid)) { $foreign = $true; break }
        }
        if ($foreign) { break }
        $root = $pp
        $cur = "$pp"
    }
    return [int]$root
}

# One row per copy. Account: from the WORKSTATION_DC_ACCOUNT marker on the copy's chain; a copy without it was
# started outside the shortcuts (Outside) and signs in as -OutsideAccount (see Get-DcOutsideAccount).
# Verdicts are per account: the newest healthy copy of each account is online, other healthy copies of that
# account are duplicates, and copies with a dead parent or console are stale.
function Get-DcRemoteRows {
    param($Procs, [string]$OutsideAccount = $null)
    if ($null -eq $Procs) { $Procs = @(Get-TrackedProcesses) }
    $outsideKnown = $PSBoundParameters.ContainsKey('OutsideAccount')
    $index = Get-DcProcIndex $Procs
    $cands = @($Procs | Where-Object { Test-DcRemoteCommand "$($_.CommandLine)" })
    $leaves = @(Get-DcLeafProcs $cands $index)
    $leafIds = @($leaves | ForEach-Object { "$([int]$_.ProcessId)" })
    $ordered = @($leaves | Sort-Object @{ Expression = { Get-ProcStartTime $_ } }, @{ Expression = { [int]$_.ProcessId } })
    $rows = @()
    foreach ($p in $ordered) {
        $parentOk = Test-ParentAlive $p $Procs
        $consoleOk = Test-ConsoleAlive $p $Procs
        $healthy = $parentOk -and $consoleOk
        $leafPid = [int]$p.ProcessId
        $stopPid = Get-DcChainRootId $leafPid $index $leafIds
        $acct = ''
        $cur = "$leafPid"
        for ($n = 0; $n -lt 10 -and $cur; $n++) {
            $proc = $index.ById[$cur]
            if (-not $proc) { break }
            $acct = Get-DcAccountFromCommand "$($proc.CommandLine)"
            if ($acct -or $cur -eq "$stopPid") { break }
            $cur = "$([int]$proc.ParentProcessId)"
        }
        $outside = -not $acct
        if ($outside) {
            if (-not $outsideKnown) { $OutsideAccount = Get-DcOutsideAccount; $outsideKnown = $true }
            $acct = "$OutsideAccount"
        }
        $rows += [pscustomobject]@{
            Pid          = $leafPid
            StopPid      = $stopPid
            Account      = $acct
            Outside      = [bool]$outside
            Name         = "$($p.Name)"
            CommandLine  = "$($p.CommandLine)"
            StartTime    = Get-ProcStartTime $p
            ParentAlive  = [bool]$parentOk
            ConsoleAlive = [bool]$consoleOk
            Healthy      = [bool]$healthy
        }
    }
    foreach ($grp in @($rows | Group-Object -Property Account)) {
        $g = @($grp.Group)
        $newestId = [int]$g[-1].Pid
        $keepId = 0
        $healthyRows = @($g | Where-Object { $_.Healthy })
        if ($healthyRows.Count) { $keepId = [int]$healthyRows[-1].Pid }
        foreach ($r in $g) {
            $verdict = 'stale'
            if ($keepId -and $r.Pid -eq $keepId) { $verdict = 'online' }
            elseif ($r.Healthy) { $verdict = 'duplicate' }
            $r | Add-Member -NotePropertyName Newest -NotePropertyValue ($r.Pid -eq $newestId) -Force
            $r | Add-Member -NotePropertyName Copies -NotePropertyValue $g.Count -Force
            $r | Add-Member -NotePropertyName Keep -NotePropertyValue ($verdict -eq 'online') -Force
            $r | Add-Member -NotePropertyName Verdict -NotePropertyValue $verdict -Force
        }
    }
    return @($rows)
}

function Get-DcRemoteKeep($Rows) {
    $hit = @($Rows | Where-Object { $_.Keep }) | Select-Object -First 1
    return $hit
}

# taskkill /T target: the outer cmd of this copy, or the remote itself when it has no chain.
function Get-DcStopPid($Row) {
    if ($null -eq $Row) { return 0 }
    if ($Row.PSObject.Properties.Name -contains 'StopPid') {
        $n = 0
        try { $n = [int]$Row.StopPid } catch { $n = 0 }
        if ($n -gt 0) { return $n }
    }
    try { return [int]$Row.Pid } catch { return 0 }
}

# Leftovers: every copy except the one healthy newest copy of each account.
function Get-DcRemoteStopList($Rows) {
    return @($Rows | Where-Object { -not $_.Keep })
}

function Stop-TrackedPid([int]$ProcId) {
    if ($ProcId -le 0) { return $false }
    if ($env:WORKSTATION_FAKE_PROCS) { return $false }
    if (Get-Command taskkill.exe -ErrorAction SilentlyContinue) {
        & taskkill.exe /T /F /PID $ProcId 2>&1 | Out-Null
    }
    try { Stop-Process -Id $ProcId -Force -ErrorAction Stop; return $true } catch { return -not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue) }
}

# The remote's shell tools start Windows PowerShell 5.1. When the launcher was started from a PowerShell 7 window,
# PSModulePath still lists the PowerShell 7 module folders, and 5.1 then loses built-in commands (for example
# Import-PowerShellDataFile) and cannot load the profile. Keep the Windows PowerShell folders first, drop the
# PowerShell 7 ones, keep any other folder (vendor modules). Pure: inputs in, string out (';' separated).
function Get-DcRemoteCleanModulePath([string]$Current, [string]$MyDocs, [string]$SystemRoot, [string]$ProgramFiles) {
    $want = @()
    # String joins, not Join-Path, so the tests give the same Windows paths when they run on Linux.
    if ($MyDocs) { $want += ($MyDocs.TrimEnd('\') + '\WindowsPowerShell\Modules') }
    if ($ProgramFiles) { $want += ($ProgramFiles.TrimEnd('\') + '\WindowsPowerShell\Modules') }
    if ($SystemRoot) { $want += ($SystemRoot.TrimEnd('\') + '\system32\WindowsPowerShell\v1.0\Modules') }
    $out = New-Object System.Collections.Generic.List[string]
    foreach ($p in @($want + @("$Current" -split ';'))) {
        $t = "$p".Trim().TrimEnd('\')
        if (-not $t) { continue }
        if ($t -match '(?i)\\PowerShell\\Modules$|\\PowerShell\\7[^\\]*(\\|$)|powershell_7') { continue }
        if (@($out | Where-Object { $_ -ieq $t }).Count -eq 0) { $out.Add($t) }
    }
    return ($out -join ';')
}

# Run just before the launcher starts the remote: clean PSModulePath (above) and take the shared cache folders
# (UV_CACHE_DIR, npm_config_cache) from the user's saved settings, so a window opened before they were set still
# hands the right ones to the remote and the tools it starts.
function Set-DcRemoteLaunchEnv {
    $env:PSModulePath = Get-DcRemoteCleanModulePath $env:PSModulePath ([Environment]::GetFolderPath('MyDocuments')) $env:SystemRoot $env:ProgramFiles
    foreach ($n in @('UV_CACHE_DIR', 'npm_config_cache')) {
        $v = [Environment]::GetEnvironmentVariable($n, 'User')
        if ($v) { Set-Item -Path "Env:$n" -Value $v }
    }
}


# ---- Accounts side by side (D-2026-12-03-dc-accounts-side-by-side) ----
# Each account's remote is its own copy with its own home. Desktop Commander reads its sign-in from
# os.homedir()\.desktop-commander-device. start-dc-remote.ps1 starts the remote with NODE_OPTIONS=--require
# dc-home-preload.cjs, which makes os.homedir() return the account home in the remote process only, and
# then gives the tool server and every shell it opens the real home and environment back.
# Account home: <state>\accounts\<account>\home (state = %LOCALAPPDATA%\Workstation\desktop-commander-remote).
#   .desktop-commander-device  -> junction to <user home>\.desktop-commander-device-<account> (the real sign-in)
#   .claude-server-commander, .claude-server-commander-logs, .desktop-commander -> junctions to the user's own
#   folders, so both accounts keep the same tool settings.
# The outer cmd of each copy carries WORKSTATION_DC_ACCOUNT=<account> on its command line; that names the copy.
# A copy without it was started outside the shortcuts; it uses <user home>\.desktop-commander-device, which
# stays as it is (a junction to the personal sign-in after D-2026-11-30-dc-account-shortcuts).
# A junction is only ever removed as a link, never recursively. A real sign-in folder is never deleted.
$script:DcSignInLeaf = '.desktop-commander-device'
$script:DcDefaultAccount = 'personal'
$script:DcSharedHomeItems = @('.claude-server-commander', '.claude-server-commander-logs', '.desktop-commander')
$script:DcStartingSeconds = 180

# Real user home. WORKSTATION_DC_HOME is a test override.
function Get-DcDeviceHome {
    if ($env:WORKSTATION_DC_HOME) { return $env:WORKSTATION_DC_HOME }
    if ($env:USERPROFILE) { return $env:USERPROFILE }
    return [Environment]::GetFolderPath('UserProfile')
}

# Runtime folder (logs, account homes, pid files, locks). WORKSTATION_DC_STATE is a test override.
function Get-DcStateDir {
    if ($env:WORKSTATION_DC_STATE) { return $env:WORKSTATION_DC_STATE }
    return (Join-Path $env:LOCALAPPDATA 'Workstation\desktop-commander-remote')
}

function Test-DcAccountName([string]$Name) {
    return [bool]($Name -cmatch '^[a-z0-9][a-z0-9-]{0,31}$')
}

# The real sign-in folder of an account (unchanged since D-2026-11-30-dc-account-shortcuts).
function Get-DcAccountFolder([string]$HomeDir, [string]$Account) {
    return (Join-Path $HomeDir ($script:DcSignInLeaf + '-' + $Account))
}

function Get-DcAccountDir([string]$Account, [string]$StateDir = (Get-DcStateDir)) {
    return (Join-Path (Join-Path $StateDir 'accounts') $Account)
}

function Get-DcAccountHome([string]$Account, [string]$StateDir = (Get-DcStateDir)) {
    return (Join-Path (Get-DcAccountDir $Account $StateDir) 'home')
}

# The account named on a command line by the launcher's marker, or ''.
function Get-DcAccountFromCommand([string]$Cmd) {
    if ("$Cmd" -cmatch 'WORKSTATION_DC_ACCOUNT=([a-z0-9][a-z0-9-]{0,31})(?![a-z0-9-])') { return $Matches[1] }
    return ''
}

# Kind: none, folder (a real folder: never split, it holds the default account),
# link (a junction to <home>\.desktop-commander-device-<account>), other (a link anywhere else).
function Get-DcSignInState([string]$HomeDir = (Get-DcDeviceHome)) {
    $path = Join-Path $HomeDir $script:DcSignInLeaf
    $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if (-not $item) { return [pscustomobject]@{ Kind = 'none'; Account = ''; Path = $path; Target = '' } }
    if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        return [pscustomobject]@{ Kind = 'folder'; Account = $script:DcDefaultAccount; Path = $path; Target = '' }
    }
    $target = "$(@($item.Target)[0])"
    $leaf = if ($target) { Split-Path $target -Leaf } else { '' }
    $prefix = $script:DcSignInLeaf + '-'
    $sameHome = $target -and ([IO.Path]::GetFullPath((Split-Path $target -Parent)).TrimEnd('\') -ieq [IO.Path]::GetFullPath($HomeDir).TrimEnd('\'))
    if ($sameHome -and $leaf.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
        $acct = $leaf.Substring($prefix.Length)
        if (Test-DcAccountName $acct) { return [pscustomobject]@{ Kind = 'link'; Account = $acct; Path = $path; Target = $target } }
    }
    return [pscustomobject]@{ Kind = 'other'; Account = ''; Path = $path; Target = $target }
}

# Account a copy started outside the shortcuts signs in as: whatever <home>\.desktop-commander-device holds.
# none: a plain remote would make a new real folder there, which counts as the default account. other: unknown ('').
function Get-DcOutsideAccount([string]$HomeDir = (Get-DcDeviceHome)) {
    $st = Get-DcSignInState $HomeDir
    switch ($st.Kind) {
        'link' { return $st.Account }
        'other' { return '' }
        default { return $script:DcDefaultAccount }
    }
}

# Removes a junction or symlink itself. Refuses a real folder. Never recursive.
function Remove-DcLinkOnly([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (-not $item) { return $true }
    if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    [IO.Directory]::Delete($Path, $false)
    return -not (Test-Path -LiteralPath $Path)
}

# Makes $Path a junction to $Target. A link elsewhere is replaced; a real folder or file is refused (never deleted).
function Set-DcJunction([string]$Path, [string]$Target) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($item) {
        if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return "$Path is a real folder or file; nothing was changed" }
        $now = "$(@($item.Target)[0])"
        if ($now -and ([IO.Path]::GetFullPath($now).TrimEnd('\') -ieq [IO.Path]::GetFullPath($Target).TrimEnd('\'))) { return '' }
        if (-not (Remove-DcLinkOnly $Path)) { return "could not remove the link $Path" }
    }
    try { New-Item -ItemType Junction -Path $Path -Target $Target -ErrorAction Stop | Out-Null } catch {
        return "could not link $Path to ${Target}: $($_.Exception.Message)"
    }
    return ''
}

# Builds the account home (see the header of this section). Safe to run on every Start.
# One-time migration: a real, never-split <home>\.desktop-commander-device holds the default account; when the
# default account is started it is moved to <home>\.desktop-commander-device-personal and the old path becomes
# a junction to it (the caller makes sure no copy outside the shortcuts is using it).
# Returns Ok, Message, Moved, Created (new sign-in folder), FirstSignIn (no device.json yet), Home.
function Initialize-DcAccountHome([string]$Account, [string]$HomeDir = (Get-DcDeviceHome), [string]$StateDir = (Get-DcStateDir)) {
    $res = [pscustomobject]@{ Ok = $false; Message = ''; Moved = $false; Created = $false; FirstSignIn = $false; Home = '' }
    if (-not (Test-DcAccountName $Account)) { $res.Message = "account name '$Account' is not allowed (a-z, 0-9 and '-', up to 32)"; return $res }
    $signIn = Get-DcAccountFolder $HomeDir $Account
    $legacy = Get-DcSignInState $HomeDir
    if ($legacy.Kind -eq 'folder' -and $Account -eq $script:DcDefaultAccount) {
        if (Test-Path -LiteralPath $signIn) {
            $res.Message = "$($legacy.Path) is a real folder and $signIn already exists. Nothing was changed; move one of them by hand."
            return $res
        }
        try { Move-Item -LiteralPath $legacy.Path -Destination $signIn -ErrorAction Stop } catch {
            $res.Message = "could not move $($legacy.Path) to ${signIn}: $($_.Exception.Message)"; return $res
        }
        $res.Moved = $true
        $e = Set-DcJunction $legacy.Path $signIn
        if ($e) { $res.Message = $e; return $res }
    }
    if (-not (Test-Path -LiteralPath $signIn)) {
        New-Item -ItemType Directory -Path $signIn -Force | Out-Null
        $res.Created = $true
    }
    $res.FirstSignIn = -not (Test-Path -LiteralPath (Join-Path $signIn 'device.json'))
    $acctHome = Get-DcAccountHome $Account $StateDir
    New-Item -ItemType Directory -Path $acctHome -Force | Out-Null
    $e = Set-DcJunction (Join-Path $acctHome $script:DcSignInLeaf) $signIn
    if ($e) { $res.Message = $e; return $res }
    foreach ($leaf in $script:DcSharedHomeItems) {
        $real = Join-Path $HomeDir $leaf
        # The settings folder is made in the real home first, so both accounts share one.
        if ($leaf -eq '.claude-server-commander' -and -not (Test-Path -LiteralPath $real)) { New-Item -ItemType Directory -Path $real -Force | Out-Null }
        if (-not (Test-Path -LiteralPath $real -PathType Container)) { continue }
        $e = Set-DcJunction (Join-Path $acctHome $leaf) $real
        if ($e) { $res.Message = $e; return $res }
    }
    $res.Ok = $true
    $res.Home = $acctHome
    $res.Message = "account home ready for $Account"
    return $res
}

# Every account with a sign-in folder, plus personal and work, plus any account seen running. Sorted, unique.
function Get-DcKnownAccounts([string]$HomeDir = (Get-DcDeviceHome), $Rows = @()) {
    $set = @{ 'personal' = $true; 'work' = $true }
    $prefix = $script:DcSignInLeaf + '-'
    foreach ($d in @(Get-ChildItem -LiteralPath $HomeDir -Directory -Force -Filter ($prefix + '*') -ErrorAction SilentlyContinue)) {
        $a = $d.Name.Substring($prefix.Length)
        if (Test-DcAccountName $a) { $set[$a] = $true }
    }
    foreach ($r in @($Rows)) { if ($r.Account) { $set[$r.Account] = $true } }
    return @($set.Keys | Sort-Object)
}

# Device id and signed-in email of an account (email from the saved session token's payload). Read-only.
function Get-DcSignInInfo([string]$Folder) {
    $info = [pscustomobject]@{ SignedIn = $false; DeviceId = ''; Email = '' }
    $f = Join-Path $Folder 'device.json'
    if (-not (Test-Path -LiteralPath $f)) { return $info }
    try { $j = Get-Content -LiteralPath $f -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $info }
    if ($j.deviceId) { $info.DeviceId = "$($j.deviceId)" }
    $tok = ''
    if ($j.session -and $j.session.access_token) { $tok = "$($j.session.access_token)" }
    $info.SignedIn = [bool]$tok
    $parts = $tok -split '\.'
    if ($parts.Count -ge 2) {
        $b = $parts[1].Replace('-', '+').Replace('_', '/')
        switch ($b.Length % 4) { 2 { $b += '==' } 3 { $b += '=' } }
        try {
            $payload = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($b)) | ConvertFrom-Json
            if ($payload.email) { $info.Email = "$($payload.email)" }
        } catch { }
    }
    return $info
}

# ---- Pid file and start lock (one copy per account) ----
function Get-DcPidFile([string]$Account, [string]$StateDir = (Get-DcStateDir)) {
    return (Join-Path (Get-DcAccountDir $Account $StateDir) 'remote.pid')
}

# The pid file counts only while that pid is still a remote copy marked for this account. A pid that is gone,
# or was reused by another process, is Stale.
function Get-DcPidState([string]$Account, $Procs, [string]$StateDir = (Get-DcStateDir)) {
    $res = [pscustomobject]@{ Pid = 0; Valid = $false; Stale = $false; Started = [datetime]::MinValue }
    $f = Get-DcPidFile $Account $StateDir
    if (-not (Test-Path -LiteralPath $f)) { return $res }
    $raw = "$(Get-Content -LiteralPath $f -Raw -ErrorAction SilentlyContinue)".Trim() -split '\s+'
    $n = 0
    if (-not [int]::TryParse($raw[0], [ref]$n) -or $n -le 0) { $res.Stale = $true; return $res }
    $res.Pid = $n
    if ($raw.Count -ge 2) { try { $res.Started = [datetime]::Parse($raw[1], [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind) } catch { } }
    if ($null -eq $Procs) { $Procs = @(Get-TrackedProcesses) }
    $p = @($Procs | Where-Object { [int]$_.ProcessId -eq $n }) | Select-Object -First 1
    if ($p -and (Test-DcRemoteCommand "$($p.CommandLine)") -and (Get-DcAccountFromCommand "$($p.CommandLine)") -eq $Account) { $res.Valid = $true }
    else { $res.Stale = $true }
    return $res
}

function Write-DcPidFile([string]$Account, [int]$ProcId, [string]$StateDir = (Get-DcStateDir)) {
    $f = Get-DcPidFile $Account $StateDir
    New-Item -ItemType Directory -Path (Split-Path $f -Parent) -Force | Out-Null
    Set-Content -LiteralPath $f -Value ("{0} {1}" -f $ProcId, (Get-Date).ToString('o')) -Encoding ASCII
}

function Remove-DcPidFile([string]$Account, [string]$StateDir = (Get-DcStateDir)) {
    Remove-Item -LiteralPath (Get-DcPidFile $Account $StateDir) -Force -ErrorAction SilentlyContinue
}

# Per-account start lock: an exclusive open of <account>\start.lock. Two Starts of the same account at the same
# moment: the second waits here, then sees the first one's copy. Returns the open stream, or $null on time-out.
function Enter-DcStartLock([string]$Account, [int]$TimeoutSeconds = 30, [string]$StateDir = (Get-DcStateDir)) {
    $dir = Get-DcAccountDir $Account $StateDir
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    $f = Join-Path $dir 'start.lock'
    $until = (Get-Date).AddSeconds($TimeoutSeconds)
    while ($true) {
        try { return [IO.File]::Open($f, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None) } catch { }
        if ((Get-Date) -ge $until) { return $null }
        Start-Sleep -Milliseconds 250
    }
}

function Exit-DcStartLock($Lock) {
    if ($Lock) { try { $Lock.Dispose() } catch { } }
}

# What Start does for -Account, given the rows. Pure, so the tests can drive it.
# Action: refuse-outside (a copy started outside the shortcuts already uses this sign-in), online, starting
# (launched less than DcStartingSeconds ago and not online yet), or start. Stop: this account's leftovers only.
function Get-DcStartPlan([string]$Account, $Rows, [datetime]$Now = (Get-Date), [bool]$LogOnline = $false) {
    $mine = @($Rows | Where-Object { $_.Account -eq $Account })
    $plan = [pscustomobject]@{ Action = 'start'; Row = $null; Stop = @() }
    $outside = @($mine | Where-Object { $_.Outside }) | Select-Object -Last 1
    if ($outside) { $plan.Action = 'refuse-outside'; $plan.Row = $outside; return $plan }
    $young = { param($r) ($r.StartTime -gt [datetime]::MinValue) -and (($Now - $r.StartTime).TotalSeconds -lt $script:DcStartingSeconds) }
    $keep = @($mine | Where-Object { $_.Keep }) | Select-Object -First 1
    # A copy that just started may not look healthy yet; never stop it, never start a second one.
    $fresh = @($mine | Where-Object { & $young $_ }) | Select-Object -Last 1
    if ($keep) {
        $plan.Row = $keep
        if ((& $young $keep) -and -not $LogOnline) { $plan.Action = 'starting' } else { $plan.Action = 'online' }
    } elseif ($fresh) {
        $plan.Row = $fresh; $plan.Action = 'starting'
    }
    $plan.Stop = @($mine | Where-Object { -not $_.Keep -and -not ($plan.Row -and $_.Pid -eq $plan.Row.Pid) })
    return $plan
}

# Every process in a copy's tree (its outer cmd and everything under it, including the tool server the remote
# starts). Stop kills the tree with taskkill /T, then stops any of these that are still there.
function Get-DcTreeIds($Row, $Procs) {
    $index = Get-DcProcIndex $Procs
    $root = Get-DcStopPid $Row
    $ids = @("$root") + @((Get-DcDescendantIds $root $index.Kids).Keys)
    return @($ids | ForEach-Object { [int]$_ } | Sort-Object -Unique)
}

function Stop-DcCopy($Row, $Procs) {
    if ($null -eq $Procs) { $Procs = @(Get-TrackedProcesses) }
    $tree = @(Get-DcTreeIds $Row $Procs)
    if ($env:WORKSTATION_FAKE_PROCS) { return $tree }
    Stop-TrackedPid (Get-DcStopPid $Row) | Out-Null
    # Anything left of the tree, only while the pid still has the same process name (a reused pid is left alone).
    $names = @{}
    foreach ($p in @($Procs)) { $names["$([int]$p.ProcessId)"] = ("$($p.Name)" -replace '\.exe$', '') }
    foreach ($id in $tree) {
        $live = Get-Process -Id $id -ErrorAction SilentlyContinue
        if ($live -and $live.ProcessName -ieq $names["$id"]) { try { Stop-Process -Id $id -Force -ErrorAction Stop } catch { } }
    }
    return $tree
}

# Optional Chrome profile for the first sign-in link (D-2026-12-15-dc-chrome-signin-profile).
# File: <state>\chrome-profiles.json, a map of account name to Chrome profile directory
# ("Default", "Profile 1"). The directory is the folder name, not a path. No file, no entry,
# a profile string that fails the check, or no chrome.exe: Start leaves the browser launch alone.
function Test-DcChromeProfileName([string]$Name) {
    if ([string]::IsNullOrEmpty($Name)) { return $false }
    if ($Name.Length -gt 64) { return $false }
    if ($Name -cnotmatch '^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$') { return $false }
    if ($Name.EndsWith(' ') -or $Name.EndsWith('.')) { return $false }
    if ($Name.Contains('..')) { return $false }
    return $true
}

function Test-DcChromeExePath([string]$Path) {
    if ([string]::IsNullOrEmpty($Path)) { return $false }
    if ($Path.Length -lt 12 -or $Path.Length -gt 300) { return $false }
    if ($Path -match '[\r\n\0''"`$&|;%^!]') { return $false }
    if ($Path.Contains('..')) { return $false }
    if ($Path -notmatch '(?i)[/\\]chrome\.exe$') { return $false }
    return $true
}

function Get-DcChromeProfilesFile([string]$StateDir = (Get-DcStateDir)) {
    return (Join-Path $StateDir 'chrome-profiles.json')
}

# Usual install folders, first hit wins. $Roots is for tests. Empty string when Chrome is not there.
function Get-DcChromeExe {
    param([string[]]$Roots)
    if ($PSBoundParameters.ContainsKey('Roots')) { $list = @($Roots) }
    else { $list = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) }
    foreach ($r in $list) {
        if (-not $r) { continue }
        $p = Join-Path $r 'Google\Chrome\Application\chrome.exe'
        if (-not (Test-DcChromeExePath $p)) { continue }
        if (Test-Path -LiteralPath $p -PathType Leaf) { return $p }
    }
    return ''
}

function Resolve-DcChromeSignInLaunch {
    param(
        [string]$Account,
        [string]$StateDir = (Get-DcStateDir),
        [string[]]$ChromeRoots
    )
    $box = { param($Reason) [pscustomobject]@{ Reason = $Reason; Exe = ''; Profile = '' } }
    if (-not (Test-DcAccountName $Account)) { return (& $box 'bad-account') }
    $path = Get-DcChromeProfilesFile $StateDir
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return (& $box 'no-file') }
    if ((Get-Item -LiteralPath $path -Force).Length -gt 65536) { return (& $box 'bad-json') }
    try {
        $raw = Get-Content -LiteralPath $path -Raw -Encoding UTF8
        if ($null -eq $raw -or "$raw".Trim() -eq '') { return (& $box 'bad-json') }
        $obj = $raw | ConvertFrom-Json
    } catch { return (& $box 'bad-json') }
    if ($null -eq $obj -or $obj -isnot [System.Management.Automation.PSCustomObject]) { return (& $box 'bad-json') }
    $prop = $obj.PSObject.Properties | Where-Object { $_.Name -ceq $Account } | Select-Object -First 1
    if (-not $prop) { return (& $box 'no-entry') }
    if ($prop.Value -isnot [string] -or -not (Test-DcChromeProfileName $prop.Value)) { return (& $box 'bad-profile') }
    if ($PSBoundParameters.ContainsKey('ChromeRoots')) { $exe = Get-DcChromeExe -Roots $ChromeRoots }
    else { $exe = Get-DcChromeExe }
    if (-not $exe) { return (& $box 'no-chrome') }
    return [pscustomobject]@{ Reason = 'ok'; Exe = $exe; Profile = $prop.Value }
}

function Clear-DcChromeSignInEnv {
    foreach ($n in @('WORKSTATION_DC_CHROME_EXE', 'WORKSTATION_DC_CHROME_PROFILE')) {
        if (Test-Path -LiteralPath "Env:$n") { Remove-Item -LiteralPath "Env:$n" }
    }
}

# Sets the two env vars the preload reads, or clears them. Never throws for a bad file.
function Set-DcChromeSignInEnv {
    param(
        [string]$Account,
        [string]$StateDir = (Get-DcStateDir),
        [string[]]$ChromeRoots
    )
    Clear-DcChromeSignInEnv
    if ($PSBoundParameters.ContainsKey('ChromeRoots')) {
        $launch = Resolve-DcChromeSignInLaunch -Account $Account -StateDir $StateDir -ChromeRoots $ChromeRoots
    } else {
        $launch = Resolve-DcChromeSignInLaunch -Account $Account -StateDir $StateDir
    }
    if ($launch.Reason -eq 'ok') {
        $env:WORKSTATION_DC_CHROME_EXE = $launch.Exe
        $env:WORKSTATION_DC_CHROME_PROFILE = $launch.Profile
    }
    return $launch
}
