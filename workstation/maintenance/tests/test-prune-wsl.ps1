# WSL half of prune-caches.ps1. Command building does not start wsl. The no-distro case
# starts a fake that fails if it is called. A listed distro uses that fake, never a real distro.
# When bash is available (Git Bash on Windows; never the WSL launcher), the bash body is run
# against a temp home. Real caches and a real WSL distro are not touched.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File workstation/maintenance/tests/test-prune-wsl.ps1
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$lib = Join-Path $PSScriptRoot '..\prune-lib.ps1'
$script = Join-Path $PSScriptRoot '..\prune-caches.ps1'
. $lib
$pwsh = @(Get-Command powershell, pwsh -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $pwsh) { 'FAIL powershell not found'; exit 1 }
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }
function J { $p = $args[0]; foreach ($a in $args[1..($args.Count - 1)]) { $p = Join-Path $p $a }; return $p }

# --- command building (no process) ---
$launch = Get-WsWslPruneLaunch -Mode preview -KeepDays 30
Check 'exe is wsl.exe' $launch.Exe 'wsl.exe'
Check 'arg -e' $launch.Arguments[0] '-e'
Check 'arg bash' $launch.Arguments[1] 'bash'
Check 'arg -lc' $launch.Arguments[2] '-lc'
$m = [regex]::Match($launch.Arguments[3], "base64 -d <<< '([^']+)'")
Check 'payload is base64' $m.Success True
$bash = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($m.Groups[1].Value))
Check 'payload matches the bash' $bash $launch.Bash
Check 'preview mode' ($bash -match "MODE='preview'") True
Check 'keep days 30' ($bash -match 'DAYS=30') True
Check 'uv uses --no-config cache prune' ($bash -match '--no-config cache prune') True
Check 'npm cache verify' ($bash -match 'cache verify') True
Check 'claude backups path' ($bash -match '/\.claude/compaction-backups') True
Check 'personal backups path' ($bash -match '/\.claude-personal/compaction-backups') True
Check 'pip cache path' ($bash -match '/\.cache/pip') True
Check 'does not follow symlinks' ($bash -match '-type l -prune') True
Check 'does not cross mounts' ($bash -match '-xdev') True
Check 'refuses /mnt' ($bash -match '/mnt') True
Check 'no sudo' ($bash -match 'sudo') False
Check 'no apt' ($bash -match 'apt') False
$runBash = Get-WsWslPruneBash -Mode run -KeepDays 0
Check 'run mode' ($runBash -match "MODE='run'") True
Check 'keep days 0' ($runBash -match 'DAYS=0') True
$threw = $false
try { Get-WsWslPruneBash -Mode 'delete' -KeepDays 1 | Out-Null } catch { $threw = $true }
Check 'bad mode is refused' $threw True
$only = @(Select-WsWslDistroNames "Ubuntu`nWindows Subsystem for Linux has no installed distributions.`n-")
Check 'error sentence is not a distro' (($only -join ',') -eq 'Ubuntu') True
Check 'dash means no distro' (@(Select-WsWslDistroNames '-')).Count 0

$sample = @"
WSL_TOOL name=uv present=1
WSL_TOOL_PATH uv=/usr/bin/uv
WSL_TOOL_VERSION uv=uv 0.12.0
WSL_TOOL name=npm present=0
WSL_FILES label=claude count=2 bytes=100
WSL_FILES label=personal count=0 bytes=0 skipped=missing
WSL_FILES label=pip count=1 bytes=40
WSL_OK
"@
$parsed = ConvertFrom-WsWslPruneOutput $sample
Check 'parsed uv present' $parsed.UvPresent True
Check 'parsed uv path' $parsed.UvPath '/usr/bin/uv'
Check 'parsed npm absent' $parsed.NpmPresent False
Check 'parsed claude count' $parsed.ClaudeCount 2
Check 'parsed personal skipped' $parsed.PersonalSkipped 'missing'
$lines = @(Format-WsWslPreviewLines $parsed 30)
Check 'preview line count' $lines.Count 5
Check 'preview shows claude count' (($lines -join "`n") -match 'WSL ~/.claude/compaction-backups: 2 file\(s\), 100 B') True
Check 'preview says personal is not present' (($lines -join "`n") -match 'not present') True

