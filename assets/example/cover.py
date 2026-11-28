# -*- coding: utf-8 -*-
"""
生成 Gemini 4 Argon 双比例封面：
  cover_3x4.png (1440 x 1920)
  cover_4x3.png (1920 x 1440)
全程不包含任何客户端品牌字样。
"""
import math
from pathlib import Path
import skia

from render import (
    BG, PANEL, PANEL2, BORDER, SNOW, SILVER, DIM, BLUE, VIOLET, CYAN, AMBER, MINT,
    T, chip, glow, poly, line, rrect, gemini_star, bez_pts, mix, tw, P, col, draw_optical_chamber,
)

HERE = Path(__file__).resolve().parent
STEPS = ['原生五模态', '稀疏混合专家', '跨模态注意力', '百万统一窗口', '思维签名保持', '物理光路实测']


def cover_bg(c, w, h):
    c.clear(col(BG))
    glow(c, w * 0.62, h * 0.36, max(w, h) * 0.58, VIOLET, 0.14)
    glow(c, w * 0.25, h * 0.78, max(w, h) * 0.52, BLUE, 0.11)
    glow(c, w * 0.72, h * 0.68, max(w, h) * 0.40, CYAN, 0.08)
    for x in range(36, w, 60):
        line(c, x, 0, x, h, BORDER, 0.14, 1.0)
    for y in range(36, h, 60):
        line(c, 0, y, w, y, BORDER, 0.14, 1.0)
    pts = [skia.Point(x, y) for x in range(36, w, 60) for y in range(36, h, 60)]
    c.drawPoints(skia.Canvas.kPoints_PointMode, pts, P(SILVER, 0.16, 2.5))
    vig = skia.GradientShader.MakeRadial(
        skia.Point(w / 2, h / 2), max(w, h) * 0.74,
        [col(0, 0.0), col(0, 0.0), col(0, 0.62)], [0.0, 0.52, 1.0]
    )
    c.drawPaint(skia.Paint(Shader=vig))


