# Shared root detection for the projects-root hooks.
# Root: WORKSTATION_PROJECTS_ROOT if that path exists, else C:\projects if it
# exists, else %USERPROFILE%\projects if it exists, else nothing.
# Keyword block list: WORKSTATION_PROJECTS_DENY_KEYWORDS (a regex). Empty skips it.
# A shell command is judged by what it would create (shell-words.ps1), each target resolved from the folder
# the command runs in, so reading, moving things out of the root, or writing inside a project is allowed.

. (Join-Path $PSScriptRoot 'shell-words.ps1')

function ConvertTo-WindowsProjectsRoot {
  param([string]$Root)
  if (-not $Root) { return $null }
  $r = $Root.TrimEnd('\', '/')
  $drive = $null
  $rest = $null
  if ($r -match '^(?i)([a-z]):[\\/](.*)$') {
    $drive = $Matches[1].ToUpper()
    $rest = ($Matches[2] -replace '[\\/]+', '\').Trim('\')
  } elseif ($r -match '^(?i)/mnt/([a-z])(?:/(.*))?$') {
    $drive = $Matches[1].ToUpper()
    $rest = ''
    if ($Matches[2]) { $rest = ($Matches[2] -replace '[\\/]+', '\').Trim('\') }
  } elseif ($r -match '^(?i)/([a-z])(?:/(.*))?$') {
    $drive = $Matches[1].ToUpper()
    $rest = ''
    if ($Matches[2]) { $rest = ($Matches[2] -replace '[\\/]+', '\').Trim('\') }
  } else {
    return $null
  }
  if ($rest) { return ($drive + ':\' + $rest) }
  return ($drive + ':\')
}

function Get-ProjectsRootDisplay {
  param([string]$Root)
  $win = ConvertTo-WindowsProjectsRoot $Root
  if ($win) { return $win.TrimEnd('\') }
  return $Root.TrimEnd('\', '/')
}

function Get-ProjectsRootRegex {
  param([string]$Root)
  $win = ConvertTo-WindowsProjectsRoot $Root
  if (-not $win) {
    $trim = $Root.TrimEnd('\', '/')
    $parts = @($trim -split '[\\/]+' | Where-Object { $_ -ne '' })
    $body = ($parts | ForEach-Object { [regex]::Escape($_) }) -join '[\\/]+'
    if ($trim.StartsWith('/')) { return ('(?i)/' + $body) }
    return ('(?i)' + $body)
  }
  $drive = $null
  $rest = ''
  if ($win -match '^(?i)([a-z]):\\(.*)$') {
    $drive = $Matches[1]
    $rest = $Matches[2]
  } elseif ($win -match '^(?i)([a-z]):\\?$') {
    $drive = $Matches[1]
    $rest = ''
  } else {
    return ('(?i)' + [regex]::Escape($win))
  }
  $segs = @($rest -split '\\' | Where-Object { $_ -ne '' })
  $segAny = ''
  if ($segs.Count -gt 0) {
    $segAny = ($segs | ForEach-Object { [regex]::Escape($_) }) -join '[\\/]+'
  }
  $d = [regex]::Escape($drive)
  $dl = [regex]::Escape($drive.ToLower())
  if ($segAny) {
    return ('(?i)(?:' + $d + ':[\\/]+' + $segAny + '|/' + $dl + '[\\/]+' + $segAny + '|/mnt/' + $dl + '[\\/]+' + $segAny + ')')
  }
  return ('(?i)(?:' + $d + ':[\\/]*|/' + $dl + '|/mnt/' + $dl + ')')
}

function Test-SessionInProjectsRoot {
  param([string]$Cwd, [string]$Root)
  if (-not $Cwd) { return $false }
  $norm = ($Cwd -replace '/', '\').TrimEnd('\')
  $win = ConvertTo-WindowsProjectsRoot $Root
  if ($win -and ($win -match '^(?i)([A-Z]):\\(.*)$')) {
    $drive = $Matches[1]
    $rest = $Matches[2].Trim('\')
    $tail = ''
    if ($rest) { $tail = '\' + $rest }
    $cands = @(
      ($drive.ToUpper() + ':' + $tail),
      ('\' + $drive.ToLower() + $tail),
      ('\mnt\' + $drive.ToLower() + $tail)
    )
    foreach ($c in $cands) {
      if ($norm -ieq $c.TrimEnd('\')) { return $true }
    }
    return $false
  }
  $want = ($Root -replace '/', '\').TrimEnd('\')
  return ($norm -ieq $want)
}

function Get-DenyKeywords {
  $v = $env:WORKSTATION_PROJECTS_DENY_KEYWORDS
  if ($null -eq $v) { return $null }
  $v = "$v".Trim()
  if ($v -eq '') { return $null }
  try { [void][regex]::Match('', $v) } catch { return $null }
  return $v
}

function Get-ProjectsRoot {
  $override = $env:WORKSTATION_PROJECTS_ROOT
  if ($null -ne $override -and "$override".Trim() -ne '') {
    $override = "$override".Trim()
    if (Test-Path -LiteralPath $override) {
      $full = (Resolve-Path -LiteralPath $override).Path
      $full = $full -replace '^\\\\\?\\', ''
      return $full.TrimEnd('\', '/')
    }
    return $null
  }
  if (Test-Path -LiteralPath 'C:\projects') {
    $full = (Resolve-Path -LiteralPath 'C:\projects').Path
    $full = $full -replace '^\\\\\?\\', ''
    return $full.TrimEnd('\', '/')
  }
  if ($env:USERPROFILE) {
    $homeProjects = Join-Path $env:USERPROFILE 'projects'
    if (Test-Path -LiteralPath $homeProjects) {
      $full = (Resolve-Path -LiteralPath $homeProjects).Path
      $full = $full -replace '^\\\\\?\\', ''
      return $full.TrimEnd('\', '/')
    }
  }
  return $null
}

# 'c:/a/b' or '/a/b' for an absolute path in any of its spellings, with . and .. resolved; $null when relative.
function ConvertTo-RootKey([string]$Path) {
  if (-not $Path) { return $null }
  $p = ($Path -replace '\\', '/') -replace '^//\?/', ''
  if ($p -match '^(?i)/mnt/([a-z])(/.*)?$') { $p = $Matches[1] + ':' + $Matches[2] + '/' }
  elseif ($p -match '^/([a-zA-Z])(/.*)?$') { $p = $Matches[1] + ':' + $Matches[2] + '/' }
  $drive = ''
  if ($p -match '^([a-zA-Z]):(/.*)?$') { $drive = $Matches[1].ToLowerInvariant() + ':'; $p = "$($Matches[2])" }
  elseif (-not $p.StartsWith('/')) { return $null }
  $parts = New-Object 'System.Collections.Generic.List[string]'
  foreach ($seg in ($p -split '/')) {
    if ($seg -eq '' -or $seg -eq '.') { continue }
    if ($seg -eq '..') { if ($parts.Count) { $parts.RemoveAt($parts.Count - 1) }; continue }
    $parts.Add($seg)
  }
  return ($drive + '/' + ($parts -join '/')).TrimEnd('/')
}

# Where a target lands: @{ Key; Relative }, or $null when it cannot be known (a variable) or is no file.
function Resolve-RootTarget([string]$Target, [string]$CwdKey) {
  if (-not $Target -or $Target -match '^[$%(]' -or $Target -match '^(?i)(/dev/.*|nul|con)$') { return $null }
  $t = $Target
  if ($t -match '^~([\\/]|$)') {
    $userHome = $env:USERPROFILE; if (-not $userHome) { $userHome = $HOME }
    $t = $userHome + $t.Substring(1)
  }
  $key = ConvertTo-RootKey $t
  if ($key) { return @{ Key = $key; Relative = $false } }
  if (-not $CwdKey) { return $null }
  $key = ConvertTo-RootKey ($CwdKey + '/' + $t)
  if (-not $key) { return $null }
  return @{ Key = $key; Relative = $true }
}

# Words to named options and positionals. A name of 3+ letters may be a PowerShell abbreviation.
function Read-CreateArgs($Words, [string[]]$ValueOptions) {
  $all = @($Words)
  $r = @{ Named = @{}; Pos = (New-Object 'System.Collections.Generic.List[string]') }
  for ($k = 0; $k -lt $all.Count; $k++) {
    $w = [string]$all[$k]
    if ($w -match '^--?([A-Za-z][\w-]*)(?:[:=](.*))?$') {
      $name = $Matches[1]
      $inline = $null
      if ($Matches.ContainsKey(2)) { $inline = $Matches[2] }
      $full = $ValueOptions | Where-Object { $_ -ceq $name } | Select-Object -First 1
      if (-not $full -and $name.Length -ge 3) { $full = $ValueOptions | Where-Object { $_.StartsWith($name, [StringComparison]::OrdinalIgnoreCase) } | Select-Object -First 1 }
      if ($null -ne $inline) { if ($full) { $r.Named[$full] = $inline } else { $r.Named[$name] = $inline } }
      elseif ($full -and ($k + 1) -lt $all.Count) { $r.Named[$full] = [string]$all[$k + 1]; $k++ }
      continue
    }
    $r.Pos.Add($w)
  }
  return $r
}

function Get-FirstNamed($Parsed, [string[]]$Names) {
  foreach ($n in $Names) { if ($Parsed.Named.ContainsKey($n)) { return [string]$Parsed.Named[$n] } }
  return $null
}

# The paths one command creates or writes: @{ Targets = <paths>; Sources = <copy/move sources> }.
function Get-CommandCreates($Command) {
  $name = $Command.Name
  $words = @($Command.Args)
  $targets = New-Object 'System.Collections.Generic.List[string]'
  $sources = New-Object 'System.Collections.Generic.List[string]'
  foreach ($r in @($Command.Redirects)) { $targets.Add([string]$r) }
  if (@('mkdir', 'md') -contains $name) {
    $a = Read-CreateArgs $words @('path', 'name', 'm', 'mode', 'itemtype')
    $base = Get-FirstNamed $a @('path')
    $leaf = Get-FirstNamed $a @('name')
    if ($leaf) { $targets.Add($(if ($base) { "$base/$leaf" } else { $leaf })) } elseif ($base) { $targets.Add($base) }
    foreach ($x in $a.Pos) { $targets.Add($x) }
  } elseif ($name -eq 'touch') {
    foreach ($x in (Read-CreateArgs $words @('t', 'd', 'r', 'reference', 'date')).Pos) { $targets.Add($x) }
  } elseif (@('new-item', 'ni') -contains $name) {
    $a = Read-CreateArgs $words @('path', 'name', 'itemtype', 'type', 'value', 'target', 'erroraction')
    $base = Get-FirstNamed $a @('path')
    if (-not $base -and $a.Pos.Count) { $base = $a.Pos[0] }
    $leaf = Get-FirstNamed $a @('name')
    if ($leaf) { $targets.Add($(if ($base) { "$base/$leaf" } else { $leaf })) } elseif ($base) { $targets.Add($base) }
  } elseif (@('set-content', 'add-content', 'ac', 'out-file', 'tee-object', 'export-csv', 'export-clixml') -contains $name -or $name -eq 'tee') {
    $a = Read-CreateArgs $words @('filepath', 'literalpath', 'path', 'value', 'encoding', 'delimiter', 'erroraction', 'inputobject', 'width', 'variable')
    $file = Get-FirstNamed $a @('filepath', 'literalpath', 'path')
    if ($file) { $targets.Add($file) }
    elseif ($name -eq 'tee') { foreach ($x in $a.Pos) { $targets.Add($x) } }
    elseif ($a.Pos.Count) { $targets.Add($a.Pos[0]) }
  } elseif (@('cp', 'copy', 'copy-item', 'cpi', 'mv', 'move', 'move-item', 'mi', 'ln', 'rsync', 'xcopy', 'robocopy') -contains $name) {
    $a = Read-CreateArgs $words @('destination', 'path', 'literalpath', 't', 'target-directory', 'filter', 'include', 'exclude', 'erroraction')
    $from = Get-FirstNamed $a @('path', 'literalpath')
    if ($from) { $sources.Add($from) }
    foreach ($x in $a.Pos) { $sources.Add($x) }
    $to = Get-FirstNamed $a @('destination', 't', 'target-directory')
    if (-not $to -and $name -eq 'robocopy' -and $a.Pos.Count -ge 2) { $to = $a.Pos[1] }
    if (-not $to -and $sources.Count -ge 2) { $to = $sources[$sources.Count - 1]; $sources.RemoveAt($sources.Count - 1) }
    if ($to) { $targets.Add($to) }
  } elseif ($name -eq 'git') {
    $base = ''
    $k = 0
    while ($k -lt $words.Count -and ([string]$words[$k]).StartsWith('-')) {
      if ([string]$words[$k] -ceq '-C' -and ($k + 1) -lt $words.Count) { $base = [string]$words[$k + 1]; $k++ }
      elseif (@('-c', '--git-dir', '--work-tree') -ccontains [string]$words[$k]) { $k++ }
      $k++
    }
    $rest = @()
    if (($k + 1) -lt $words.Count) { $rest = @($words[($k + 1)..($words.Count - 1)]) }
    $sub = ''
    if ($k -lt $words.Count) { $sub = [string]$words[$k] }
    $pos = @((Read-CreateArgs $rest @('b', 'B', 'branch', 'depth', 'o', 'origin', 'c', 'config', 'reference', 'filter', 'separate-git-dir', 'j', 'jobs', 'template', 'reason', 'initial-branch')).Pos)
    $made = $null
    if ($sub -eq 'clone' -and $pos.Count -ge 2) { $made = $pos[1] }
    elseif ($sub -eq 'clone' -and $pos.Count -eq 1) { $made = ($pos[0].TrimEnd('/', '\') -split '[\\/:]')[-1] -replace '\.git$', '' }
    elseif ($sub -eq 'worktree' -and $pos.Count -ge 2 -and $pos[0] -eq 'add') { $made = $pos[1] }
    elseif ($sub -eq 'init' -and $pos.Count) { $made = $pos[0] }
    if ($made) {
      if ($base -and -not ($made -match '^([a-zA-Z]:|[\\/~])')) { $made = "$base/$made" }
      $targets.Add($made)
    }
  } elseif ($name -eq 'expand-archive') {
    $a = Read-CreateArgs $words @('destinationpath', 'path', 'literalpath')
    $to = Get-FirstNamed $a @('destinationpath')
    if (-not $to -and $a.Pos.Count -ge 2) { $to = $a.Pos[1] }
    if (-not $to) {
      $from = Get-FirstNamed $a @('path', 'literalpath')
      if (-not $from -and $a.Pos.Count) { $from = $a.Pos[0] }
      if ($from) { $to = (($from -split '[\\/]')[-1] -replace '\.[^.]+$', '') }
    }
    if ($to) { $targets.Add($to) }
  } elseif ($name -eq 'unzip') {
    $to = Get-FirstNamed (Read-CreateArgs $words @('d')) @('d')
    if ($to) { $targets.Add($to) }
  } elseif ($name -eq 'curl') {
    # -O (keep the remote name) takes no value, so only an exact lower-case -o names a file.
    for ($k = 0; $k -lt $words.Count - 1; $k++) { if ([string]$words[$k] -cmatch '^(-[a-zA-Z]*o|--output)$') { $targets.Add([string]$words[$k + 1]) } }
  } elseif ($name -eq 'wget') {
    for ($k = 0; $k -lt $words.Count - 1; $k++) { if ([string]$words[$k] -cmatch '^(-[a-zA-Z]*O|--output-document)$') { $targets.Add([string]$words[$k + 1]) } }
  } elseif (@('invoke-webrequest', 'iwr', 'invoke-restmethod', 'irm') -contains $name) {
    $to = Get-FirstNamed (Read-CreateArgs $words @('outfile', 'uri', 'method', 'headers', 'body')) @('outfile')
    if ($to) { $targets.Add($to) }
  }
  return @{ Targets = $targets; Sources = $sources }
}

# The reason a path under the root is not allowed, or $null.
function Test-RootEntry {
  param([string]$Key, [string]$RootKey, [string]$Text, [string]$Display)
  if (-not $Key.StartsWith($RootKey + '/', [StringComparison]::OrdinalIgnoreCase)) { return $null }
  $seg = ($Key.Substring($RootKey.Length + 1) -split '/')[0]
  if ($seg -match '[*?]') { return $null }
  $allowed = @('active', '_archive', '_scratch', '_claude', '_tools', '_refs', 'AGENTS.md', '.cursor')
  if ($allowed -notcontains $seg) { return "'$seg' is not an allowed projects root entry" }
  $keywords = Get-DenyKeywords
  if ($keywords -and (@('_scratch', '_tools') -contains $seg) -and ($Text -match ('(?i)(?:' + $keywords + ')'))) {
    return "that name is not allowed in $Display\$seg. See $Display\AGENTS.md"
  }
  return $null
}

function Find-ProjectsRootViolation {
  param(
    [Parameter(Mandatory = $true)][string]$Root,
    [Parameter(Mandatory = $true)][string]$Text,
    [string]$Cwd,
    [string]$Tool
  )
  $display = Get-ProjectsRootDisplay $Root
  $rootKey = ConvertTo-RootKey $display
  if (-not $rootKey) { return $null }
  $cwdKey = ConvertTo-RootKey $Cwd
  if (@('Bash', 'PowerShell', 'Shell') -notcontains $Tool) {
    $hit = Resolve-RootTarget $Text.Trim() $cwdKey
    if (-not $hit) { return $null }
    return (Test-RootEntry $hit.Key $rootKey $Text $display)
  }
  $here = $cwdKey
  $stack = New-Object 'System.Collections.Generic.Stack[object]'
  foreach ($c in (Get-ShellCommands $Text (Get-ShellKind $Tool))) {
    if ($c.Mark -eq 'push') { $stack.Push($here); continue }
    if ($c.Mark -eq 'pop') { if ($stack.Count) { $here = $stack.Pop() }; continue }
    if (@('cd', 'chdir', 'pushd', 'set-location', 'sl', 'push-location') -contains $c.Name) {
      $to = @($c.Args | Where-Object { -not ([string]$_).StartsWith('-') -and $_ -ne '/d' })
      if ($to.Count) {
        $new = Resolve-RootTarget ([string]$to[0]) $here
        $here = if ($new) { $new.Key } else { $null }
      }
    }
    $made = Get-CommandCreates $c
    foreach ($t in $made.Targets) {
      $paths = if ($c.Name -ne 'git' -and $Tool -ne 'Bash') { $t -split ',' } else { @($t) }
      foreach ($one in $paths) {
        $hit = Resolve-RootTarget $one $here
        if (-not $hit) { continue }
        $checks = @($hit.Key)
        # Copying or moving into the root itself creates an entry named after each source.
        if ($hit.Key -ieq $rootKey) { $checks = @($made.Sources | Where-Object { $_ -notmatch '[*?$]' } | ForEach-Object { $rootKey + '/' + ($_.TrimEnd('/', '\') -split '[\\/]')[-1] }) }
        foreach ($key in $checks) {
          $why = Test-RootEntry $key $rootKey $Text $display
          if (-not $why) { continue }
          if ($hit.Relative -and $here -and $here -ieq $rootKey -and $why -match 'not an allowed') {
            return "this session is in the projects root ($display), so a relative create would land there. cd into $display\active\<project> first, or use a full path under $display\active\"
          }
          return $why
        }
      }
    }
  }
  return $null
}
