---
name: desktop-icon-billiards
description: 安装、运行、打包和改造「桌面图标台球」(Desktop Icon Billiards) —— 一款把 Windows 桌面图标变成台球、可在桌面上开杆击球的单文件小游戏。当用户要求安装/部署/运行/重新打包该程序，或要给它换图标、改击球音效、排查启动报错（tkinter、pythoncom、win32com.shell 缺失等）、发布到 GitHub 时使用。
---

# 桌面图标台球 · Desktop Icon Billiards

Windows 10/11 x64 的桌面小游戏：桌面图标变成台球，白球瞄准后蓄力击球，图标滚动、碰撞、进袋，退出后桌面恢复原样。技术栈 Python + tkinter 覆盖层 + pywin32 Shell COM + PyInstaller 单文件打包。仓库根目录的 `game/` 是完整可构建源码。

## 先确认环境

- 目标必须是 Windows x64；Shell COM 相关功能在 Linux/macOS 上无法运行。
- 判断"装没装、跑没跑"只看三处：进程 `DesktopIconBilliards`、`%TEMP%\DesktopIconBilliards\error.log`、`%TEMP%\DesktopIconBilliards\diag.log`。
- 不要用 `Start-Process` 直接拉起 exe：会被宿主会话连带杀掉。始终用 `Start-Process explorer.exe -ArgumentList '"<exe 绝对路径>"'`。

## 安装 / 部署

```powershell
pwsh -File scripts/install.ps1 -ExePath .\game\dist\DesktopIconBilliards-<version>-win-x64.exe -Launch
```

脚本会结束旧进程、把 exe 复制到 `%LOCALAPPDATA%\Programs\DesktopIconBilliards\DesktopIconBilliards.exe`、重建桌面（读注册表里的真实桌面路径，不假设是 `C:\Users\<user>\Desktop`）与开始菜单快捷方式，并用 explorer 启动。没有现成 exe 时传 `-DownloadUrl <release 资源直链>`。

装完跑一次自检：

```powershell
pwsh -File scripts/verify.ps1
```

通过标准：进程存在、窗口类 `DesktopIconBilliardsOverlay` 出现、`SysListView32` 被隐藏、`error.log` 不存在或为空。

## 从源码重新打包

```powershell
pwsh -File scripts/build-release.ps1
```

首次会自动建 `.venv`（uv 管理的 CPython 3.12）再调 `game/build.ps1 -SkipDeps`，产物在 `game/dist/`。版本号唯一来源是 `game/dib/__init__.py` 的 `__version__`，改版本只改这一处。

打包有四个必踩的坑，动 spec 之前先读 [references/packaging.md](references/packaging.md)：

1. 用系统自带 Python 打包会导致 tkinter 缺 Tcl/Tk 运行时报错，必须用 uv 下载的独立 CPython 3.12。
2. pywin32 缺 `pythoncom`/`pywintypes`：spec 需要把 `site-packages\pywin32_system32\*.dll` 作为 binaries 带进去，并复制一份到根目录供扩展加载。
3. `win32com.shell` 来自 `win32comext`，frozen 后 import 必失败：spec 把 `win32comext\shell` 当 datas 打包，`dib/shell.py` 里做降级 import。
4. 静音/音频依赖 Windows MCI，`setaudio volume` 在 waveaudio 上不支持，音量必须烘焙进样本。

## 音效

击球、碰撞、撞库、进袋音效在 `game/dib/audio.py`，首次播放时合成 16bit/44.1kHz 单声道 WAV 落到 `%TEMP%\DesktopIconBilliards\sounds\`，通过 MCI 十声道别名池播放（失败回退 winsound）。杆头击球用的是录音样本 `game/assets/shot-cue.wav`，合成音只是兜底。改音色或换样本的完整做法见 [references/sound-engine.md](references/sound-engine.md)。

`Ctrl+Alt+M` 静音，环境变量 `DIB_SOUND=0` 直接静默启动。

## 图标

- `game/assets/desktop-icon-billiards.png`：1024×1024 圆角透明原图。
- `game/assets/desktop-icon-billiards.ico`：7 个尺寸（16/24/32/48/64/128/256），由 `game/tools/make_icon.py` 生成。
- spec 用该 ico 内嵌到 exe；换图后必须重新生成 ico 再打包，否则任务栏和快捷方式还是旧图标。

## 发布到 GitHub

仓库结构已按"技能 + 可构建源码"组织：`SKILL.md`（agent 入口）、`README.md`（人读）、`game/`（源码）、`scripts/`、`references/`。发布流程：

```powershell
git init; git add -A; git commit -m "feat: desktop icon billiards skill v0.2.9"
git remote add origin https://github.com/<user>/<repo>.git; git push -u origin main
```

exe 走 GitHub Releases 附件（21.7 MB），不要提交进仓库；`game/dist`、`game/build`、`game/.venv` 已在 `.gitignore` 中排除。上游为 MIT；仓库与程序内署名已统一为 @mingjiang-ailab（LICENSE 同时保留上游 LXG 声明）。

## 故障速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 启动弹 `No module named 'tkinter'` | 打包用的 Python 无 Tcl/Tk | 用 uv 的独立 Python 3.12 重建 |
| 启动弹 `Module 'pythoncom' isn't in frozen sys.path` | COM DLL 未收集 | spec 加 `pywin32_system32\*.dll` |
| 启动弹 `No module named 'win32com.shell'` | win32comext 未随包 | 按 references/packaging.md 打 datas + 降级 import |
| 进程秒退、无窗口 | 看 `error.log` 栈；`diag.log` 记每一步启动阶段 | 按栈定位 |
| 桌面图标没变球 | 覆盖层未挂到 Progman/WorkerW | 检查 `diag.log` 里 `desktop listview` 一行 |
| 击球无声 | MCI 设备被占用或静音 | 看 `diag.log` 的 `mci waveaudio unavailable` |
