#Requires -Version 7.0
<#
.SYNOPSIS
    一键打包桌面图标台球并输出产物信息。

.DESCRIPTION
    版本号来自 game/dib/__init__.py 的 __version__，只改那一处。
    首次运行会自动调用 setup-build-env.ps1 建 Python 3.12 环境。

.EXAMPLE
    pwsh -File scripts/build-release.ps1
#>
[CmdletBinding()]
param(
    [switch]$ForceSetup
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$gameDir = Join-Path $repoRoot 'game'
$venvPython = Join-Path $gameDir '.venv\Scripts\python.exe'

if ($ForceSetup -or -not (Test-Path -LiteralPath $venvPython)) {
    & pwsh -NoProfile -File (Join-Path $PSScriptRoot 'setup-build-env.ps1')
    if ($LASTEXITCODE -ne 0) { throw '构建环境初始化失败' }
}

Push-Location $gameDir
try {
    & pwsh -NoProfile -File .\build.ps1 -SkipDeps
    if ($LASTEXITCODE -ne 0) { throw 'build.ps1 失败' }

    $version = (Select-String -Path 'dib\__init__.py' -Pattern "__version__ = '([0-9.]+)'").Matches[0].Groups[1].Value
    $exe = Join-Path $gameDir "dist\DesktopIconBilliards-$version-win-x64.exe"
    if (-not (Test-Path -LiteralPath $exe)) { throw "未找到产物：$exe" }

    $item = Get-Item -LiteralPath $exe
    $hash = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash
    Write-Host ''
    Write-Host '打包完成'
    Write-Host "  文件：$($item.FullName)"
    Write-Host "  版本：$version"
    Write-Host "  大小：$([math]::Round($item.Length / 1MB, 1)) MB（$($item.Length) 字节）"
    Write-Host "  SHA-256：$hash"
}
finally {
    Pop-Location
}