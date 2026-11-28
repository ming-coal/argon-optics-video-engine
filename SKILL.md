---
name: argon-optics-video-engine
description: Gemini 4 Argon 风格的信息图视频引擎——深空黑曜底 + 氩离子光谱色板（蓝/靛紫/青蓝/琥珀），带光学腔、棱镜色散、斯涅尔定律实测校验的 Skia 逐帧 1080p60 视频方案。涵盖 WordBoundary 词级时间线、光学数据驱动画面、8 路并行编码、A 小调氛围混音、双比例封面。当用户要求「Gemini 4 Argon 风格」「氩光谱/光学腔/棱镜光路视频」「复用 Gemini 4 Argon 那期的视觉与工作流」「Vibe 知识大赏光学篇」时使用。独立的完整工程模板，不依赖 infographic-video-engine。
agent_created: true
---

# Argon 光学视频引擎（Gemini 4 Argon 风格）

这是一个**独立 skill**：与 `infographic-video-engine` 是兄弟关系，不是它的风格插件。
两套引擎的时间线格式、色板、绘图原语、混音链都不同，**不要交叉 import 或合并渲染**。
需要深棕 + 橙的 006/Claude 风格时请用 `infographic-video-engine`。

## 核心原则：机制照搬，物证重写

- **机制（复用）**：Skia 逐帧渲染、氩光谱色板、60px 网格 + 三色光晕 + 径向暗角、
  Gemini 星芒、光学腔/棱镜光路原语、WordBoundary 词级驱动、`timeline.json` 唯一事实源、
  `optics_report.json` 物理校验事实源、8 路并行编码、双比例封面。
- **物证（每期重写）**：`script.py` 的 `SCENES` / `SOURCES`、每个 `s_*` 镜头画什么、
  封面中央图形、chip 文案。棱镜色散是「Gemini 4 Argon 原理」这一期的物证——
  换到别的主题必须换成那期自己的图形，否则形对意错。

## 视觉系统速查

| 角色 | 色值 | 用途 |
|---|---|---|
| 底 / 面板 | `#070913` / `#0E1428` / `#151E3B` | 深空黑曜、光学腔靛蓝面板 |
| 结构 | `#283868` / `#566690` | 边框、辅助线、60px 网格 |
| 文字 | `#F3F6FF` / `#99A9D1` | 纯白主文、冷银副文 |
| 光谱 | `#4E86FF` 蓝 / `#9B72FF` 458nm 靛紫 / `#3CE8D5` 488nm 青蓝 | 主视觉三色 |
| 状态 | `#FFB84D` 琥珀 / `#FF5E7E` 告警 / `#46E099` 校验通过 | 强调与判定 |

字体默认 `PingFang SC` / `Menlo`，逐字回退；可用 `ARGON_SANS` / `ARGON_MONO` 覆盖。
重要区别：本引擎 **overlap = 0.55**（不是另一套的 0.6），`build.py` 在 ffmpeg 侧做
`loudnorm=I=-16:TP=-1.5:LRA=11`，不能叠加 Python 侧响度归一。

## 资产索引

| 路径 | 内容 |
|---|---|
| `assets/example/*.py` | 完整 worked example（Gemini 4 Argon 工作原理）：`render.py`（1462 行，色板 + 原语 + 10 镜）、`tts.py`、`audio.py`、`build.py`、`cover.py`、`optics_verify.py`、`script.py` |
| `assets/example/work/timeline.json` | 实测时间线（10 镜 / 325.754s / WordBoundary 词级），**自带**，因此不跑 TTS 也能出静帧 |
| `assets/example/work/optics_report.json` | 光学校验报告（5 项测试 / 144 次网格扫描 / 双波长折射率） |
| `assets/example/styleframes/` | 首屏、MoE、光路标定、双封面参考图 |
| `scripts/scaffold.py` | 一键复制 worked example 到新工程，替换片名/输出名 |
| `scripts/doctor.py` | 环境自检 |

详细文档按需读：`references/engine.md`（色板/原语/时间线）、
`references/optics.md`（光路校验）、`references/pipeline.md`（命令与数据契约）。

## 工作流（六步）

### 0. 安装与自检

```bash
python3 -m pip install -r requirements.txt
python3 scripts/doctor.py
```
外部二进制：`ffmpeg` / `ffprobe` 在 PATH。`tts.py` 用 `edge_tts` Python 库 +
`WordBoundary`，需要联网访问微软语音服务；只出静帧不需要网络。

### 1. 建工程

```bash
python3 scripts/scaffold.py <新工程目录> --slug ep001 --title "你的片名"
cd <新工程目录>
```
脚手架把 `assets/example` 全量复制为**扁平工程**（所有脚本同目录，和原工程一致），
并带上 `work/timeline.json` 与 `work/optics_report.json`，保证 `render.py still` 立即可用。

### 2. 改文案与物证

改 `script.py` 的 `SCENES`（每镜 `id/step/tag/lead/lines`）与 `SOURCES`。
`render.py` 里 `SCENE_FUNCS` 按 `id` 注册镜头函数；换主题时**必须换掉 `s_*` 函数里的图形**，
不要留着棱镜/MoE 的旧物证。

### 3. 声音与时间线（可选，已有自带时间线）

```bash
python3 tts.py        # 重新合成旁白 → 覆盖 work/timeline.json（真词边界）
```
时间线字段：`fps / voice / overlap / scenes[id,step,tag,start,dur,lines] / total`；
每条 line 带 `text/wav/dur/start/words[{i,text,t,d}]`。渲染字幕与动画都读它。

### 4. 光学校验（物证含光学内容时必做）

```bash
python3 optics_verify.py
```
扫描棱镜旋转/顶角/镜面角度，输出 `work/optics_report.json`。
改了光路几何就必须重跑；`draw_optical_chamber` 直接读这份报告，不读手写常量。

### 5. 出片

```bash
python3 render.py still 12 /tmp/argon_frame.png     # 单帧自检
python3 build.py 8                                  # 8 路并行 → <slug>_工作原理.mp4
```
交付口径：1920×1080 / 60fps / crf 18 / bt709 三标记 / ffmpeg 侧 loudnorm。
关键点自检：首屏、最复杂一镜（光学腔）、片尾；看文字重叠、光路卡点、色散可辨性。

### 6. 封面两版

```bash
python3 cover.py        # 原生 1440×1920 / 1920×1440 直出 cover_3x4.png / cover_4x3.png
```
中央物证必须是本期命题的图形；缩到 150px 宽仍能看出「有东西」，底部留白 ≥70px。

## 快速命令

```bash
python3 scripts/doctor.py
python3 scripts/scaffold.py <目录> --slug ep001 --title "你的片名"
cd <目录>
# 改 script.py / render.py 的 s_* 函数 / optics_verify.py
python3 tts.py                 # 需要重新配音时
python3 optics_verify.py       # 光路几何变了时
python3 render.py still 12 /tmp/frame.png
python3 build.py 8
python3 cover.py
```
