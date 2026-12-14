---
name: icon-pool
description: Icon Pool v1.0 —— 把 Windows 桌面图标池变成台球桌的小游戏（桌面图标台球 / Desktop Icon Billiards）。每局从「动漫明星 / 体育大佬」两队中随机或按设置选一队（7 球），与随机抽出的 7 个桌面图标组队，加黑 8 按 16 球规则摆架，白球蓄力击球、图标滚动碰撞进袋，退出后桌面完全还原；主球与黑 8 都支持用照片 DIY，黑 8 提前入袋摆回原位不计罚时。当用户要求安装/部署/运行/重新打包、换程序图标或打赏海报、改击球或进袋音效、调整球体大小与摆球、DIY 白球黑 8、选队伍、排查启动报错（tkinter / pythoncom / win32com.shell 缺失），或把这套技能发布到 GitHub 时使用。
---

# Icon Pool v1.0 · 桌面图标台球

Windows 10/11 x64 的桌面小游戏：桌面图标池变成台球，白球瞄准蓄力击球，图标滚动、碰撞、进袋，退出后桌面恢复原样。技术栈 Python + tkinter 覆盖层 + pywin32 Shell COM + PyInstaller 单文件打包。仓库根目录的 `game/` 是完整可构建源码（当前 0.4.10，球径按 70% 绘制、球面与碰撞圆同径，所有球体统一 3D 球面光影，球缘为拟态玻璃：半透明边加折射亮环，无黑色描边，黑 8 是黑色玻璃球；顶部工具栏与清台成绩卡都换成浅色「液态玻璃」——乳白玻璃片 + 白亮边 + 圆角彩虹折射（`dib/liquid.py` 的 `sheet/capsule/_ring`），按钮是饱和渐变胶囊配白字，深色文字；工具栏仍是逐像素透明的真玻璃条（`dib/layer.py` 的 `LayeredSurface` + `UpdateLayeredWindow`），开球后自动折叠成一枚玻璃小条、鼠标靠近 56px 自动展开；成绩卡窗口为浅色 chrome，带聚光灯、光标拖尾与磁吸按钮，不随鼠标倾斜）。

## 先确认环境

- 目标必须是 Windows x64；Shell COM 相关功能在 Linux/macOS 上无法运行。
- 判断"装没装、跑没跑"只看三处：进程 `DesktopIconBilliards`、`%TEMP%\DesktopIconBilliards\error.log`、`%TEMP%\DesktopIconBilliards\diag.log`。
- 不要用 `Start-Process` 直接拉起 exe：会被宿主会话连带杀掉。始终用 `Start-Process explorer.exe -ArgumentList '"<exe 绝对路径>"'`。

## 开球的阵容、摆球与桌面部署

一局固定 15 颗目标球 + 1 颗主球，启动时在桌面覆盖层上组阵（`dib/teams.py` + `dib/overlay.py` + `dib/table.py`）：

1. 队伍球：从 `game/assets/teams/anime`（动漫明星）或 `game/assets/teams/sports`（体育大佬）取 7 个 `01.ico…07.ico`，按 `dib/teams.py` 的 `ROSTER` 命名上球（球面右下角带 1–7 号与名字）。选队读 `%APPDATA%\DesktopIconBilliards\ui.json` 的 `team`，可选 `random`/`anime`/`sports`；工具栏「选队」切换后点「重新开始」即重建阵型（`overlay.reload_roster()`），无需重启程序；选「每局随机」则每局重新抽队。
2. 桌面球：从真实桌面项里随机抽 7 个 Shell 缩略图，圆形裁成球面；桌面不足 7 个时循环复用，不新建任何桌面文件。
3. 黑 8：`dib/art.py` 的 `eight_art()` 绘制，摆在第三排正中（`teams.EIGHT_SLOT = 4`）；两队各占一颗后排角球，符合 16 球摆架的“8 号居中、底角分属两队”惯例。
4. 摆球几何：列距 `√3·r`、行距 `2r`，相邻球心距恰好等于直径；三角架顶点球放在台面 3/4 处的置球点上（`start_x = left + width*.75`），向右展开且离底库留出余量，不贴后台边缘。两队与桌面图标按相邻异色交替，同色相邻对已降到最少。
5. 黑 8 规则：只有其余 14 颗球全部进袋后打黑 8 才有效；提前入袋由 `_black_eight_foul()` 摆回起始点，不加任何固定罚时；`play_ms` 只统计第一杆到最后一颗球落袋的真实时间，成绩按原程序口径提交到 `https://billiards-rank-api.liuxiaogang.com`。全球排名默认开启（`ui.json` 无 `enabled` 字段即视为开），工具栏「排名」可手动关闭。
6. 部署方式是在 `Progman`/`WorkerW` 下挂一层子窗口覆盖层，隐藏 `SysListView32`，所以看起来就是“桌面本身变成了球台”；真实桌面文件在游戏期间不被移动或修改，退出后覆盖层销毁、`SysListView32` 复位。
7. 安装脚本同时重建桌面快捷方式与开始菜单项，快捷方式目标指向 `%LOCALAPPDATA%\Programs\DesktopIconBilliards\DesktopIconBilliards.exe`，图标取自 exe 内嵌 ico（深绿台呢 + 黑 8 号球海报风格）。