def moe_badge_strip(c, cx, cy, scale=1.0):
    """绘制微缩稀疏混合专家路由图示（Router -> Top-2 专家点亮）。"""
    w_box, h_box = 780 * scale, 150 * scale
    rrect(c, cx - w_box / 2, cy - h_box / 2, w_box, h_box, 18 * scale, PANEL, 0.92, BORDER, 0.85, 1.8)
    rx, ry = cx - 190 * scale, cy
    glow(c, rx, ry, 55 * scale, VIOLET, 0.35)
    chip(c, 'Router 门控路由', rx, ry, int(22 * scale), SNOW, PANEL2, 0.96, VIOLET, 0.9, 1.0, weight=600, padx=18 * scale)

    exps = [('E1 几何光学', CYAN, True), ('E2 符号数学', BLUE, False), ('E3 视觉图块', VIOLET, True), ('E4 Python 代码', MINT, False)]
    for i, (nm, hue, on) in enumerate(exps):
        ex = cx + 150 * scale + (i % 2) * 195 * scale - 95 * scale
        ey = cy - 34 * scale + (i // 2) * 68 * scale
        if on:
            pts = bez_pts((rx + 95 * scale, ry), (rx + 155 * scale, ry), (ex - 110 * scale, ey), (ex - 82 * scale, ey), 1.0, 24)
            poly(c, pts, hue, 0.9, 2.8 * scale)
        chip(c, nm, ex, ey, int(18 * scale), SNOW if on else SILVER,
             mix(PANEL2, hue, 0.25) if on else PANEL2, 0.95 if on else 0.55,
             hue if on else BORDER, 0.95 if on else 0.45, 1.0, weight=600 if on else 400, w=168 * scale, h=44 * scale)


def steps_row(c, items, cx, y, size, x0=None):
    ws = [tw(s, size, 600) + size * 1.45 for s in items]
    gap = size * 0.52
    x = (cx - (sum(ws) + gap * (len(ws) - 1)) / 2.0) if x0 is None else x0
    for k, (s, w) in enumerate(zip(items, ws)):
        hue = CYAN if k in (0, 5) else (VIOLET if k in (1, 4) else BLUE)
        chip(c, s, x + w / 2.0, y, size, SNOW, PANEL2, 0.95, hue, 0.85, 1.0, weight=600, w=w)
        x += w + gap


def footer(c, x, y, size, align='c'):
    T(c, '每一帧均由代码与实测光学数据驱动渲染  ·  微软 Yunxi 配音  ·  0 次视频模型调用', x, y, size, SILVER, 0.88, align=align)


def cover_3x4():
    w, h = 1440, 1920
    s = skia.Surface(w, h)
    c = s.getCanvas()
    cover_bg(c, w, h)

    gemini_star(c, 720, 138, 42, 1.2, 1.0, CYAN, VIOLET)
    chip(c, 'Vibe 知识大赏  ·  18 Ar 稀疏混合专家', 720, 238, 30, CYAN, PANEL2, 0.94, CYAN, 0.78, 1.0, weight=600, padx=32)
    T(c, 'Google Gemini 4 Argon', 720, 358, 84, VIOLET, 1.0, weight=700, align='c')
    T(c, '穿透棱镜的光路，', 720, 495, 128, SNOW, 1.0, weight=700, align='c')
    T(c, '是怎么算出来的？', 720, 645, 128, SNOW, 1.0, weight=700, align='c')
    T(c, '从五模态切分与稀疏 MoE，到斯涅尔定律实测闭环', 720, 758, 38, SILVER, 0.96, align='c')

    # 中部：真实标定后的双波长色散实验腔
    draw_optical_chamber(c, 130, 825, 1180, 560, 2.4, mode='good', morph=1.0, ray_prog=1.0, show_intuition=0.0)

    # 下部：稀疏 MoE 路由条 + 6 个核心模块标签
    moe_badge_strip(c, 720, 1500, scale=1.18)
    steps_row(c, STEPS[:3], 720, 1660, 31)
    steps_row(c, STEPS[3:], 720, 1735, 31)
    footer(c, 720, 1848, 23, align='c')
    return s


def cover_4x3():
    w, h = 1920, 1440
    s = skia.Surface(w, h)
    c = s.getCanvas()
    cover_bg(c, w, h)

    x0 = 108
    chip(c, 'Vibe 知识大赏  ·  18 Ar 稀疏混合专家', x0 + tw('Vibe 知识大赏  ·  18 Ar 稀疏混合专家', 28, 600) / 2 + 28, 175, 28,
         CYAN, PANEL2, 0.94, CYAN, 0.78, 1.0, weight=600, padx=28)
    gemini_star(c, 1780, 175, 38, 1.2, 1.0, CYAN, VIOLET)

    T(c, 'Google Gemini 4 Argon', x0, 305, 72, VIOLET, 1.0, weight=700)
    T(c, '穿透棱镜的光路，', x0, 442, 110, SNOW, 1.0, weight=700)
    T(c, '是怎么算出来的？', x0, 578, 110, SNOW, 1.0, weight=700)
    T(c, '从五模态切分与稀疏 MoE，到斯涅尔定律实测闭环', x0, 695, 32, SILVER, 0.96)

    steps_row(c, STEPS[:3], 0, 825, 28, x0=x0)
    steps_row(c, STEPS[3:], 0, 898, 28, x0=x0)

    moe_badge_strip(c, x0 + 395, 1075, scale=1.01)
    T(c, '1,048,576 统一窗口  ·  Long Decode  ·  Vibe Code Bench 91.9%', x0, 1225, 25, CYAN, 0.92, mono=True)
    footer(c, x0, 1340, 22, align='l')

    # 右侧：真实标定后的双波长色散实验腔
    draw_optical_chamber(c, 955, 295, 880, 860, 2.4, mode='good', morph=1.0, ray_prog=1.0, show_intuition=0.0)
    T(c, '实测通过：488nm 青蓝光与 458nm 靛紫光双束聚焦（Δy = 18.15 px）', 1395, 1218, 23, MINT, 0.95, align='c')
    return s


def main():
    for name, fn in (('cover_3x4', cover_3x4), ('cover_4x3', cover_4x3)):
        surf = fn()
        img = surf.makeImageSnapshot()
        png = HERE / f'{name}.png'
        img.save(str(png), skia.kPNG)
        print(f'{png.name}: {img.width()} x {img.height()}')


if __name__ == '__main__':
    main()
