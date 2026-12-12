# 打包陷阱：PyInstaller + pywin32 + tkinter

这份文件记录把本项目打成单文件 exe 时真实踩到的四个坑，以及对应的修法。改 `game/DesktopIconBilliards.spec` 或换构建机之前先读一遍。

## 1. Python 必须用 uv 下载的独立 3.12

系统或某些精简发行版的 Python 带 `_tkinter.pyd` 却没有 Tcl/Tk 运行时，打包能成功，但运行到 `tkinter.Tk()` 就抛：

```
_tkinter.TclError: Can't find a usable init.tcl
```

或者更早一步：import tkinter 直接报 `No module named 'tkinter'`。

做法：用 uv 建 venv，`--managed-python --python 3.12`，让它下 CPython 3.12（python-build-standalone），Tcl/Tk 完整。网络受限时设 `UV_PYTHON_INSTALL_MIRROR` 指向镜像。

## 2. pywin32 的 COM DLL 必须显式收集

`pythoncom` / `pywintypes` 不是普通扩展模块，它们的 DLL 在 `site-packages\pywin32_system32\`，PyInstaller 的静态分析看不到。缺失时启动报：

```
ImportError: Module 'pythoncom' isn't in frozen sys.path
```

spec 里加：

```python
site_packages = sysconfig.get_paths()['purelib']
pywin32_dir = os.path.join(site_packages, 'pywin32_system32')
pywin32_dlls = [os.path.join(pywin32_dir, n) for n in os.listdir(pywin32_dir) if n.lower().endswith('.dll')]

binaries=[(p, 'pywin32_system32') for p in pywin32_dlls]
       + [(p, '.') for p in pywin32_dlls if os.path.basename(p).lower().startswith(('pythoncom', 'pywintypes'))]
```

根目录那一份是给后面第 3 条的扩展用的：`shell.pyd` 是普通动态库，靠 Windows 加载器找 `pythoncom312.dll`，而 `pywin32_system32` 不在默认搜索路径里。

## 3. `win32com.shell` 来自 win32comext，frozen 后必然 import 失败

`win32com.shell` 并不在 `win32com\` 目录下，而是 pip 安装时把 `win32comext` 加进路径；冻结后这条路径没了，于是：

```
ModuleNotFoundError: No module named 'win32com.shell'
```

两个动作一起做：

1. spec 把 `win32comext\shell` 当数据文件带进去：

```python
for dirpath, _dirs, files in os.walk(os.path.join(site_packages, 'win32comext', 'shell')):
    for name in files:
        if name.lower().endswith(('.py', '.pyd', '.dll')):
            source = os.path.join(dirpath, name)
            target = os.path.join('win32comext', os.path.dirname(os.path.relpath(source, win32comext_dir)))
            shell_ext_datas.append((source, target))
```

2. `dib/shell.py` 里做降级 import（源码见 `game/dib/shell.py` 的 `try: from win32com.shell ...`）：优先正常 import，失败则把 `_MEIPASS\win32comext` 塞进 `sys.path`，再 `from shell import shell, shellcon`。注意 `__init__.py` 里的 `win32com.__PackageSupportBuildPath__` 会用到 `win32com` 本身，所以 `win32com` 与 `win32com.client` 也要进 hiddenimports。

## 4. 不要指望 MCI 能调音量

`setaudio <alias> volume to 500` 在 waveaudio 设备上返回 261（不支持）。音量必须在生成样本时乘进波形，这也是 `dib/audio.py` 用 `_LEVEL_GAIN` 烘焙增益的原因。

## 其它容易忽略的点

- **版本号单一来源**：`dib/__init__.py` 的 `__version__` 被 `build.ps1` 读出来，写进 `build/version_info.txt` 传给 spec。spec 里硬编码版本会导致 exe 属性与发布名不一致。
- **图标**：spec 用 `assets/desktop-icon-billiards.ico`。换了 PNG 必须重跑 `game/tools/make_icon.py` 生成 7 尺寸 ICO，否则 32px 下会糊。
- **单文件体积**：onefile 会把所有东西解压到 `%TEMP%\_MEIxxxx`。误把 numpy / av 之类的重依赖装进构建 venv 会立刻胖 10MB+，PyInstaller 只在被 import 时收集，所以构建后确认体积有没有异常跳变。
- **完整性级别**：`build.ps1` 末尾用 icacls 把 exe 标为普通用户完整性（Medium），否则某些机器上会弹 UAC 或被策略拦。
- **启动方式**：桌面游戏挂在 Progman/WorkerW 下，自动化里别用 `Start-Process <exe>`（宿主会话结束会连带杀进程），用 `Start-Process explorer.exe -ArgumentList '"<exe>"'`。