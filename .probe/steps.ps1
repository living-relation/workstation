param([string]$Path)
$sw=[Diagnostics.Stopwatch]::StartNew(); $born=(Get-Process -Id $PID).StartTime
function T($n){ [Console]::Out.WriteLine(("    {0,-26}{1,7} ms" -f $n,$sw.ElapsedMilliseconds)); $sw.Restart() }
[Console]::Out.WriteLine("    start to first line       " + [int]((Get-Date)-$born).TotalMilliseconds + " ms"); $sw.Restart()
$null = '{"a":1}' | ConvertFrom-Json; T 'first ConvertFrom-Json'
$full=(Resolve-Path -LiteralPath $Path).ProviderPath; T 'resolve'
$fs = New-Object IO.FileStream($full, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]'ReadWrite, Delete'); T 'open'
foreach($size in 262144,1048576,4194304){
  $take=[int][Math]::Min([long]$size,$fs.Length); $buf=New-Object byte[] $take; T "$size new buffer"
  $null=$fs.Seek(-$take,[IO.SeekOrigin]::End); $n=$fs.Read($buf,0,$take); T "$size read $n"
  $s=[Text.Encoding]::UTF8.GetString($buf,0,$n); T "$size decode"
  $l=$s.Split([char]10); T "$size split"
  foreach($x in $l){ $null=$x.Contains('"usage"') }; T "$size contains x$($l.Length)"
}
$fs.Dispose()
$null = @{a=1}|ConvertTo-Json -Compress; T 'ConvertTo-Json'