球面光影统一走 `dib/art.py` 的 `sphere_shade()`：队伍球、桌面图标球、白球与黑 8 的 DIY 照片都用同一套漫反射 + 高光 + 轮廓光，换图不会变成贴纸。`circle_ball()` 只是它的别名。

球缘走拟态玻璃而非描边：`_shade_maps()` 同时产出 multiply / add / alpha 三张图，alpha 从 r=0.90 起渐降到 0.60 做出透光边，add 在 r≈0.90 叠一圈窄折射亮环（右下更强）。不再有 `outline` 参数。黑 8 用深色面色 `(23,23,26)` 走同一套光影，只在中心留 40% 球径的白色「8」徽标；DIY 球面由 `dib/teams.py` 的 `face_texture()` 满幅圆形裁切，不烘黑底圈与白内圈。

球面大小与碰撞半径由 `game/dib/table.py` 的 `BALL_SCALE` 控制（默认 `.70`）：`radius` 决定碰撞，`tile` 固定取 `radius * 2`，两者绑在一起才能“看着贴上、实际也贴上”。

## 全球排名

成绩默认提交到 `https://billiards-rank-api.liuxiaogang.com`（原程序接口），指标是第一杆到最后一颗球落袋的真实用时 ÷ 球数。工具栏「排名」可关闭。

源站会间歇性返回 Cloudflare 522 与空响应体，`dib/rank.py` 因此对 5xx/网络错误自动重试（HTTP 层 3 次 + 提交层 3 次退避），空响应体归为错误码 `server` 而不是 `bad_response`；设备密钥失效（401 `unauthorized`）会自动重新注册再发。排查成绩没上榜先看 `%TEMP%\DesktopIconBilliards\rank.log` 与结果卡文案。
## 关键球 DIY（白球 / 黑 8）

- 工具栏「开球设置 → 白球外观 / 黑8外观」选图，`dib/white_ball.py` 的 `CropDialog` 拖拽缩放裁切，`dib/teams.py` 的 `face_texture()` 把照片压进内切圆并烘出球边（白球白边、黑 8 黑边 + “8”徽标）。
- 成品存 `%APPDATA%\DesktopIconBilliards\white-ball.png` / `eight-ball.png`，默认无文件即纯白球与标准黑 8。
- 运行中改图通过 `request_white_texture()` / `request_eight_texture()` 队列热替换，不需要重开程序。

## 安装 / 部署

```powershell
pwsh -File scripts/install.ps1 -ExePath .\game\dist\DesktopIconBilliards-<version>-win-x64.exe -Launch
```

脚本会结束旧进程、把 exe 复制到 `%LOCALAPPDATA%\Programs\DesktopIconBilliards\DesktopIconBilliards.exe`、重建桌面（读注册表 `User Shell Folders` 里的真实桌面路径，桌面可能不在 `C:\Users\<user>\Desktop`）与开始菜单快捷方式，并用 explorer 启动。没有现成 exe 时传 `-DownloadUrl <release 资源直链>`。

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

## 图标与打赏海报

- `game/assets/teams/anime`、`game/assets/teams/sports`：两队各 7 个 256px `ico`，文件名固定 `01..07`，顺序与 `dib/teams.py` 的 `ROSTER` 对应；换队徽只换文件，不改代码。
- `game/assets/desktop-icon-billiards.png` / `.ico`：程序图标（1024 原图 + 7 尺寸 ico，由 `game/tools/make_icon.py` 生成），spec 内嵌，换图后必须重新生成 ico 再打包。
- `game/assets/donation.jpg`：打赏弹窗里的赞赏海报，替换同路径文件即可，`dib/ui.py` 的 `show_donation()` 负责缩放显示。

## 发布到 GitHub

仓库结构按"技能 + 可构建源码"组织：`SKILL.md`（agent 入口）、`README.md`（人读）、`game/`（源码）、`scripts/`、`references/`。发布流程：

```powershell
git init; git add -A; git commit -m "feat: Icon Pool v1.0"
git remote add origin https://github.com/mingjiang-ailab/icon-pool.git; git push -u origin main
```

exe 走 GitHub Releases 附件（约 21.8 MB），不要提交进仓库；`game/dist`、`game/build`、`game/.venv` 已在 `.gitignore` 中排除。上游为 MIT；仓库与程序内署名已统一为 @mingjiang-ailab（LICENSE 同时保留上游 LXG 声明）。

## 故障速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 启动弹 `No module named 'tkinter'` | 打包用的 Python 无 Tcl/Tk | 用 uv 的独立 Python 3.12 重建 |
| 启动弹 `Module 'pythoncom' isn't in frozen sys.path` | COM DLL 未收集 | spec 加 `pywin32_system32\*.dll` |
| 启动弹 `No module named 'win32com.shell'` | win32comext 未随包 | 按 references/packaging.md 打 datas + 降级 import |
| 进程秒退、无窗口 | 看 `error.log` 栈；`diag.log` 记每一步启动阶段 | 按栈定位 |
| 桌面图标没变球 | 覆盖层未挂到 Progman/WorkerW | 检查 `diag.log` 里 `desktop listview` 一行 |
| 击球无声 | MCI 设备被占用或静音 | 看 `diag.log` 的 `mci waveaudio unavailable` |
