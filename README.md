# Icon Pool v1.0 · 桌面图标台球（Agent Skill + 源码）

把 Windows 桌面图标摆成一局台球：移动鼠标瞄准，按住左键蓄力，松手击球，图标会滚动、碰撞、进袋，退出后桌面恢复原样。

Windows 10 / 11 x64 · 单文件 EXE · MIT · 当前版本 0.4.10

这个仓库同时是两样东西：

- **一个 Agent Skill**：`SKILL.md` 说明 agent 如何安装、运行、重新打包、换图标、改音效、排查报错；`scripts/` 是可直接执行的部署与构建脚本。
- **一份可构建源码**：`game/` 是完整工程（Python + tkinter + pywin32 + PyInstaller），`game/tests` 里 172 项测试。

作者 / Maintainer：[@mingjiang-ailab](https://github.com/mingjiang-ailab)

> 本项目修改自 [liuxiaogang-com/desktop-icon-billiards](https://github.com/liuxiaogang-com/desktop-icon-billiards)（MIT，原作者 LXG）。本仓库在其 v0.2.4 基础上增加了全套击球音效、新的程序图标、可替换的赞赏海报，把球体比例缩小到 70%，并升级为两队对抗、液态玻璃界面与全球排名。

![工具栏与球台](game/docs/images/toolbar-liquid-glass.png)

## 界面

0.4.9 起整个界面换成 Apple 那套「液态玻璃」：乳白玻璃片、白亮边、圆角彩虹折射、饱和渐变胶囊按钮，全部由 `game/dib/liquid.py` 用 Pillow 画出来，工具栏还是逐像素透明的分层窗口，按钮位置能透出桌面。

| 清台成绩卡 | 结束页排名 |
| --- | --- |
| ![成绩卡](game/docs/images/result-card-liquid-glass.png) | ![结束页](game/docs/images/end-screen-ranking.png) |

![实机画面](game/docs/images/desktop-gameplay.jpg)

## 玩法与规则

1. 启动后等球摆好（默认随机队伍），鼠标移到白球上选方向，按住左键蓄力（0%～100% 往返，1.5 秒满），松手击球。
2. 「辅助线」切换瞄准路线；「台面」关闭后洞口变成回收站图标；「开球设置」选队伍、换主球与黑 8 外观。
3. 主窗口显示用时、进球数与剩余数量，点「重新开始」复位，点「退出」或 `Ctrl+Alt+X` 恢复桌面。
4. 详细规则（计时、双方球权、黑 8 摆回规则、成绩卡片、全球排名开关）见 `game/README.md`。

- **两队对抗**：每局从「动漫明星」或「体育大佬」中选一队（各 7 球，球面带 1–7 号与名字），与随机抽出的 7 个桌面图标对打，加黑 8 共 15 颗目标球。
- **标准摆球**：按 16 球规则摆位，黑 8 在第三排正中、两队分占底角，球面与碰撞圆同径。
- **黑 8 规则**：其余 14 球全部进袋前打黑 8 无效，摆回起始点；用时只算真实击球时间。
- **关键球 DIY**：主球与黑 8 都能换照片，自动裁圆并烘出球边，预览与热替换都不用重开程序。
- **工具栏自动收起**：开球后折叠成一枚玻璃小条，鼠标靠近 56px 自动展开，离开 1.1 秒收回。
- **本局有效世界排名**：清台后战果直接印在结束页按钮下方（`本局全球第 N 名 · 超过 X% 的玩家`），成绩卡里另有等级徽章、百分位条与个人最佳。

## 最近更新

**0.4.10**

- 结束页显示本局有效世界排名；成绩核对中 / 未开启 / 校验未通过都会写明原因。
- 修好必现的「再来一局」卡死：换过队后重开只换球皮不重摆，`restart_after_serial` 永久卡在旧回合，导致清台后成绩卡再也不出现。现在重开一律 `table.reset()`，另有 6 秒兜底。

**0.4.9**

- 新增 `dib/liquid.py`（液态玻璃绘制件），工具栏与成绩卡整体换成浅色玻璃，成绩卡窗口改浅色 chrome。

**0.4.8**

- 工具栏改真·逐像素透明（`dib/layer.py` 的 `WS_EX_LAYERED` + `UpdateLayeredWindow`），开球后自动折叠、靠近吸附展开。

## 安装

用现成的 exe：

```powershell
pwsh -File scripts/install.ps1 -ExePath .\DesktopIconBilliards-0.4.10-win-x64.exe -Launch
pwsh -File scripts/verify.ps1
```

也可以 `-DownloadUrl <GitHub Release 直链>` 让脚本自己下载。安装目录 `%LOCALAPPDATA%\Programs\DesktopIconBilliards\`，桌面与开始菜单快捷方式会自动重建。

## 从源码打包

```powershell
pwsh -File scripts/build-release.ps1
```

首次运行会用 uv 下载独立 CPython 3.12 建 `.venv`（系统 Python 缺 Tcl/Tk，打出来的包跑不起来，别用），然后调用 `game/build.ps1 -SkipDeps`。产物在 `game/dist/`。

## 目录

```
SKILL.md                      agent 入口说明
scripts/install.ps1           部署 exe + 重建快捷方式 + 启动
scripts/verify.ps1            启动自检（进程 / 覆盖层 / 图标隐藏 / 错误日志）
scripts/setup-build-env.ps1   用 uv 建 Python 3.12 构建环境
scripts/build-release.ps1     一键打包并输出 SHA-256
references/packaging.md       PyInstaller + pywin32 打包陷阱
references/sound-engine.md    音频引擎结构与换样本方法
game/                         完整源码（含 spec、build.ps1、tests）
.github/workflows/            打 tag 时自动构建 exe 并挂到 Release
```

## 许可

MIT，见 [LICENSE](LICENSE)。版权归 @mingjiang-ailab；上游 LXG 的 MIT 声明一并保留。