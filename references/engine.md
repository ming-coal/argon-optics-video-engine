# Argon 渲染引擎参考

## 色板与字体

`render.py` 顶部常量即为色板，改色只在这里改一处：
`BG #070913`、`PANEL #0E1428`、`PANEL2 #151E3B`、`BORDER #283868`、
`SNOW #F3F6FF`、`SILVER #99A9D1`、`DIM #566690`、
`BLUE #4E86FF`、`VIOLET #9B72FF`、`CYAN #3CE8D5`、
`AMBER #FFB84D`、`ROSE #FF5E7E`、`MINT #46E099`。

字体：`SANS`/`MONO` 可用环境变量 `ARGON_SANS`/`ARGON_MONO` 覆盖；
`runs()` 逐字查字形并回退，所以非 macOS 装 `Noto Sans CJK SC` + `DejaVu Sans Mono` 即可。

## 常用绘图原语

| 函数 | 用途 |
|---|---|
| `T(c, s, x, y, size, color, alpha, weight, mono, align)` | 文字，逐字回退 |
| `rrect / card / line / poly / arrow / bezier / bez_pts` | 面板、连线、箭头、贝塞尔路径 |
| `glow / trace_poly` | 光晕、带辉光的折射路径 |
| `chip(...)` | 状态标签/chip，带描边与填充 |
| `check / cross_mark` | 校验通过 / 失败判定符号 |
| `gemini_star(c, cx, cy, r, t, alpha, c1, c2)` | 双色四角星（片头/封面标识） |
| `background(c, t)` | 60px 网格 + 三色光晕 + 径向暗角 |
| `draw_optical_chamber(...)` | 光学实验腔，读 `optics_report.json` 实测数据 |
| `draw_subs / draw_hud` | 字幕与顶部进度 HUD |

## 时间线与词对齐

`tts.py` 用 `edge_tts.Communicate(..., boundary='WordBoundary')` 拿真词边界，
按 `text.find(w, pos)` 映射回原文字符位置，产出 `{'i','text','t','d'}`。

`render.py` 读 `work/timeline.json` 后建全局：
- `SCENES`、`CUES = {s['id']: Cue(s)}`
- `Cue.at(i)` 第 i 句起点；`Cue.end(i)` 终点；`Cue.w(i, sub, nth=0, after=False)` 某词时刻。

镜头函数统一签名 `(c, t, sc, cu)`，`t` 是相对场景起点的秒数；
注册在 `SCENE_FUNCS = {...}`，`render_frame()` 按 `sc['id']` 派发。
动画绑 `cu.w(...)`，不要绑死秒数。

## 镜头与物证的边界

`s_intro / s_multimodal / s_moe / s_attention / s_context / s_thinking /
s_calibration / s_benchmarks / s_meta / s_outro` 是 Gemini 4 Argon 这一期的专属物证。
换主题时：保留 `Cue` / `background` / 字幕 / 封面骨架的**机制**，
把每个 `s_*` 里的图形换成新主题自己的证据。
