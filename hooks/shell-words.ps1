# Splits a Bash or PowerShell command line into simple commands for the guards (git-safety-guard,
# projects-root-guard, protected-files-guard). hooks/shell_words.py is the Python twin: change both.
# Quotes are removed from words, so "--force" and --force read the same, and text inside a quoted word,
# a comment or a heredoc body is never read as a command. $( ), bash backticks, ( ), bash -c, pwsh -Command,
# cmd /c, eval, and a heredoc fed to a shell are commands too.
# Get-ShellCommands returns a list of hashtables:
#   Mark      '' for a command; 'push' / 'pop' around a subshell or nested script (a cd inside does not leak)
#   Name      program name, lower case, no folder or .exe, after VAR=x, sudo, env, then, & and the like
#   Args      the words after the program
#   Redirects the targets of > and >>
#   Sep       what ended the command: ';', '&&', '||', '|', '&', '{', '}' or ''
# It is a reader for the guards, not a shell: variables are not expanded.

$script:ShellPlain = New-Object Text.RegularExpressions.Regex ('\G[^ \t\r\n;&|(){}$`\\''"#<>@]+')

function Get-ShellCommands {
  param([string]$Text, [string]$Shell = 'any')
  $ctx = @{ S = [string]$Text; Shell = $Shell; Out = (New-Object 'System.Collections.Generic.List[object]'); Depth = 0 }
  [void](Read-ShellRun $ctx 0 '')
  return , $ctx.Out
}

function Get-ShellKind([string]$ToolName) {
  if ($ToolName -eq 'Bash') { return 'bash' }
  if ($ToolName -eq 'PowerShell') { return 'powershell' }
  return 'any'
}

function Add-ShellMark($Ctx, [string]$Mark) {
  $Ctx.Out.Add(@{ Mark = $Mark; Name = ''; Args = @(); Redirects = @(); Sep = '' })
}

# Read a nested group that starts at $From and ends at $Closer; returns the index after the closer.
function Read-ShellGroup($Ctx, [int]$From, [string]$Closer) {
  if ($Ctx.Depth -ge 12) { return $Ctx.S.Length }
  $Ctx.Depth++
  Add-ShellMark $Ctx 'push'
  $next = Read-ShellRun $Ctx $From $Closer
  Add-ShellMark $Ctx 'pop'
  $Ctx.Depth--
  return $next
}

function Add-ShellScript($Ctx, [string]$Script, [string]$Shell) {
  if ($Ctx.Depth -ge 12 -or -not $Script) { return }
  $inner = @{ S = $Script; Shell = $Shell; Out = $Ctx.Out; Depth = ($Ctx.Depth + 1) }
  Add-ShellMark $Ctx 'push'
  [void](Read-ShellRun $inner 0 '')
  Add-ShellMark $Ctx 'pop'
}

function Add-ShellWord($St) {
  if (-not $St.Has) { return }
  $word = $St.Buf.ToString()
  if ($St.Redir -eq 'out') { $St.Redirects.Add($word) }
  elseif ($St.Redir -eq 'str') { $St.Stdin = $word }
  elseif ($St.Redir -ne 'in') { $St.Words.Add($word) }
  $St.Redir = ''
  [void]$St.Buf.Clear()
  $St.Has = $false
}

function Get-ShellProgram($Words) {
  $all = @($Words)
  $k = 0
  while ($k -lt $all.Count) {
    $w = [string]$all[$k]
    $low = $w.ToLowerInvariant()
    if ($w -match '^[A-Za-z_]\w*\+?=' -or $w -match '^\$[\w:]+\+?=') { $k++; continue }
    if ($w -match '^\$[\w:]+$' -and ($k + 1) -lt $all.Count -and [string]$all[$k + 1] -match '^\+?=$') { $k += 2; continue }
    if (@('&', '.', '()', 'command', 'exec', 'builtin', 'nohup', 'time', 'then', 'do', 'else', 'elif', 'if', 'while', 'until', '!', 'setsid', 'wsl') -contains $low) { $k++; continue }
    if (@('sudo', 'env', 'nice', 'timeout', 'stdbuf', 'xargs') -contains $low) {
      $k++
      while ($k -lt $all.Count) {
        $o = [string]$all[$k]
        if ($o -match '^-[unsk]$') { $k += 2; continue }
        if ($o.StartsWith('-') -or $o -match '^[A-Za-z_]\w*=' -or ($low -eq 'timeout' -and $o -match '^\d+(\.\d+)?[smhd]?$')) { $k++; continue }
        break
      }
      continue
    }
    break
  }
  if ($k -ge $all.Count) { return @{ Name = ''; Args = @() } }
  $name = (([string]$all[$k]) -split '[\\/]')[-1].ToLowerInvariant() -replace '\.(exe|cmd|bat)$', ''
  $rest = @()
  if (($k + 1) -lt $all.Count) { $rest = @($all[($k + 1)..($all.Count - 1)]) }
  return @{ Name = $name; Args = $rest }
}

