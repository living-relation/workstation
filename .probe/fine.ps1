param([string]$Fix='')
$sw=[Diagnostics.Stopwatch]::StartNew(); $o=New-Object Collections.Generic.List[string]
function T($n){ $o.Add("$n=$($sw.ElapsedMilliseconds)"); $sw.Restart() }
if($Fix -eq 'path'){ $env:PSModulePath = "$PSHOME\Modules"; T 'setpath' }
if($Fix -eq 'import'){ $PSModuleAutoLoadingPreference='None'; foreach($m in 'Utility','Management'){ Import-Module "$PSHOME\Modules\Microsoft.PowerShell.$m\Microsoft.PowerShell.$m.psd1" }; T 'import' }
$j='{"session_id":"x"}'; T 'start'
$null=$j|ConvertFrom-Json; T 'cfj'
$null=Join-Path 'C:\a' 'b'; T 'joinpath'
try{$null=Get-Content 'C:\nope\settings.json' -Raw -ErrorAction Stop}catch{}; T 'getcontent'
$null=Test-Path 'C:\nope'; T 'testpath'
$null=New-Object byte[] 10; T 'newobject'
$null=@{a=1}|ConvertTo-Json; T 'ctj'
Write-Output ($o -join ' ')
