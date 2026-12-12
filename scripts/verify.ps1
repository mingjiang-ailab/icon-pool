#Requires -Version 7.0
<#
.SYNOPSIS
    自检桌面图标台球是否真的跑起来了。

.DESCRIPTION
    判断依据不是"看到了窗口"，而是四个客观信号：
    1. DesktopIconBilliards 进程存在；
    2. 桌面下出现了 DesktopIconBilliardsOverlay 覆盖层窗口；
    3. 原 SysListView32 被隐藏（说明图标已被接管）；
    4. %TEMP%\DesktopIconBilliards\error.log 不存在或为空。

.EXAMPLE
    pwsh -File scripts/verify.ps1
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public static class DesktopProbe
{
    [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb, IntPtr p);
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr h, EnumProc cb, IntPtr p);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);

    delegate bool EnumProc(IntPtr h, IntPtr p);

    public static List<string> Scan()
    {
        var result = new List<string>();
        var tops = new List<IntPtr>();
        EnumWindows((h, p) => { tops.Add(h); return true; }, IntPtr.Zero);
        foreach (var top in tops)
        {
            var cls = ClassOf(top);
            if (cls != "Progman" && cls != "WorkerW") continue;
            Walk(top, result);
        }
        return result;
    }

    static void Walk(IntPtr parent, List<string> result)
    {
        EnumChildWindows(parent, (h, p) =>
        {
            var cls = ClassOf(h);
            if (cls == "SHELLDLL_DefView" || cls.StartsWith("DesktopIconBilliards") || cls == "SysListView32")
            {
                result.Add(cls + "|" + (IsWindowVisible(h) ? "visible" : "hidden"));
            }
            return true;
        }, IntPtr.Zero);
    }

    static string ClassOf(IntPtr h)
    {
        var sb = new StringBuilder(256);
        GetClassName(h, sb, sb.Capacity);
        return sb.ToString();
    }
}
'@

$processes = @(Get-Process -Name DesktopIconBilliards -ErrorAction SilentlyContinue)
$windows = [DesktopProbe]::Scan()
$overlays = @($windows | Where-Object { $_ -like 'DesktopIconBilliardsOverlay*' })
$listviews = @($windows | Where-Object { $_ -like 'SysListView32*' })
$hidden = @($listviews | Where-Object { $_ -like '*|hidden' })
$errorLog = Join-Path $env:TEMP 'DesktopIconBilliards\error.log'
$errorText = if (Test-Path -LiteralPath $errorLog) { (Get-Content -LiteralPath $errorLog -Raw).Trim() } else { '' }
$diagLog = Join-Path $env:TEMP 'DesktopIconBilliards\diag.log'
$diagTail = if (Test-Path -LiteralPath $diagLog) { (Get-Content -LiteralPath $diagLog -Tail 6) -join "`n" } else { '(无 diag.log)' }

$checks = [ordered]@{
    '进程存在' = $processes.Count -gt 0
    '覆盖层窗口' = $overlays.Count -gt 0
    '桌面图标已接管' = ($listviews.Count -gt 0 -and $hidden.Count -eq $listviews.Count)
    '无错误日志' = [string]::IsNullOrWhiteSpace($errorText)
}
foreach ($name in $checks.Keys) {
    $mark = if ($checks[$name]) { 'PASS' } else { 'FAIL' }
    Write-Host ("[{0}] {1}" -f $mark, $name)
}
Write-Host "进程数：$($processes.Count)；覆盖层：$($overlays.Count)；列表视图：$($listviews.Count)（隐藏 $($hidden.Count)）"
if (-not [string]::IsNullOrWhiteSpace($errorText)) {
    Write-Host "--- error.log ---"
    Write-Host ($errorText -split "`n" | Select-Object -Last 12 | Out-String)
}
Write-Host "--- diag.log 末尾 ---"
Write-Host $diagTail

if ($checks.Values -contains $false) { exit 1 }