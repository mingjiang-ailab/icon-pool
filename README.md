# Icon Pool v1.0 · 桌面图标台球（Agent Skill + 源码）

把 Windows 桌面图标摆成一局台球：移动鼠标瞄准，按住左键蓄力，松手击球，图标会滚动、碰撞、进袋，退出后桌面恢复原样。

Windows 10 / 11 x64 · 单文件 EXE · MIT

这个仓库同时是两样东西：

- **一个 Agent Skill**：`SKILL.md` 描述 agent 如何安装、运行、重新打包、换图标、改音效和排查报错；`scripts/` 是可直接执行的部署与构建脚本。
- **一份可构建源码**：`game/` 是完整工程（Python + tkinter + pywin32 + PyInstaller）。

作者 / Maintainer：[@mingjiang-ailab](https://github.com/mingjiang-ailab)

> 本项目修改自 [liuxiaogang-com/desktop-icon-billiards](https://github.com/liuxiaogang-com/desktop-icon-billiards)（MIT，原作者 LXG）。本仓库在其 v0.2.4 基础上增加了全套击球音效、新的程序图标、可替换的赞赏海报，把球体比例缩小到 70%，并升级为两队对抗，当前版本 0.4.10（技能命名 Icon Pool v1.0）。

## 这一版加了什么

- **两队对抗**：每局从「动漫明星」或「体育大佬」中随机或按设置选一队（各 7 球，球面带 1–7 号与名字），与随机抽出的 7 个桌面图标对打，加黑 8 共 15 颗目标球；工具栏「开球设置」可锁定队伍。
- **标准摆球**：杆架按 16 球规则摆位，黑 8 在第三排正中、两队分占底角，整体贴右侧底线；列距 `√3·r`、行距 `2r`，球面与碰撞圆同径，边缘真正靠在一起。
- **黑 8 规则**：其余 14 球全部进袋前打黑 8 无效，摆回起始点，不计固定罚时；用时只算真实击球时间，按原程序口径计入全球排名（默认开启，可手动关闭）。
- **关键球 DIY**：主球与黑 8 都能换照片，自动裁圆并烘出球边（白边 / 黑边 + “8”徽标），默认纯白球与标准黑 8；预览与热替换都不需要重开程序。

## 这一版加了什么

- **全套音效**：杆头击球（真实录音样本，取自用户提供的打球视频）、母球首次触球（单独的高频"脆响"，一杆一次）、球撞球 5 档力度、撞库 3 档、进袋四段式（袋口轻响 → 下落滑音 → 袋底撞击 → 递减滚动）。`Ctrl+Alt+M` 静音。
- **新程序图标**：深绿台呢 + 黑 8 号球 + 木纹球杆 + 放射聚光，圆角透明，内嵌 7 种尺寸；桌面快捷方式、开始菜单与任务栏统一用这张图。
- **图标自动生成 + 桌面部署**：开局枚举真实桌面项并读 Shell 缩略图，少于 15 个克隆补齐、多于 45 个按优先级裁剪，再以覆盖层方式部署到 `Progman`/`WorkerW` 下并隐藏 `SysListView32`，退出后桌面完全还原（不会新建或移动任何桌面文件）。
- **球体缩小 30%**：`game/dib/table.py` 新增 `BALL_SCALE = .70`，球面与碰撞半径同步收缩，间距不变，台面观感更空旷；滚动阻尼同步调到 `.62`，避免球在桌面上弹太久。
- **打包修复**：解决早期包启动即崩的 tkinter / pythoncom / win32com.shell 三类缺失问题。

![实机画面](game/docs/images/desktop-gameplay.jpg)

## 安装

用现成的 exe：

```powershell
pwsh -File scripts/install.ps1 -ExePath .\DesktopIconBilliards-0.4.0-win-x64.exe -Launch
pwsh -File scripts/verify.ps1
```

也可以 `-DownloadUrl <GitHub Release 直链>` 让脚本自己下载。安装目录 `%LOCALAPPDATA%\Programs\DesktopIconBilliards\`，桌面与开始菜单快捷方式会自动重建。

## 从源码打包

```powershell
pwsh -File scripts/build-release.ps1
```

首次运行会用 uv 下载独立 CPython 3.12 建 `.venv`（系统 Python 缺 Tcl/Tk，打出来的包跑不起来，别用），然后调用 `game/build.ps1 -SkipDeps`。产物在 `game/dist/`。

## 玩法

1. 启动后等球摆好（默认随机队伍），鼠标移到白球上选方向，按住左键蓄力（0%～100% 往返，1.5 秒满），松手击球。
2. 「辅助线」可切换瞄准路线；「台面」关闭后洞口变成回收站图标；「开球设置」选队伍、换主球与黑 8 外观。
3. 主窗口显示用时、进球数与剩余数量，点「重新开始」复位，点「退出」或 `Ctrl+Alt+X` 恢复桌面。
4. 详细规则（计时、双方球权、黑 8 摆回规则、成绩卡片、全球排名开关）见 `game/README.md`。

## 目录

```
SKILL.md                  agent 入口说明
scripts/install.ps1       部署 exe + 重建快捷方式 + 启动
scripts/verify.ps1        启动自检（进程 / 覆盖层 / 图标隐藏 / 错误日志）
scripts/setup-build-env.ps1   用 uv 建 Python 3.12 构建环境
scripts/build-release.ps1     一键打包并输出 SHA-256
references/packaging.md   PyInstaller + pywin32 打包陷阱
references/sound-engine.md    音频引擎结构与换样本方法
game/                     完整源码（含 spec、build.ps1、tests）
```

## 许可

MIT，见 [LICENSE](LICENSE)。版权归 @mingjiang-ailab；上游 LXG 的 MIT 声明一并保留。