function Expand-ShellWrapper($Ctx, $Command) {
  $name = $Command.Name
  $rest = @($Command.Args)
  if (@('bash', 'sh', 'zsh', 'dash') -contains $name) {
    for ($j = 0; $j -lt $rest.Count - 1; $j++) {
      if ([string]$rest[$j] -cmatch '^-[a-zA-Z]*c[a-zA-Z]*$') { Add-ShellScript $Ctx ([string]$rest[$j + 1]) 'bash'; return }
    }
    if ($Command.Stdin) { Add-ShellScript $Ctx $Command.Stdin 'bash' }
  } elseif ($name -eq 'pwsh' -or $name -eq 'powershell') {
    for ($j = 0; $j -lt $rest.Count - 1; $j++) {
      if ([string]$rest[$j] -match '^[-/](c|co|com|comm|comma|comman|command)$') { Add-ShellScript $Ctx (@($rest[($j + 1)..($rest.Count - 1)]) -join ' ') 'powershell'; return }
    }
  } elseif ($name -eq 'cmd') {
    for ($j = 0; $j -lt $rest.Count - 1; $j++) {
      if ([string]$rest[$j] -match '^//?[ck]$') { Add-ShellScript $Ctx (@($rest[($j + 1)..($rest.Count - 1)]) -join ' ') 'any'; return }
    }
  } elseif ($name -eq 'eval') {
    Add-ShellScript $Ctx ($rest -join ' ') 'bash'
  } elseif ($name -eq 'iex' -or $name -eq 'invoke-expression') {
    Add-ShellScript $Ctx ($rest -join ' ') 'powershell'
  }
}

function Add-ShellCommand($Ctx, $St, [string]$Sep) {
  Add-ShellWord $St
  if ($St.Words.Count -eq 0 -and $St.Redirects.Count -eq 0) {
    if ($Sep -and $Sep -ne ';' -and $Ctx.Out.Count -gt 0) { $Ctx.Out[$Ctx.Out.Count - 1].Sep = $Sep }
    return
  }
  $prog = Get-ShellProgram $St.Words
  $cmd = @{ Mark = ''; Name = $prog.Name; Args = $prog.Args; Redirects = @($St.Redirects.ToArray()); Sep = $Sep; Stdin = $St.Stdin }
  $Ctx.Out.Add($cmd)
  foreach ($doc in $St.Docs) { if (-not $doc.Name) { $doc.Name = $prog.Name; $doc.Args = $prog.Args } }
  $St.Words.Clear()
  $St.Redirects.Clear()
  $St.Stdin = $null
  Expand-ShellWrapper $Ctx $cmd
}

# The body of every heredoc opened on the line just ended; returns the index after the last delimiter line.
function Read-ShellDocs($Ctx, $St, [int]$From) {
  $s = $Ctx.S
  $pos = $From
  foreach ($doc in $St.Docs) {
    $body = New-Object Text.StringBuilder
    while ($pos -lt $s.Length) {
      $nl = $s.IndexOf("`n", $pos)
      if ($nl -lt 0) { $nl = $s.Length }
      $line = $s.Substring($pos, $nl - $pos).TrimEnd("`r")
      $skip = 0
      if ($doc.Strip) { $skip = $line.Length - $line.TrimStart("`t").Length; $line = $line.Substring($skip) }
      if ($line -ceq $doc.Delim) { $pos = $nl + 1; break }
      if ($line.StartsWith($doc.Delim + ')', [StringComparison]::Ordinal)) { $pos += $skip + $doc.Delim.Length; break }
      [void]$body.Append($line).Append("`n")
      $pos = $nl + 1
    }
    $isShell = @('bash', 'sh', 'zsh', 'dash') -contains $doc.Name
    foreach ($a in @($doc.Args)) { if (-not ([string]$a).StartsWith('-')) { $isShell = $false } }
    if ($isShell) { Add-ShellScript $Ctx $body.ToString() 'bash' }
  }
  $St.Docs.Clear()
  return [Math]::Min($pos, $s.Length)
}

