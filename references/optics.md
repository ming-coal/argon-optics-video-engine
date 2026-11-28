# 光学校验参考

## 为什么有这个文件

这一期的核心物证是「棱镜色散光路」，画面不能靠手调坐标碰运气。
`optics_verify.py` 做网格扫描 + 斯涅尔定律计算，把结果落到
`work/optics_report.json`；`render.py::draw_optical_chamber` 只读这份报告。
所以：**改了光路几何就必须重跑脚本**，不要在 render.py 里手改角度。

## 关键函数

- `trace_wavelength(...)`：按折射率追踪双波长（488nm / 458nm）光路
- `prism_vertices(...)`：由旋转角与顶角生成棱镜顶点
- `mirror_segment(...)`：镜面线段
- `main()`：扫描参数组合，写 `work/optics_report.json`

## worked example 的实测数据

报告里 `passed: true`，`tests_run: 5`，`grid_sweeps: 144`：
- 折射率：488nm = 1.756364，458nm = 1.780225
- 未标定配置：棱镜旋转 -12°，镜面 -2°，顶角 52°（全反射失败）
- 标定后配置：棱镜旋转 4°，镜面 -2°，顶角 44°（双波长聚焦成功）

画面上的 `mode='bad'` / `mode='good'` / `mode='morph'` 对应同一份报告的两种配置，
`morph` 在两者间插值，用于「调参前 → 调参后」的转场。

## 自检口径

1. `python3 optics_verify.py` 不应报错，报告 `passed == true`；
2. `python3 render.py still <秒> /tmp/frame.png` 抽「标定前」和「标定后」两帧；
3. 双波长要能看出分开并落在不同探测器位置，文字不与光路重叠；
4. 若报告 `passed == false`，先修几何参数，不要靠画面遮掩。
