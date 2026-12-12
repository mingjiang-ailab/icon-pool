#Requires -Version 7.0
<#
.SYNOPSIS
    安装并启动桌面图标台球（Desktop Icon Billiards）。

.DESCRIPTION
    把 exe 复制到 %LOCALAPPDATA%\Programs\DesktopIconBilliards\，结束旧进程，
    按注册表里的真实桌面路径重建快捷方式，然后用 explorer 拉起程序
    （直接 Start-Process 会被宿主会话连带杀掉）。

.PARAMETER ExePath
    本地 exe 路径。省略时自动取 game\dist\ 下版本号最大的一个。

.PARAMETER DownloadUrl
    ExePath 不存在时从这里下载（GitHub Release 资源直链）。

.PARAMETER Launch
    安装完成后立即启动。

.EXAMPLE
    pwsh -File scripts/install.ps1 -Launch
#>
[CmdletBinding()]
param(
    [string]$ExePath,
    [string]$DownloadUrl,
    [switch]$Launch
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot

function Resolve-DesktopDirectory {
    # 桌面可能被重定向到 D:\ 等非系统盘，不能假设 %USERPROFILE%\Desktop。
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
    $raw = (Get-ItemProperty -Path $key -Name 'Desktop' -ErrorAction SilentlyContinue).Desktop
    if ($raw) {
        return [Environment]::ExpandEnvironmentVariables($raw)
    }
    return [Environment]::GetFolderPath('Desktop')
}

if (-not $ExePath) {
    $candidates = Get-ChildItem -Path (Join-Path $repoRoot 'game\dist') -Filter 'DesktopIconBilliards-*-win-x64.exe' -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending
    if (-not $candidates) {
        throw '没有找到 exe：请用 -ExePath 指定，或用 -DownloadUrl 提供下载地址。'
    }
    $ExePath = $candidates[0].FullName
}

if (-not (Test-Path -LiteralPath $ExePath)) {
    if (-not $DownloadUrl) { throw "exe 不存在且未提供 -DownloadUrl：$ExePath" }
    $temp = Join-Path $env:TEMP 'DesktopIconBilliards-download.exe'
    Write-Host "下载 $DownloadUrl"
    Invoke-WebRequest -Uri $DownloadUrl -OutFile $temp -UseBasicParsing
    $ExePath = $temp
}

$source = Get-Item -LiteralPath $ExePath
$installDir = Join-Path $env:LOCALAPPDATA 'Programs\DesktopIconBilliards'
$target = Join-Path $installDir 'DesktopIconBilliards.exe'
New-Item -ItemType Directory -Force -Path $installDir | Out-Null

Get-Process -Name DesktopIconBilliards -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 800
Copy-Item -LiteralPath $source.FullName -Destination $target -Force

$version = (Get-Item -LiteralPath $target).VersionInfo.FileVersion
$hash = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash

$shortcuts = @(
    (Join-Path (Resolve-DesktopDirectory) '桌面图标台球.lnk'),
    (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Desktop Icon Billiards\桌面图标台球.lnk')
)
$shell = New-Object -ComObject WScript.Shell
foreach ($path in $shortcuts) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $path) | Out-Null
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $target
    $link.WorkingDirectory = $installDir
    $link.IconLocation = "$target,0"
    $link.Description = '桌面图标台球'
    $link.Save()
}

Write-Host "安装完成：$target"
Write-Host "版本：$version"
Write-Host "SHA-256：$hash"
Write-Host "快捷方式：$($shortcuts -join ' | ')"

if ($Launch) {
    Start-Process -FilePath 'explorer.exe' -ArgumentList "`"$target`""
    Start-Sleep -Seconds 8
    $running = @(Get-Process -Name DesktopIconBilliards -ErrorAction SilentlyContinue)
    Write-Host "进程数：$($running.Count)"
}