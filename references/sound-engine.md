# 音效引擎：结构、事件、换样本

`game/dib/audio.py` 是全部音频代码，物理层只负责发事件，不直接播音。

## 事件链

```
dib/table.py                      dib/overlay.py                dib/audio.py
shoot()      -> 'cue'             draw() 每帧：
_collide()   -> 'first'（母球首触，一杆一次）/ 'ball'
_walls()     -> 'rail'            table.take_sounds()  ->  Sounds.play(events)
进袋          -> 'pocket'
```

- `table.sounds` 是 `(kind, strength)` 列表，上限 32 条；`take_sounds()` 取走并清空。
- `Sounds.play()` 先按 kind 合并（同一帧同类只取最强的一条），再做节流：ball 24ms、rail 30ms、cue 50ms、first 60ms、pocket 20ms。
- 进袋单独处理，最多同时两路。

## 音色分类

| kind | 含义 | 实现 | 档位 |
| --- | --- | --- | --- |
| cue | 杆头击球 | **录音样本** `assets/shot-cue.wav`，缺样本时合成兜底 | 3 档音量 |
| first | 母球撞到第一颗球 | 合成：3.3k/4.6k/6.5k/8.2k Hz 高频谐波 + 1.1ms 噪声，一杆一次 | 4 档 |
| ball | 球撞球 | 合成 2.08k 基频叠三档谐波 | 5 档 |
| rail | 撞库 | 合成 186Hz 闷响 + 低通噪声 | 3 档 |
| pocket | 进袋 | 袋口轻响 → 168Hz 滑音下落 → 袋底撞击 → 两次递减滚动，460ms | 1 档 |

## 播放通道

1. 音符先合成成 16bit / 44100Hz 单声道 WAV，写到 `%TEMP%\DesktopIconBilliards\sounds\`，文件名含档位与音高（如 `ball3-1.000.wav`）。
2. 通过 `winmm.mciSendStringW` 的 10 路 alias 池播放，可叠加混音；`SOUND_REVISION` 变了会清空旧缓存（改音色后必须 +1）。
3. MCI 打不开设备时降级 `winsound.SND_MEMORY | SND_ASYNC`，单声道播放。
4. 音量烘焙在样本里（`_LEVEL_GAIN`），因为 `setaudio volume` 在 waveaudio 上不支持。
5. `DIB_SOUND=0` 静默启动；`Ctrl+Alt+M` 运行时切换。

## 换击球声（最常见需求）

1. 从视频/音频里截一段击球声，转成 **单声道 16bit 44.1kHz WAV**（`ffmpeg -i in.mp4 -ss 0.205 -t 0.158 -ac 1 -ar 44100 -sample_fmt s16 out.wav`）。
2. 峰值归一到 0.9 左右，首 0.8ms 淡入、尾部 40ms 淡出，避免爆音。
3. 覆盖 `game/assets/shot-cue.wav`，把 `dib/audio.py` 的 `SOUND_REVISION` 加 1。
4. 重新打包（`scripts/build-release.ps1`）——spec 里 `assets/*.wav` 已作为 datas 打进包。
5. 验证：跑一杆后看 `%TEMP%\DesktopIconBilliards\sounds\cue*.wav` 字节数是否与新样本一致（合成兜底声更短）。

`audio._recorded()` 同时支持源码运行（`assets/` 相对仓库）和 frozen（`sys._MEIPASS/assets/`）两种路径，非 44.1kHz 会做线性重采样。

## 调音色的经验

- "更脆" = 提高高频谐波（3k–8kHz）并缩短其衰减（1–4ms），同时加 1ms 级噪声瞬态；整体音量抬 20% 左右。
- 撞击声发闷 = 基频太低或衰减太长，把 200–600Hz 分量压下去。
- 进袋声要有"两段"：先袋口的轻碰，再是 100ms 后袋底的撞击，中间用 100–170Hz 的滑音连接，听感才是"掉下去"而不是"响一下"。
- 多球连撞容易糊成机枪声，靠节流 + 同类合并解决，不要靠降低音量。