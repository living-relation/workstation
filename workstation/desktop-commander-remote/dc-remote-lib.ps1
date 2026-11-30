# Shared rules for the Desktop Commander phone remote. Dot-source only.
# One remote per PC. It serves every chat and project. Manual start only.
# Windows PowerShell 5.1, ASCII only.
# On Windows one copy is a chain: cmd -> npx node -> cmd -> node remote.
# That chain is one copy. The wrappers are not extra copies.
# A copy is healthy when the remote's parent is alive AND its console is alive.
# Leave a working copy alone. Offer to stop a copy whose terminal is gone,
# or an extra copy when more than one remote is running (keep the newest).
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

function Get-DcRemoteRows {
    param($Procs)
    if ($null -eq $Procs) { $Procs = @(Get-TrackedProcesses) }
    $index = Get-DcProcIndex $Procs
    $cands = @($Procs | Where-Object { Test-DcRemoteCommand "$($_.CommandLine)" })
    $leaves = @(Get-DcLeafProcs $cands $index)
    $leafIds = @($leaves | ForEach-Object { "$([int]$_.ProcessId)" })
    $ordered = @($leaves | Sort-Object @{ Expression = { Get-ProcStartTime $_ } }, @{ Expression = { [int]$_.ProcessId } })
    $newestId = 0
    if ($ordered.Count) { $newestId = [int]$ordered[-1].ProcessId }
    $rows = @()
    foreach ($p in $ordered) {
        $parentOk = Test-ParentAlive $p $Procs
        $consoleOk = Test-ConsoleAlive $p $Procs
        $healthy = $parentOk -and $consoleOk
        $leafPid = [int]$p.ProcessId
        $rows += [pscustomobject]@{
            Pid          = $leafPid
            StopPid      = (Get-DcChainRootId $leafPid $index $leafIds)
            Name         = "$($p.Name)"
            CommandLine  = "$($p.CommandLine)"
            StartTime    = Get-ProcStartTime $p
            ParentAlive  = [bool]$parentOk
            ConsoleAlive = [bool]$consoleOk
            Healthy      = [bool]$healthy
            Newest       = ($leafPid -eq $newestId)
        }
    }
    $keepId = 0
    $healthyRows = @($rows | Where-Object { $_.Healthy })
    if ($healthyRows.Count) { $keepId = [int]$healthyRows[-1].Pid }
    foreach ($r in $rows) {
        $verdict = 'stale'
        if ($keepId -and $r.Pid -eq $keepId) { $verdict = 'online' }
        elseif ($r.Healthy) { $verdict = 'duplicate' }
        $r | Add-Member -NotePropertyName Keep -NotePropertyValue ($verdict -eq 'online') -Force
        $r | Add-Member -NotePropertyName Verdict -NotePropertyValue $verdict -Force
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

# Leftovers Start will stop: every copy except the one healthy newest copy.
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

# ---- Per-account sign-in folder (D-2026-11-30-dc-account-shortcuts) ----
# The remote keeps its sign-in in <home>\.desktop-commander-device (a fixed path in the Desktop Commander package).
# Each account gets <home>\.desktop-commander-device-<account>; the fixed path becomes a directory junction to it.
# A junction is only ever removed as a link, never recursively, so the account folder behind it stays intact.
$script:DcSignInLeaf = '.desktop-commander-device'
$script:DcDefaultAccount = 'personal'

# Home folder that holds the sign-in folder. WORKSTATION_DC_HOME is a test override.
function Get-DcDeviceHome {
    if ($env:WORKSTATION_DC_HOME) { return $env:WORKSTATION_DC_HOME }
    if ($env:USERPROFILE) { return $env:USERPROFILE }
    return [Environment]::GetFolderPath('UserProfile')
}

function Test-DcAccountName([string]$Name) {
    return [bool]($Name -cmatch '^[a-z0-9][a-z0-9-]{0,31}$')
}

function Get-DcAccountFolder([string]$HomeDir, [string]$Account) {
    return (Join-Path $HomeDir ($script:DcSignInLeaf + '-' + $Account))
}

# Kind: none (no sign-in folder), folder (a real folder: not split yet, it holds the default account),
# link (a junction to <home>\.desktop-commander-device-<account>), other (a link to anywhere else).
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

# Removes a junction or symlink itself. Refuses a real folder. Never recursive.
function Remove-DcLinkOnly([string]$Path) {
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (-not $item) { return $true }
    if (-not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { return $false }
    [IO.Directory]::Delete($Path, $false)
    return -not (Test-Path -LiteralPath $Path)
}

# Points <home>\.desktop-commander-device at the account's folder. The remote must already be stopped.
# First split on a PC: the real folder holds the default account's sign-in, so it is moved to that account's folder.
# Returns Ok, Message, Moved (the real folder was moved), Created (the account folder is new: first sign-in).
function Switch-DcSignInAccount([string]$Account, [string]$HomeDir = (Get-DcDeviceHome)) {
    $res = [pscustomobject]@{ Ok = $false; Message = ''; Moved = $false; Created = $false }
    if (-not (Test-DcAccountName $Account)) { $res.Message = "account name '$Account' is not allowed (a-z, 0-9 and '-', up to 32)"; return $res }
    $state = Get-DcSignInState $HomeDir
    $dest = Get-DcAccountFolder $HomeDir $Account
    if ($state.Kind -eq 'link' -and $state.Account -eq $Account -and (Test-Path -LiteralPath $dest -PathType Container)) {
        $res.Ok = $true; $res.Message = "sign-in folder already points at $Account"; return $res
    }
    if ($state.Kind -eq 'folder') {
        $defDest = Get-DcAccountFolder $HomeDir $script:DcDefaultAccount
        if (Test-Path -LiteralPath $defDest) {
            $res.Message = "$($state.Path) is a real folder and $defDest already exists. Nothing was changed; move one of them by hand."
            return $res
        }
        try { Move-Item -LiteralPath $state.Path -Destination $defDest -ErrorAction Stop } catch {
            $res.Message = "could not move $($state.Path) to ${defDest}: $($_.Exception.Message)"; return $res
        }
        $res.Moved = $true
    } elseif ($state.Kind -ne 'none') {
        if (-not (Remove-DcLinkOnly $state.Path)) { $res.Message = "could not remove the link $($state.Path)"; return $res }
    }
    if (-not (Test-Path -LiteralPath $dest)) {
        New-Item -ItemType Directory -Path $dest -Force | Out-Null
        $res.Created = $true
    }
    try { New-Item -ItemType Junction -Path $state.Path -Target $dest -ErrorAction Stop | Out-Null } catch {
        $res.Message = "could not link $($state.Path) to ${dest}: $($_.Exception.Message)"; return $res
    }
    $res.Ok = $true
    $res.Message = "sign-in folder now points at $Account"
    return $res
}