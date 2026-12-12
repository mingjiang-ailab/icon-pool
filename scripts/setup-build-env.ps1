#Requires -Version 7.0
<#
.SYNOPSIS
    用 uv 建一个可打包的 Python 3.12 环境（系统 Python 打出来的包会缺 Tcl/Tk）。

.DESCRIPTION
    要点：
    - 必须用 uv 管理的独立 CPython 3.12；系统 Python 缺 Tcl/Tk 运行时，
      打出的 exe 启动即报 "No module named 'tkinter'"。
    - pywin32 的 wheel 在非 pip 安装路径下不会跑 postinstall，缺 pywin32.pth，
      import win32api 会失败；用 ensurepip + pip 强制重装一次。
    - 可选环境变量 UV_PYTHON_INSTALL_MIRROR 走镜像下载解释器。

.EXAMPLE
    pwsh -File scripts/setup-build-env.ps1
#>
[CmdletBinding()]
param(
    [string]$PythonVersion = '3.12'
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$gameDir = Join-Path $repoRoot 'game'
$venvPython = Join-Path $gameDir '.venv\Scripts\python.exe'

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) {
    $candidate = Get-ChildItem -Path $env:LOCALAPPDATA, $env:USERPROFILE -Filter 'uv.exe' -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($candidate) { $uv = $candidate.FullName }
}
if (-not $uv) {
    throw '未找到 uv。请先安装：winget install --id=astral-sh.uv -e，或 pip install uv。'
}
Write-Host "uv：$uv"

Push-Location $gameDir
try {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        & $uv venv --managed-python --python $PythonVersion .venv
        if ($LASTEXITCODE -ne 0) { throw 'uv venv 失败（下载解释器可能被网络阻断，可设置 UV_PYTHON_INSTALL_MIRROR）' }
    }

    # uv pip 装的 pywin32 不跑 postinstall，这里改用 ensurepip 的 pip 重装。
    & $venvPython -m ensurepip --upgrade | Out-Null
    & $venvPython -m pip install --quiet --upgrade pip
    & $venvPython -m pip install --quiet -r requirements-build.txt
    & $venvPython -m pip install --quiet --force-reinstall --no-deps pywin32==312

    & $venvPython -c "import tkinter, win32api, win32com.client, PyInstaller; print('env ok', tkinter.TkVersion, PyInstaller.__version__)"
    if ($LASTEXITCODE -ne 0) { throw '构建环境自检失败：见上面的 traceback' }
}
finally {
    Pop-Location
}

Write-Host "构建环境就绪：$venvPython"