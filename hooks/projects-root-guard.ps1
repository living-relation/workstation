$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'projects-root-common.ps1')

function Exit-Allow {
  if ($env:CURSOR_VERSION) { [Console]::Out.WriteLine('{"permission":"allow"}') }
  exit 0
}

function Write-Deny {
  param([string]$Msg)
  $obj = [ordered]@{
    permission = 'deny'
    agent_message = $Msg
    hookSpecificOutput = [ordered]@{
      hookEventName = 'PreToolUse'
      permissionDecision = 'deny'
      permissionDecisionReason = $Msg
    }
  }
  [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 5))
  exit 0
}

if ($MyInvocation.InvocationName -ne '.') {
  $raw = ''
  # Hook payloads are UTF-8; [Console]::In decodes with the OEM code page.
  try { $raw = (New-Object IO.StreamReader([Console]::OpenStandardInput(), (New-Object Text.UTF8Encoding $false))).ReadToEnd() } catch { Exit-Allow }
  $in = $null
  try { $in = $raw | ConvertFrom-Json } catch { Exit-Allow }
  $tool = [string]$in.tool_name
  $ti = $in.tool_input
  if (-not $ti) { Exit-Allow }
  $fileTools = @('Write', 'Edit', 'NotebookEdit')
  $shellTools = @('Bash', 'PowerShell', 'Shell')
  # Cheap pre-filter: nothing below can create anything without one of these.
  $createAny = '(?i)\b(mkdir|md|New-Item|ni|mv|move|Move-Item|mi|cp|copy|Copy-Item|cpi|Out-File|Set-Content|Add-Content|ac|tee|Tee-Object|Export-Csv|Export-Clixml|touch|Expand-Archive|unzip|ln|rsync|xcopy|robocopy|curl|wget|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|clone|worktree|init)\b|>'
  if ($fileTools -contains $tool) {
    $text = [string](@($ti.file_path, $ti.notebook_path, $ti.path) | Where-Object { $_ } | Select-Object -First 1)
    if (-not $text) { Exit-Allow }
  } elseif ($shellTools -contains $tool) {
    $text = "$($ti.command)"
    if ($text -notmatch $createAny) { Exit-Allow }
  } else { Exit-Allow }
  $root = Get-ProjectsRoot
  if (-not $root) { Exit-Allow }
  $cwd = [string]$in.cwd
  $why = Find-ProjectsRootViolation -Root $root -Text $text -Cwd $cwd -Tool $tool
  if ($why) {
    $display = Get-ProjectsRootDisplay $root
    $msg = "Blocked by projects-root-guard: $why. Put project files inside the project folder. Root rules: $display\AGENTS.md."
    Write-Deny $msg
  }
  Exit-Allow
}