function Read-ShellRun($Ctx, [int]$Start, [string]$Closer) {
  $s = $Ctx.S
  $n = $s.Length
  $bash = ($Ctx.Shell -eq 'bash')
  $ps = ($Ctx.Shell -eq 'powershell')
  $st = @{
    Words = (New-Object 'System.Collections.Generic.List[string]')
    Redirects = (New-Object 'System.Collections.Generic.List[string]')
    Docs = (New-Object 'System.Collections.Generic.List[object]')
    Buf = (New-Object Text.StringBuilder)
    Has = $false
    Redir = ''
    Stdin = $null
  }
  $parens = 0
  $braces = 0
  $i = $Start
  while ($i -lt $n) {
    $plain = $script:ShellPlain.Match($s, $i)
    if ($plain.Success) {
      [void]$st.Buf.Append($plain.Value)
      $st.Has = $true
      $i += $plain.Length
      continue
    }
    $c = $s[$i]
    $next = [char]0
    if (($i + 1) -lt $n) { $next = $s[$i + 1] }
    if ($Closer -and [string]$c -ceq $Closer -and ($Closer -ne ')' -or $parens -eq 0)) {
      Add-ShellCommand $Ctx $st ''
      return ($i + 1)
    }
    if ($c -eq ' ' -or $c -eq "`t" -or $c -eq "`r") { Add-ShellWord $st; $i++; continue }
    if ($c -eq "`n") {
      Add-ShellCommand $Ctx $st ';'
      $i++
      if ($st.Docs.Count -gt 0) { $i = Read-ShellDocs $Ctx $st $i }
      continue
    }
    # Line continuation: backslash (bash) or backtick (PowerShell) before a new line. Cursor's Shell: both.
    if ((($c -eq '\' -and -not $ps) -or ($c -eq '`' -and -not $bash)) -and ($next -eq "`n" -or $next -eq "`r")) {
      $i += 2
      if ($next -eq "`r" -and $i -lt $n -and $s[$i] -eq "`n") { $i++ }
      continue
    }
    if ($c -eq ';') { Add-ShellCommand $Ctx $st ';'; $i++; continue }
    if ($c -eq '&') {
      if ($next -eq '&') { Add-ShellCommand $Ctx $st '&&'; $i += 2; continue }
      if ($next -eq '>') { Add-ShellWord $st; $i++; continue }
      if (-not $st.Has -and $st.Words.Count -eq 0) { $i++; continue }
      Add-ShellCommand $Ctx $st '&'; $i++; continue
    }
    if ($c -eq '|') {
      if ($next -eq '|') { Add-ShellCommand $Ctx $st '||'; $i += 2; continue }
      Add-ShellCommand $Ctx $st '|'; $i++; continue
    }
    if ($c -eq '(') {
      $soFar = $st.Buf.ToString()
      if (-not $st.Has -or $soFar.EndsWith('=') -or $soFar.EndsWith('@')) {
        $i = Read-ShellGroup $Ctx ($i + 1) ')'
        [void]$st.Buf.Append('()'); $st.Has = $true
        continue
      }
      $parens++; [void]$st.Buf.Append($c); $i++; continue
    }
    if ($c -eq ')') {
      if ($parens -gt 0) { $parens--; [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue }
      Add-ShellCommand $Ctx $st ';'; $i++; continue
    }
    if ($c -eq '{') {
      # In bash a group needs a space after {; {a,b} is a brace list.
      if (-not $st.Has -and (-not $bash -or $next -eq [char]0 -or [char]::IsWhiteSpace($next))) { Add-ShellCommand $Ctx $st '{'; $i++; continue }
      $braces++; [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue
    }
    if ($c -eq '}') {
      if ($braces -gt 0) { $braces--; [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue }
      Add-ShellCommand $Ctx $st '}'; $i++; continue
    }
    if ($c -eq '$') {
      if ($next -eq '(' -and ($i + 2) -lt $n -and $s[$i + 2] -eq '(') {
        $end = $s.IndexOf('))', $i + 3)
        if ($end -lt 0) { $end = $n - 2 }
        [void]$st.Buf.Append('$()'); $st.Has = $true; $i = $end + 2; continue
      }
      if ($next -eq '(') { $i = Read-ShellGroup $Ctx ($i + 2) ')'; [void]$st.Buf.Append('$()'); $st.Has = $true; continue }
      if ($next -eq '{') {
        $end = $s.IndexOf('}', $i + 2)
        if ($end -lt 0) { $end = $n - 1 }
        [void]$st.Buf.Append($s.Substring($i, $end - $i + 1)); $st.Has = $true; $i = $end + 1; continue
      }
      [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue
    }
    if ($c -eq '`') {
      if ($bash) { $i = Read-ShellGroup $Ctx ($i + 1) '`'; [void]$st.Buf.Append('$()'); $st.Has = $true; continue }
      if ($ps -and $next -ne [char]0) { [void]$st.Buf.Append($next); $st.Has = $true; $i += 2; continue }
      [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue
    }
    if ($c -eq '\') {
      # Bash drops a backslash before any character; before a letter or digit it is kept here, so C:\x stays a path.
      if ($bash -and $next -ne [char]0 -and -not [char]::IsLetterOrDigit($next)) { [void]$st.Buf.Append($next); $st.Has = $true; $i += 2; continue }
      [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue
    }
    if ($c -eq "'") {
      $st.Has = $true
      $j = $i + 1
      while ($j -lt $n) {
        $end = $s.IndexOf("'", $j)
        if ($end -lt 0) { [void]$st.Buf.Append($s.Substring($j)); $j = $n; break }
        [void]$st.Buf.Append($s.Substring($j, $end - $j))
        if ($ps -and ($end + 1) -lt $n -and $s[$end + 1] -eq "'") { [void]$st.Buf.Append("'"); $j = $end + 2; continue }
        $j = $end + 1
        break
      }
      $i = $j
      continue
    }
    if ($c -eq '"') {
      $st.Has = $true
      $j = $i + 1
      while ($j -lt $n) {
        $d = $s[$j]
        $e = [char]0
        if (($j + 1) -lt $n) { $e = $s[$j + 1] }
        if ($d -eq '"') {
          if ($ps -and $e -eq '"') { [void]$st.Buf.Append('"'); $j += 2; continue }
          break
        }
        if ($d -eq '\' -and -not $ps -and ($e -eq '"' -or ($bash -and ($e -eq '\' -or $e -eq '$' -or $e -eq '`')))) { [void]$st.Buf.Append($e); $j += 2; continue }
        if ($d -eq '`' -and $ps -and $e -ne [char]0) { [void]$st.Buf.Append($e); $j += 2; continue }
        if ($d -eq '$' -and $e -eq '(') { $j = Read-ShellGroup $Ctx ($j + 2) ')'; [void]$st.Buf.Append('$()'); continue }
        if ($d -eq '`' -and $bash) { $j = Read-ShellGroup $Ctx ($j + 1) '`'; [void]$st.Buf.Append('$()'); continue }
        [void]$st.Buf.Append($d)
        $j++
      }
      $i = $j + 1
      continue
    }
    if ($c -eq '#') {
      if ($st.Has) { [void]$st.Buf.Append($c); $i++; continue }
      $end = $s.IndexOf("`n", $i)
      if ($end -lt 0) { $end = $n }
      $i = $end
      continue
    }
    if ($c -eq '@') {
      if (-not $bash -and ($next -eq "'" -or $next -eq '"')) {
        $open = ([regex]'\G@[''"][ \t]*\r?\n').Match($s, $i)
        if ($open.Success) {
          $from = $i + $open.Length
          $close = ([regex]('(?m)^' + [string]$next + '@')).Match($s, $from)
          if ($close.Success) { [void]$st.Buf.Append($s.Substring($from, $close.Index - $from)); $i = $close.Index + 2 }
          else { [void]$st.Buf.Append($s.Substring($from)); $i = $n }
          $st.Has = $true
          continue
        }
      }
      [void]$st.Buf.Append($c); $st.Has = $true; $i++; continue
    }
    if ($c -eq '<') {
      if ($ps -and $next -eq '#') {
        $end = $s.IndexOf('#>', $i + 2)
        if ($end -lt 0) { $end = $n - 2 }
        $i = $end + 2
        continue
      }
      Add-ShellWord $st
      if ($next -eq '<' -and ($i + 2) -lt $n -and $s[$i + 2] -eq '<') { $st.Redir = 'str'; $i += 3; continue }
      if ($next -eq '<' -and -not $ps) {
        $open = ([regex]'\G<<(-?)[ \t]*(?:''([^'']*)''|"([^"]*)"|\\?([^\s;|&<>()]+))').Match($s, $i)
        if ($open.Success) {
          $delim = $open.Groups[2].Value + $open.Groups[3].Value + $open.Groups[4].Value
          $st.Docs.Add(@{ Delim = $delim; Strip = ($open.Groups[1].Value -eq '-'); Name = ''; Args = @() })
          $i += $open.Length
          continue
        }
      }
      if ($next -eq '(') { $i = Read-ShellGroup $Ctx ($i + 2) ')'; continue }
      $st.Redir = 'in'; $i++; continue
    }
    if ($c -eq '>') {
      if ($st.Has -and $st.Buf.ToString() -match '^(\d+|\*)$') { [void]$st.Buf.Clear(); $st.Has = $false }
      Add-ShellWord $st
      $i++
      if ($next -eq '>' -or $next -eq '|') { $i++ }
      if ($i -lt $n -and $s[$i] -eq '&') {
        $i++
        $fd = ([regex]'\G[ \t]*(\d+|-)').Match($s, $i)
        if ($fd.Success) { $i += $fd.Length; continue }
      }
      $st.Redir = 'out'
      continue
    }
    [void]$st.Buf.Append($c); $st.Has = $true; $i++
  }
  Add-ShellCommand $Ctx $st ''
  return $n
}