# --- script runs: isolated home, fake uv, fake wsl ---
$saved = @{}
foreach ($k in 'USERPROFILE', 'LOCALAPPDATA', 'UV_CACHE_DIR', 'npm_config_cache', 'PATH', 'FAKE_TOOL_LOG', 'FAKE_UV_EXIT', 'FAKE_WSL_LOG', 'FAKE_WSL_EXIT', 'WORKSTATION_SKIP_DRIFT', 'WORKSTATION_WSL_DISTROS', 'WORKSTATION_WSL_EXE', 'UV_NO_CONFIG') {
    $saved[$k] = [Environment]::GetEnvironmentVariable($k)
}
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('prune-wsl-test-' + [guid]::NewGuid().ToString('N'))
try {
    $home_ = J $tmp 'home'; $local = J $home_ 'AppData' 'Local'; $bin = J $tmp 'bin'
    New-Item -ItemType Directory -Path $home_, $local, $bin -Force | Out-Null
    $toolLog = J $tmp 'tools.log'
    $wslLog = J $tmp 'wsl.log'
    if ($env:OS -eq 'Windows_NT') {
        Set-Content -LiteralPath (J $bin 'uv.cmd') -Value "@echo off`r`necho uv %*>> `"%FAKE_TOOL_LOG%`"`r`necho uv 0.12.5 (fake)`r`nexit /b 0" -Encoding ascii
        Set-Content -LiteralPath (J $bin 'npm.cmd') -Value "@echo off`r`necho npm %*>> `"%FAKE_TOOL_LOG%`"`r`nexit /b 0" -Encoding ascii
        # A real exe. wsl.cmd would re-parse the -lc argument and never start.
        # pwsh Add-Type cannot emit a console exe, so use the .NET Framework compiler.
        $wslExe = J $bin 'wslfake.exe'
        $fakeCs = J $bin 'FakeWsl.cs'
        Set-Content -LiteralPath $fakeCs -Encoding ascii -Value @'
using System;
using System.IO;
public class FakeWslMain {
    public static int Main(string[] args) {
        string log = Environment.GetEnvironmentVariable("FAKE_WSL_LOG");
        string payload = (args != null && args.Length >= 4) ? args[3] : "called";
        if (!string.IsNullOrEmpty(log)) File.AppendAllText(log, payload + Environment.NewLine);
        string exitCode = Environment.GetEnvironmentVariable("FAKE_WSL_EXIT");
        if (!string.IsNullOrEmpty(exitCode)) return int.Parse(exitCode);
        Console.WriteLine("WSL_TOOL name=uv present=1");
        Console.WriteLine("WSL_TOOL_PATH uv=/usr/bin/uv");
        Console.WriteLine("WSL_TOOL_VERSION uv=uv 0.12.0");
        Console.WriteLine("WSL_TOOL name=npm present=0");
        Console.WriteLine("WSL_FILES label=claude count=2 bytes=100");
        Console.WriteLine("WSL_FILES label=personal count=0 bytes=0 skipped=missing");
        Console.WriteLine("WSL_FILES label=pip count=1 bytes=40");
        Console.WriteLine("WSL_STEP name=uv status=ok");
        Console.WriteLine("WSL_STEP name=npm status=absent");
        Console.WriteLine("WSL_OK");
        return 0;
    }
}
'@
        $csc = Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
        if (-not (Test-Path -LiteralPath $csc)) { $csc = Join-Path $env:SystemRoot 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
        if (-not (Test-Path -LiteralPath $csc)) { 'FAIL csc.exe not found'; exit 1 }
        & $csc /nologo /target:exe ('/out:' + $wslExe) $fakeCs
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $wslExe)) { 'FAIL could not compile the wsl fake'; exit 1 }
    } else {
        $wslSh = @'
#!/bin/sh
printf '%s\n' "$4" >> "$FAKE_WSL_LOG"
if [ -n "${FAKE_WSL_EXIT:-}" ]; then
  exit "$FAKE_WSL_EXIT"
fi
cat << 'END'
WSL_TOOL name=uv present=1
WSL_TOOL_PATH uv=/usr/bin/uv
WSL_TOOL_VERSION uv=uv 0.12.0
WSL_TOOL name=npm present=0
WSL_FILES label=claude count=2 bytes=100
WSL_FILES label=personal count=0 bytes=0 skipped=missing
WSL_FILES label=pip count=1 bytes=40
WSL_STEP name=uv status=ok
WSL_STEP name=npm status=absent
WSL_OK
END
exit 0
'@
        [IO.File]::WriteAllText((J $bin 'wsl'), ($wslSh.Replace("`r", '') + "`n"))
        [IO.File]::WriteAllText((J $bin 'uv'), "#!/bin/sh`necho `"uv `$*`" >> `"`$FAKE_TOOL_LOG`"`necho `"uv 0.12.5 (fake)`"`nexit 0`n")
        [IO.File]::WriteAllText((J $bin 'npm'), "#!/bin/sh`necho `"npm `$*`" >> `"`$FAKE_TOOL_LOG`"`nexit 0`n")
        & chmod +x (J $bin 'wsl') (J $bin 'uv') (J $bin 'npm')
        $wslExe = J $bin 'wsl'
    }
    $env:USERPROFILE = $home_
    $env:LOCALAPPDATA = $local
    $env:UV_CACHE_DIR = J $tmp 'uvcache'
    $env:npm_config_cache = J $tmp 'npmcache'
    $env:PATH = $bin + [IO.Path]::PathSeparator + $saved['PATH']
    $env:FAKE_TOOL_LOG = $toolLog
    $env:FAKE_WSL_LOG = $wslLog
    $env:WORKSTATION_SKIP_DRIFT = '1'
    $env:WORKSTATION_WSL_EXE = $wslExe
    Remove-Item Env:FAKE_WSL_EXIT -ErrorAction SilentlyContinue

    # No distro: the fake must not start. '-' survives into a child process on Windows; '' does not.
    $env:WORKSTATION_WSL_DISTROS = '-'
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    $out = $o -join "`n"
    Check 'no distro exits 0' $LASTEXITCODE 0
    Check 'no distro message' ($out -match 'WSL: no distro') True
    Check 'no distro does not start wsl' (Test-Path $wslLog) False

    # A distro is listed. Decline runs the preview only.
    $env:WORKSTATION_WSL_DISTROS = 'Ubuntu'
    $o = 'n' | & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 2>&1
    $out = $o -join "`n"
    Check 'decline with distro exits 0' $LASTEXITCODE 0
    Check 'decline shows the wsl count' ($out -match 'WSL ~/.claude/compaction-backups: 2 file\(s\), 100 B') True
    Check 'decline shows pip count' ($out -match 'WSL ~/.cache/pip: 1 file\(s\)') True
    Check 'decline still asks y/N' ($out -match 'Clean these\? \[y/N\]') True
    $calls = @()
    if (Test-Path $wslLog) { $calls = @(Get-Content -LiteralPath $wslLog) }
    Check 'decline calls wsl once' $calls.Count 1
    if ($calls.Count -ge 1) {
        $got = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(([regex]::Match([string]$calls[0], "base64 -d <<< '([^']+)'")).Groups[1].Value))
        Check 'decline payload is the preview bash' ($got -match "MODE='preview'" -and $got -match 'DAYS=30') True
    }

    # Yes runs preview and then the clean.
    Remove-Item -LiteralPath $wslLog -Force -ErrorAction SilentlyContinue
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    $out = $o -join "`n"
    Check 'yes with distro exits 0' $LASTEXITCODE 0
    Check 'yes summary counts wsl files' ($out -match 'wsl: ok \(3 file\(s\)\)') True
    $calls = @()
    if (Test-Path -LiteralPath $wslLog) { $calls = @(Get-Content -LiteralPath $wslLog) }
    Check 'yes calls wsl twice' $calls.Count 2
    if ($calls.Count -ge 2) {
        $got = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String(([regex]::Match([string]$calls[1], "base64 -d <<< '([^']+)'")).Groups[1].Value))
        Check 'run payload is the run bash' ($got -match "MODE='run'" -and $got -match '--no-config cache prune') True
    }

    # A failing wsl step exits non-zero and does not pretend it worked.
    Remove-Item -LiteralPath $wslLog -Force -ErrorAction SilentlyContinue
    $env:FAKE_WSL_EXIT = '1'
    $o = & $pwsh -NoProfile -ExecutionPolicy Bypass -File $script -KeepDays 30 -Yes 2>&1
    $out = $o -join "`n"
    Check 'wsl failure exits 1' $LASTEXITCODE 1
    Check 'wsl failure is reported' ($out -match 'WSL: preview failed') True
    Remove-Item Env:FAKE_WSL_EXIT -ErrorAction SilentlyContinue
} finally {
    foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k]) }
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

