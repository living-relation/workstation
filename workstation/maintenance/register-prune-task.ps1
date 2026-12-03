# Registers (or with -Remove, removes) the Workstation-PruneCaches scheduled task for the signed-in user.
# install.ps1 and uninstall.ps1 call it. Some PCs refuse to create or delete any scheduled task from a normal window
# ("Access is denied"); then the caller runs this file once more as admin (one UAC prompt). The task itself always
# runs as the signed-in user without admin rights (RunLevel Limited). -ResultFile gets one line: OK, OK-WEEKLY-ONLY
# <reason>, REMOVED, ABSENT or FAIL <reason>; the exit code is 0 for OK/OK-WEEKLY-ONLY/REMOVED/ABSENT, else 1.
param(
  [string]$Script,
  [string]$WorkingDirectory,
  [string]$UserId,
  [string]$ResultFile,
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$TaskName = 'Workstation-PruneCaches'

function Write-Result([string]$Line) {
  if ($ResultFile) { try { [IO.File]::WriteAllText($ResultFile, $Line) } catch { } }
  Write-Output $Line
}

try {
  if (-not $UserId) { $UserId = [Security.Principal.WindowsIdentity]::GetCurrent().Name }
  if ($Remove) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if (-not $t) { Write-Result 'ABSENT'; exit 0 }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction Stop
    Write-Result 'REMOVED'; exit 0
  }
  if (-not $Script) { throw 'no -Script given' }
  if (-not $WorkingDirectory) { $WorkingDirectory = Split-Path -Parent $Script }
  $taskArgs = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Script`""
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $taskArgs -WorkingDirectory $WorkingDirectory
  $weekly = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At '12:00'
  $logon = New-ScheduledTaskTrigger -AtLogOn -User $UserId
  $logon.Delay = 'PT15M'
  $principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
  $taskSet = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 1)
  $desc = 'Workstation: prunes the uv and npm caches and old Claude logs by age, then runs the read-only drift checks (workstation\maintenance\prune-caches.ps1). Made by install.ps1; uninstall.ps1 removes it.'
  try {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($weekly, $logon) -Principal $principal -Settings $taskSet -Description $desc -Force -ErrorAction Stop | Out-Null
    Write-Result 'OK'
  } catch {
    if ($_.Exception.Message -match '(?i)access is denied') { throw }
    # Some PCs refuse a sign-in trigger; the weekly trigger alone still prunes (StartWhenAvailable catches up).
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $weekly -Principal $principal -Settings $taskSet -Description $desc -Force -ErrorAction Stop | Out-Null
    Write-Result ("OK-WEEKLY-ONLY " + $_.Exception.Message.Trim())
  }
  exit 0
} catch {
  Write-Result ("FAIL " + $_.Exception.Message.Trim())
  exit 1
}
