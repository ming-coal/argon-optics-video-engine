# Contributing

## 报告问题

请附：操作系统、Python 版本、`ffmpeg -version` 首行、`scripts/doctor.py --project <dir>` 的输出。
涉及光路请一并贴 `work/optics_report.json` 里相关字段。

## 改代码

- **物理模型改动必须带测试**：`optics_verify.py` 是画面数字的唯一来源。
  改折射率、角度或挡板，必须同时更新断言，并说明依据（公式或实测）。
- **不要手改 `optics_report.json`**。它由 `optics_verify.py` 生成；
  手改会让画面与报告脱节，这是这个项目最不能接受的错误。
- **新增镜头**：在 `render.py` 加 `s_*` 并在 `script.py::SCENES` 注册，附一张静帧。
- **不要提交** `work/`、`*.mp4`、`*.wav`。
- 提交前跑：`python3 tests/test_public.py`。

## 文档

`references/optics.md` 记录公式与参数来源。新增物理量请在那里写清楚定义、单位与取值依据。
