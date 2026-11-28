# argon-optics-video-engine

深空黑曜底 + 氩离子光谱色板的 Skia 逐帧视频引擎，带**可验证的物理光路**：
棱镜色散、斯涅尔定律、全反射判定，画面上的每个数字都来自 `optics_verify.py` 的实测报告。

> **English**: A Skia frame-by-frame video engine in a deep-space / argon-spectrum palette,
> with a physically verified prism dispersion model (Snell + Cauchy). Every number on screen
> is read from a generated `optics_report.json`, not typed by hand.

![能力展示](docs/hero.png)

**[在线能力展示页 →](https://ming-coal.github.io/argon-optics-video-engine/showcase.html)**（也可克隆后打开 `docs/showcase.html`） —— 12 个镜头悬停即播、点击放大，
底部是标定过程从 FAIL 到 PASS 的连续 40s 时间轴。

---

## 这是什么

一套完整的、**独立**的视频工程模板，不是一个配色插件：

| | 本引擎 | 与 `infographic-video-engine` 的关系 |
|---|---|---|
| 时间线 | `timeline.json`：`fps/voice/overlap/scenes[lines.words]`，overlap 0.55 | 格式不同，不互通 |
| 色板 | 深空 `#070913` + 蓝/靛紫/青蓝/琥珀 | 对方是深棕 + 橙 |
| 网格 | 60px | 对方 48px |
| 专属模块 | `optics_verify.py` + `optics_report.json` | 对方没有 |
| 混音 | ffmpeg 侧 loudnorm | 对方是 numpy ducking |

**不要交叉 import，也不要合并渲染。** 需要深棕/橙风格请用另一个仓库。

## 光路是真的算出来的

`optics_verify.py` 跑 5 项单元测试 + 144 组角度/波长网格扫描，输出
`work/optics_report.json`；`render.py` 的 `draw_optical_chamber()` 只读报告，不写死数字。

示例片（Gemini 4 Argon 原理，10 镜 / 325.754s）的实测值：

| 量 | 未标定基线 | 标定后 |
|---|---|---|
| 棱镜顶角 | 52° | 44° |
| 入射倾角 | −12° | +4° |
| `sin θt`（458nm） | **1.1127** → 全反射 | **0.7417** → 双波长避开挡板 |
| 判定 | FAIL | PASS |

折射率来自柯西公式：`n(488nm)=1.756364`、`n(458nm)=1.780225`；
两个波长在传感器平面的分离 `Δy = 18.15px`，正好落进双传感器窗口。

> 这是**几何光学简化模型**（斯涅尔 + 柯西色散 + 平面挡板），不是电磁场仿真。
> 它的价值是「画面上的数字能被同一份代码复算」，而不是复现真实棱镜的全部物理。

## 安装

```bash
npx skills add ming-coal/argon-optics-video-engine

# 或
git clone https://github.com/ming-coal/argon-optics-video-engine
python3 argon-optics-video-engine/scripts/install.py --target workbuddy
```

### 依赖

```bash
python3 -m pip install -r requirements.txt
# skia-python / numpy / scipy / edge-tts
```

外部二进制：`ffmpeg` / `ffprobe`（编码、拼接、mp3→wav）。
`edge-tts` 只出静帧时可不装；配音需要它且需要联网。

```bash
python3 scripts/doctor.py            # 全局自检
python3 scripts/doctor.py --project ./ep001   # 连工程数据一起查
```

## 快速开始

```bash
# 1. 建工程
python3 scripts/scaffold.py ./ep001 --slug ep001 --title "你的片名"

# 2. 先验物理，再画画面
cd ep001
python3 optics_verify.py     # → work/optics_report.json（5 项测试 + 144 组网格）
python3 tts.py               # → work/timeline.json（WordBoundary 词级）
python3 render.py still 15 work/stills/check.png   # 单帧检查
python3 audio.py             # → work/mix.wav（BGM + 音效 + 旁白，loudnorm）
python3 build.py 8           # 8 路并行 → ep001_工作原理.mp4
python3 cover.py             # 3:4 / 4:3 双封面
```

引擎目录、时间线、报告都在工程内，整体可移动。单帧渲染不需要网络，也不需要配音。

## 目录结构

```text
SKILL.md                      # skill 定义与工作流
assets/example/               # 完整示例工程（10 镜）
  render.py                   # 绘图层：色板、原语、光学腔、10 个 s_* 镜头
  optics_verify.py            # 物理校验 → optics_report.json
  script.py                   # 示例文案（SCENES/SOURCES/word_time）
  tts.py audio.py build.py cover.py
  work/timeline.json          # 词级时间线事实源
  work/optics_report.json     # 光路事实源
  styleframes/                # 5 张风格参考图
references/                   # engine / optics / pipeline 三份深入文档
scripts/scaffold.py           # 建工程（改片名/输出名/时间线）
scripts/doctor.py             # 环境 + 数据自检
docs/showcase.html            # 交互式能力展示页
tests/test_public.py          # 脱敏检查 + 冒烟测试
```

## 已知限制

- **示例文案是 Gemini 4 Argon 那一期的物证**。换主题必须重写 `script.py` 的 `SCENES`
  和每个 `s_*` 的图形；只换标题会「形对意错」。
- **光学模型是简化的**：单次折射 + 全反射判定 + 平面挡板，没有衍射、没有偏振、没有吸收。
- **字体**：同 006 引擎，依赖系统中文字体，非 macOS 会回退，字形宽度可能变化。
- **TTS 需要联网**，旁白文本会发给微软语音服务。
- 无遥测。

## 验证

```bash
python3 tests/test_public.py
python3 assets/example/optics_verify.py   # 应输出 5 项全过、144 组网格
```

## 商标

`Gemini`、`Google` 等名称是各自所有者的商标。示例仅用于技术演示，
不包含官方素材、音频或模型权重。

## License

MIT。见 [LICENSE](LICENSE)。
