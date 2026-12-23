# Preflight shortcuts check: only a shortcut that runs another Workstation toolkit is a CONFLICT. A shortcut to another
# product's script with the same file name (pc-setup.ps1) is ignored (D-2026-12-23-shortcut-owner).
# Temp folders only: a temp user home with its own Desktop. The real Desktop is never read or changed.
# Usage: pwsh -NoProfile -File workstation/health/tests/test-preflight-shortcuts.ps1 [-Preflight <other preflight.ps1>]
param([string]$Preflight)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
if (-not $Preflight) { $Preflight = Join-Path $repo 'preflight.ps1' }
$pkg = Split-Path -Parent $Preflight
$fail = 0
function Check([string]$What, $Got, $Want) { if ("$Got" -eq "$Want") { "PASS $What" } else { "FAIL $What (got '$Got', want '$Want')"; $script:fail++ } }

$wsh = $null
try { $wsh = New-Object -ComObject WScript.Shell } catch { }
if (-not $wsh) { 'SKIP shortcut findings (Windows only: .lnk files)'; 'ALL PASS'; exit 0 }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ('pf-sc-' + [guid]::NewGuid().ToString('N'))
try {
    $user = Join-Path $tmp 'user'
    $desk = Join-Path $user 'Desktop'
    $projects = Join-Path $user 'Projects'
    New-Item -ItemType Directory -Path $desk, $projects -Force | Out-Null

    function New-Script([string]$Path) {
        New-Item -ItemType Directory -Path (Split-Path $Path -Parent) -Force | Out-Null
        [IO.File]::WriteAllText($Path, "# test`n")
        return $Path
    }
    function New-Link([string]$Name, [string]$Script) {
        $s = $wsh.CreateShortcut((Join-Path $desk "$Name.lnk"))
        $s.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
        $s.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""
        $s.Save()
    }

    # Another product: same script name, no Workstation toolkit around it.
    New-Link 'Other product setup' (New-Script (Join-Path $projects 'active\other-product\pc-setup.ps1'))
    # A second Workstation package: toolkit.psd1 above the toolkit folder.
    $second = Join-Path $projects 'active\workstation-two'
    $null = New-Script (Join-Path $second 'toolkit.psd1')
    New-Link 'Second toolkit setup' (New-Script (Join-Path $second 'workstation\pc-setup.ps1'))
    New-Link 'Second toolkit health' (New-Script (Join-Path $second 'workstation\health\workstation-status.ps1'))
    # A second toolkit folder copied without its package: no toolkit.psd1, only the toolkit's own files.
    $bare = Join-Path $projects 'toolkit-copy'
    $null = New-Script (Join-Path $bare 'health\workstation-common.ps1')
    New-Link 'Copied toolkit setup' (New-Script (Join-Path $bare 'pc-setup.ps1'))
    # Old folder, old script name and old shortcut name.
    New-Link 'Old folder status' (New-Script (Join-Path $projects '_workstation\health\workstation-status.ps1'))
    New-Link 'Old script' (New-Script (Join-Path $projects 'elsewhere\bridge-start.ps1'))
    New-Link 'Bridge Status' (New-Script (Join-Path $projects 'elsewhere\pc-setup.ps1'))
    # Its script is gone, so its owner cannot be told.
    New-Link 'Gone setup' (Join-Path $projects 'active\gone\pc-setup.ps1')
    # This toolkit's own shortcuts: the Desktop one, and a loose one under another name.
    New-Link 'Workstation setup' (Join-Path $pkg 'workstation\pc-setup.ps1')
    New-Link 'My loose setup' (Join-Path $pkg 'workstation\pc-setup.ps1')

    $want = [ordered]@{
        'Other product setup'   = ''
        'Second toolkit setup'  = 'CONFLICT'
        'Second toolkit health' = 'CONFLICT'
        'Copied toolkit setup'  = 'CONFLICT'
        'Old folder status'     = 'WARN'
        'Old script'            = 'WARN'
        'Bridge Status'         = 'WARN'
        'Gone setup'            = 'WARN'
        'Workstation setup'     = 'ALREADY-INSTALLED'
        'My loose setup'        = 'WARN'
    }
    # The owner's shortcut runs Windows PowerShell 5.1; CI runs pwsh. Check both when both are here.
    foreach ($exe in @(Get-Command powershell, pwsh -CommandType Application -ErrorAction SilentlyContinue | Group-Object Name | ForEach-Object { $_.Group[0].Source })) {
        $rep = Join-Path $tmp ('report-' + [IO.Path]::GetFileNameWithoutExtension($exe))
        New-Item -ItemType Directory -Path $rep -Force | Out-Null
        & $exe -NoProfile -ExecutionPolicy Bypass -File $Preflight -UserHome $user -ProjectsRoot $projects -ReportDir $rep | Out-Null
        $lines = @(Get-ChildItem -LiteralPath $rep -Filter 'preflight-report-*.txt' | ForEach-Object { Get-Content -LiteralPath $_.FullName })
        $tag = Split-Path $exe -Leaf
        Check "$tag wrote a report" ($lines.Count -gt 0) True
        foreach ($name in $want.Keys) {
            $rx = '^\[([A-Z-]+)\] shortcuts: ' + [regex]::Escape((Join-Path $desk "$name.lnk")) + ' -- '
            $got = @($lines | ForEach-Object { $m = [regex]::Match($_, $rx); if ($m.Success) { $m.Groups[1].Value } }) -join ','
            Check "$tag '$name'" $got $want[$name]
        }
    }

    # Only the other product's shortcut on the Desktop: it is not counted as one of ours.
    Get-ChildItem -LiteralPath $desk -Filter *.lnk | Where-Object { $_.BaseName -ne 'Other product setup' } | Remove-Item -Force
    $pre = & $Preflight -UserHome $user -ProjectsRoot $projects -ReportDir $tmp -PassThru
    Check 'another product alone gives no shortcut conflict' @($pre.Findings | Where-Object { $_.Area -eq 'shortcuts' -and $_.Class -eq 'CONFLICT' }).Count 0
} finally {
    Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
if ($fail) { "FAILED: $fail"; exit 1 } else { 'ALL PASS'; exit 0 }