# --- bash body, temp home only. Git Bash on Windows; the WSL launcher is not used. ---
$py = @(Get-Command python, python3 -ErrorAction SilentlyContinue | Select-Object -First 1).Source
$bash = $null
if ($py) {
    $bashOut = & $py (Join-Path $root 'scripts/find_git_bash.py') 2>&1
    if ($LASTEXITCODE -eq 0) { $bash = ("$bashOut").Trim() }
}
Check 'bash for the body test' ([bool]$bash) True
if ($bash) {
    $work = Join-Path ([IO.Path]::GetTempPath()) ('prune-wsl-bash-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $work -Force | Out-Null
    try {
        $previewFile = Join-Path $work 'preview.sh'
        $runFile = Join-Path $work 'run.sh'
        [IO.File]::WriteAllText($previewFile, (Get-WsWslPruneBash -Mode preview -KeepDays 30) + "`n")
        [IO.File]::WriteAllText($runFile, (Get-WsWslPruneBash -Mode run -KeepDays 30) + "`n")
        $driver = @'
#!/bin/sh
set -eu
preview=$1
run=$2
root=$(mktemp -d)
bin="$root/bin"
home="$root/home"
mkdir -p "$bin" "$home/.claude/compaction-backups/old" "$home/.claude/compaction-backups/.state" \
  "$home/.claude-personal/compaction-backups" "$home/.cache/pip" "$root/outside"
printf 'old\n' > "$home/.claude/compaction-backups/old/a.txt"
printf 'state\n' > "$home/.claude/compaction-backups/.state/s.txt"
printf 'new\n' > "$home/.claude/compaction-backups/new.txt"
printf 'pip\n' > "$home/.cache/pip/p.txt"
printf 'personal\n' > "$home/.claude-personal/compaction-backups/p.txt"
printf 'secret\n' > "$root/outside/secret"
ln -s "$root/outside" "$home/.claude/compaction-backups/linked"
ln -s "$root/outside/secret" "$home/.claude/compaction-backups/secret-link"
touch -d '40 days ago' \
  "$home/.claude/compaction-backups/old/a.txt" \
  "$home/.claude/compaction-backups/.state/s.txt" \
  "$home/.cache/pip/p.txt" \
  "$home/.claude-personal/compaction-backups/p.txt"
touch -d '1 day ago' "$home/.claude/compaction-backups/new.txt"
cat > "$bin/uv" << 'END'
#!/bin/sh
echo "$*" >> "$FAKE_UV_LOG"
if [ "$1" = "--no-config" ] && [ "$2" = "--version" ]; then
  echo "uv 0.12.5 (fake)"
fi
exit 0
END
cat > "$bin/npm" << 'END'
#!/bin/sh
echo "$*" >> "$FAKE_NPM_LOG"
exit 0
END
chmod +x "$bin/uv" "$bin/npm"
: > "$root/uv.log"
: > "$root/npm.log"
run_one() {
  HOME="$home" PATH="$bin:$PATH" FAKE_UV_LOG="$root/uv.log" FAKE_NPM_LOG="$root/npm.log" bash "$1"
}
run_one "$preview" > "$root/preview.out"
test -f "$home/.claude/compaction-backups/old/a.txt"
if grep -q 'cache prune' "$root/uv.log"; then
  echo 'preview ran uv cache prune'
  exit 1
fi
if HOME=/mnt/nowhere bash "$run" > "$root/mnt.out"; then
  echo 'mnt home should fail'
  exit 1
fi
grep -q 'WSL_ERROR home is under /mnt' "$root/mnt.out"
ln -s "$home" "$root/homelink"
if HOME="$root/homelink" bash "$run" > "$root/link.out"; then
  echo 'symlink home should fail'
  exit 1
fi
grep -q 'WSL_ERROR home is a symlink' "$root/link.out"
test -f "$home/.claude/compaction-backups/old/a.txt"
: > "$root/uv.log"
: > "$root/npm.log"
run_one "$run" > "$root/run.out"
test ! -e "$home/.claude/compaction-backups/old/a.txt"
test ! -d "$home/.claude/compaction-backups/old"
test -f "$home/.claude/compaction-backups/new.txt"
test ! -e "$home/.claude/compaction-backups/.state/s.txt"
test -d "$home/.claude/compaction-backups/.state"
test -f "$root/outside/secret"
test -L "$home/.claude/compaction-backups/linked"
test -L "$home/.claude/compaction-backups/secret-link"
test ! -e "$home/.cache/pip/p.txt"
test ! -e "$home/.claude-personal/compaction-backups/p.txt"
grep -q -- '--no-config cache prune' "$root/uv.log"
grep -q 'cache verify' "$root/npm.log"
grep -q 'WSL_OK' "$root/run.out"
echo BASH_BEHAVIOR_OK
rm -rf "$root"
'@
        $driverFile = Join-Path $work 'driver.sh'
        [IO.File]::WriteAllText($driverFile, ($driver.Replace("`r", '') + "`n"))
        & chmod +x $driverFile $previewFile $runFile
        $bout = & $bash $driverFile $previewFile $runFile 2>&1
        Check 'bash behavior exits 0' $LASTEXITCODE 0
        Check 'bash behavior ok' (($bout -join "`n") -match 'BASH_BEHAVIOR_OK') True
        if ($LASTEXITCODE -ne 0) { Write-Output ($bout -join "`n") }
    } finally {
        Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
