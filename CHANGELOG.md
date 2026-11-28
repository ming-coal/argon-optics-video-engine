# Changelog

## 0.1.0 — 2026-11-28

首个公开版本。

### 新增
- `assets/example/`：完整 10 镜示例工程（`render.py` / `optics_verify.py` / `tts.py` /
  `audio.py` / `build.py` / `cover.py` / `script.py`），自带 `timeline.json` 与 `optics_report.json`。
- `scripts/install.py`、`scripts/doctor.py --project`、`tests/test_public.py`、GitHub Actions。
- `docs/showcase.html`：12 镜交互展示 + 标定过程 40s 连续时间轴。

### 修复
- **`audio.py` 不再硬编码场景 id**：改为 `S(name, pos)` 按 id 优先、位置兜底，
  裁剪镜头或改写 `script.py` 时不会 `KeyError` 中断整条音频链；
  第 2/3 句改为按关键词查找（`line_with`）。
- **`optics_verify.test_05` docstring**：写的是 180 组，实际循环是 `4×9×4 = 144` 组，已改为 144。
- **字体回退扩展**：非 macOS 环境下回退到 Noto Sans CJK / 微软雅黑 / DejaVu。
