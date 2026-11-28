# -*- coding: utf-8 -*-
"""
Google Gemini 4 Argon 工作原理与工作方式 —— Skia 1080p60 逐帧动画渲染器。
用法：
  python render.py still <sec> <out.png>
  python render.py chunk <start_frame> <end_frame> <out.mp4>
"""
from functools import lru_cache
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import skia

from optics_verify import trace_wavelength, prism_vertices, mirror_segment
from script import SOURCES, word_time

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'
W, H = 1920, 1080

TL = json.load(open(WORK / 'timeline.json', encoding='utf-8')) if (WORK / 'timeline.json').is_file() else {'fps': 60, 'total': 220.0, 'overlap': 0.55, 'scenes': []}
OPT = json.load(open(WORK / 'optics_report.json', encoding='utf-8')) if (WORK / 'optics_report.json').is_file() else {}
FPS = TL.get('fps', 60)
TOTAL = TL.get('total', 220.0)
OVERLAP = TL.get('overlap', 0.55)
SCENES = TL.get('scenes', [])
SRC_LINES = Path(__file__).read_text(encoding='utf-8').splitlines()


# ---------- 数学与缓动 ----------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def ease(t):
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def eout(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def einout(t):
    t = clamp(t)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - (-2.0 * t + 2.0) ** 3 / 2.0


def seg(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else float(t >= a)


# ---------- 氩光光谱配色（Argon Spectral Palette） ----------
BG = 0x070913       # 深空黑曜底色
PANEL = 0x0E1428    # 光学腔深靛面板
PANEL2 = 0x151E3B   # 次级高光面板
BORDER = 0x283868   # 靛蓝结构边框
SNOW = 0xF3F6FF     # 光谱纯白文字
SILVER = 0x99A9D1   # 冷银灰副文本
DIM = 0x566690      # 暗靛辅助线
BLUE = 0x4E86FF     # Gemini 皇家蓝
VIOLET = 0x9B72FF   # 458nm 氩离子靛紫
CYAN = 0x3CE8D5     # 488nm 氩离子青蓝
AMBER = 0xFFB84D    # 琥珀金强调色
ROSE = 0xFF5E7E     # 全反射告警珊瑚红
MINT = 0x46E099     # 校验通过翠绿
MOD_COLS = [BLUE, CYAN, VIOLET, AMBER, MINT]


def col(h, a=1.0):
    return (int(clamp(a) * 255) << 24) | (h & 0xFFFFFF)


def mix(h1, h2, t):
    t = clamp(t)
    return sum(int(lerp((h1 >> s) & 255, (h2 >> s) & 255, t)) << s for s in (16, 8, 0))


# ---------- 字体与逐字回退 ----------
SANS = os.environ.get('ARGON_SANS', 'PingFang SC')
MONO = os.environ.get('ARGON_MONO', 'Menlo')
# 默认字体不变；后面几条只作缺字形回退，方便非 macOS 环境安装字体后使用。
FALLBACK = list(dict.fromkeys([
    SANS, MONO, 'Hiragino Sans GB', 'Heiti SC', 'Noto Sans CJK SC',
    'Microsoft YaHei', 'SimHei', 'WenQuanYi Micro Hei', 'Arial Unicode MS',
    'DejaVu Sans Mono', 'Consolas',
]))
_TF = {}


def typeface(fam, weight):
    k = (fam, weight)
    if k not in _TF:
        _TF[k] = skia.Typeface(fam, skia.FontStyle(weight, skia.FontStyle.kNormal_Width, skia.FontStyle.kUpright_Slant))
    return _TF[k]


@lru_cache(maxsize=4096)
def font(fam, size, weight):
    f = skia.Font(typeface(fam, weight), size)
    f.setSubpixel(True)
    f.setEdging(skia.Font.Edging.kAntiAlias)
    return f


@lru_cache(maxsize=16384)
def runs(s, mono, weight):
    primary = MONO if mono else SANS
    chain = [primary] + [f for f in FALLBACK if f != primary]
    out = []
    for ch in s:
        fam = primary
        for f in chain:
            if typeface(f, weight).unicharToGlyph(ord(ch)):
                fam = f
                break
        if out and out[-1][0] == fam:
            out[-1][1] += ch
        else:
            out.append([fam, ch])
    return tuple((f, x) for f, x in out)


@lru_cache(maxsize=16384)
def tw(s, size, weight=400, mono=False):
    size = round(size * 2) / 2
    return sum(font(f, size, weight).measureText(x) for f, x in runs(s, mono, weight))


@lru_cache(maxsize=512)
def baseline_off(size, weight, mono):
    m = font(MONO if mono else SANS, size, weight).getMetrics()
    return -(m.fAscent + m.fDescent) / 2


def T(c, s, x, y, size=28, color=SNOW, alpha=1.0, weight=400, mono=False, align='l'):
    if not s:
        return 0.0
    size = round(size * 2) / 2
    w = tw(s, size, weight, mono)
    if alpha <= 0.004:
        return w
    if align == 'c':
        x -= w / 2
    elif align == 'r':
        x -= w
    by = y + baseline_off(size, weight, mono)
    p = skia.Paint(AntiAlias=True, Color=col(color, alpha))
    for fam, part in runs(s, mono, weight):
        f = font(fam, size, weight)
        c.drawString(part, x, by, f, p)
        x += f.measureText(part)
    return w


# ---------- 基础几何绘制 ----------
def P(color, alpha=1.0, stroke=None):
    p = skia.Paint(AntiAlias=True, Color=col(color, alpha))
    if stroke is not None:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def rrect(c, x, y, w, h, r, fill=None, falpha=1.0, stroke=None, salpha=1.0, sw=1.8):
    rr = skia.RRect.MakeRectXY(skia.Rect.MakeXYWH(x, y, w, h), r, r)
    if fill is not None and falpha > 0.004:
        c.drawRRect(rr, P(fill, falpha))
    if stroke is not None and salpha > 0.004:
        c.drawRRect(rr, P(stroke, salpha, sw))


def card(c, x, y, w, h, alpha=1.0, accent=BLUE, r=18):
    rrect(c, x, y, w, h, r, PANEL, 0.90 * alpha, BORDER, 0.85 * alpha, 1.6)
    line(c, x + r, y + 1.2, x + min(w - r, r + 96), y + 1.2, accent, 0.85 * alpha, 2.6)


def line(c, x1, y1, x2, y2, color, alpha=1.0, w=2.0, dash=None):
    if alpha <= 0.004:
        return
    p = P(color, alpha, w)
    if dash:
        p.setPathEffect(skia.DashPathEffect.Make(dash, 0))
    c.drawLine(x1, y1, x2, y2, p)


def poly(c, pts, color, alpha=1.0, stroke=None, close=False):
    if alpha <= 0.004 or len(pts) < 2:
        return
    path = skia.Path()
    path.moveTo(*pts[0])
    for q in pts[1:]:
        path.lineTo(*q)
    if close:
        path.close()
    c.drawPath(path, P(color, alpha, stroke))


def head(c, x, y, ang, size, color, alpha):
    a1, a2 = ang + 2.62, ang - 2.62
    poly(c, [(x, y), (x + math.cos(a1) * size, y + math.sin(a1) * size),
             (x + math.cos(a2) * size, y + math.sin(a2) * size)], color, alpha, close=True)


def arrow(c, x1, y1, x2, y2, color, alpha=1.0, w=2.4, hs=11, dash=None):
    ang = math.atan2(y2 - y1, x2 - x1)
    line(c, x1, y1, x2 - math.cos(ang) * hs * 0.7, y2 - math.sin(ang) * hs * 0.7, color, alpha, w, dash)
    head(c, x2, y2, ang, hs, color, alpha)


def glow(c, x, y, r, color, alpha):
    if alpha <= 0.004 or r <= 0:
        return
    sh = skia.GradientShader.MakeRadial(skia.Point(x, y), r, [col(color, alpha), col(color, alpha * 0.25), col(color, 0.0)], [0.0, 0.42, 1.0])
    c.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Shader=sh))


def check(c, x, y, s, color=MINT, alpha=1.0, w=3.8):
    poly(c, [(x - s * 0.52, y + s * 0.02), (x - s * 0.14, y + s * 0.40), (x + s * 0.54, y - s * 0.40)], color, alpha, w)


def cross_mark(c, x, y, s, color=ROSE, alpha=1.0, w=3.8):
    line(c, x - s * 0.42, y - s * 0.42, x + s * 0.42, y + s * 0.42, color, alpha, w)
    line(c, x + s * 0.42, y - s * 0.42, x - s * 0.42, y + s * 0.42, color, alpha, w)


def chip(c, s, cx, cy, size=22, color=SNOW, fill=PANEL2, falpha=0.95, stroke=BORDER, salpha=0.9,
         alpha=1.0, weight=500, mono=False, padx=None, h=None, w=None, r=None):
    padx = size * 0.65 if padx is None else padx
    h = size * 1.75 if h is None else h
    w = tw(s, size, weight, mono) + 2 * padx if w is None else w
    r = h / 2 if r is None else r
    rrect(c, cx - w / 2, cy - h / 2, w, h, r, fill, falpha * alpha, stroke, salpha * alpha, 1.6)
    T(c, s, cx, cy, size, color, alpha, weight=weight, mono=mono, align='c')
    return w


def bezier(p0, p1, p2, p3, u):
    a = (1 - u) ** 3
    b = 3 * (1 - u) ** 2 * u
    cc = 3 * (1 - u) * u * u
    d = u ** 3
    return (a * p0[0] + b * p1[0] + cc * p2[0] + d * p3[0],
            a * p0[1] + b * p1[1] + cc * p2[1] + d * p3[1])


def bez_pts(p0, p1, p2, p3, frac=1.0, n=28):
    frac = clamp(frac)
    m = max(2, int(n * frac) + 1)
    return [bezier(p0, p1, p2, p3, frac * k / (m - 1)) for k in range(m)]


def trace_poly(c, pts, frac, color, alpha=1.0, w=3.5, glow_w=11.0):
    frac = clamp(frac)
    if frac <= 0.002 or alpha <= 0.004 or len(pts) < 2:
        return pts[0]
    dists = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    rem = sum(dists) * frac
    out = [pts[0]]
    end = pts[0]
    for a, b, d in zip(pts, pts[1:], dists):
        if rem <= 0:
            break
        u = clamp(rem / d) if d > 1e-6 else 1.0
        end = (lerp(a[0], b[0], u), lerp(a[1], b[1], u))
        out.append(end)
        rem -= d
    if glow_w > 0:
        poly(c, out, color, alpha * 0.22, glow_w)
    poly(c, out, color, alpha, w)
    return end


class layer:
    def __init__(self, c, a):
        self.c, self.a = c, a

    def __enter__(self):
        if self.a < 0.998:
            self.c.saveLayerAlpha(None, int(clamp(self.a) * 255))
        else:
            self.c.save()

    def __exit__(self, *exc):
        self.c.restore()


def gemini_star(c, cx, cy, r, t=0.0, alpha=1.0, c1=CYAN, c2=VIOLET):
    """绘制四芒星（Gemini 标志性四角星曲率造型）与光谱辉光。"""
    if alpha <= 0.004:
        return
    glow(c, cx, cy, r * 2.5, c2, 0.30 * alpha)
    glow(c, cx, cy, r * 1.4, c1, 0.35 * alpha)
    rot = 0.12 * math.sin(t * 0.9)
    path = skia.Path()
    pts = []
    for k in range(4):
        ang = rot + k * math.pi / 2
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    path.moveTo(*pts[0])
    for k in range(4):
        nxt = pts[(k + 1) % 4]
        mid_ang = rot + (k + 0.5) * math.pi / 2
        ctrl = (cx + math.cos(mid_ang) * r * 0.22, cy + math.sin(mid_ang) * r * 0.22)
        path.quadTo(ctrl[0], ctrl[1], nxt[0], nxt[1])
    path.close()
    sh = skia.GradientShader.MakeLinear(
        [skia.Point(cx - r, cy - r), skia.Point(cx + r, cy + r)],
        [col(c1, alpha), col(BLUE, alpha), col(c2, alpha)]
    )
    c.drawPath(path, skia.Paint(AntiAlias=True, Shader=sh))
    c.drawCircle(cx, cy, r * 0.14, P(SNOW, 0.95 * alpha))


# ---------- 背景、字幕与顶部 HUD ----------
_BG_TILE = []
_VIG = skia.GradientShader.MakeRadial(
    skia.Point(W / 2, H / 2), 1200,
    [col(0, 0.0), col(0, 0.0), col(0, 0.64)], [0.0, 0.52, 1.0]
)


def background(c, t):
    if not _BG_TILE:
        s = skia.Surface(W + 120, H + 120)
        g = s.getCanvas()
        g.clear(0)
        for x in range(0, W + 120, 60):
            line(g, x, 0, x, H + 120, BORDER, 0.14, 1.0)
        for y in range(0, H + 120, 60):
            line(g, 0, y, W + 120, y, BORDER, 0.14, 1.0)
        pts = [skia.Point(x, y) for x in range(0, W + 120, 60) for y in range(0, H + 120, 60)]
        g.drawPoints(skia.Canvas.kPoints_PointMode, pts, P(SILVER, 0.16, 2.4))
        _BG_TILE.append(s.makeImageSnapshot())
    c.clear(col(BG))
    glow(c, 520 + 220 * math.sin(t * 0.08), 360 + 90 * math.cos(t * 0.06), 880, VIOLET, 0.11)
    glow(c, 1380 + 190 * math.cos(t * 0.07), 680 + 80 * math.sin(t * 0.05), 860, BLUE, 0.10)
    glow(c, 960, 500, 640, CYAN, 0.05)
    c.drawImage(_BG_TILE[0], -((t * 7.5) % 60), -((t * 3.8) % 60))
    c.drawPaint(skia.Paint(Shader=_VIG))


SUB_Y, SUB_SIZE, SUB_MAX = 1002, 32, 1420
SUBS = [(s['start'] + l['start'], s['start'] + l['start'] + l['dur'], l['text'])
        for s in SCENES for l in s['lines']]


@lru_cache(maxsize=256)
def wrap_sub(s):
    if tw(s, SUB_SIZE) <= SUB_MAX:
        return (s,)
    best, bi = 1e9, len(s) // 2
    for i, ch in enumerate(s[:-1]):
        if ch in '，。；：、':
            d = abs(tw(s[:i + 1], SUB_SIZE) - tw(s[i + 1:], SUB_SIZE))
            if d < best:
                best, bi = d, i
    return (s[:bi + 1], s[bi + 1:])


def draw_subs(c, t):
    for a, b, txt in SUBS:
        if a - 0.10 <= t <= b + 0.14:
            al = min(seg(t, a - 0.10, a + 0.08), 1.0 - seg(t, b, b + 0.14))
            lines = wrap_sub(txt)
            lh = SUB_SIZE * 1.44
            wm = max(tw(x, SUB_SIZE) for x in lines)
            bh = lh * len(lines) + 24
            y0 = SUB_Y - bh / 2
            rrect(c, 960 - wm / 2 - 34, y0, wm + 68, bh, 16, 0x04060E, 0.80 * al, BORDER, 0.55 * al, 1.4)
            for i, x in enumerate(lines):
                T(c, x, 960, y0 + 12 + lh * (i + 0.5), SUB_SIZE, SNOW, al, align='c')
            break


def draw_hud(c, t):
    if not SCENES:
        return
    s_outro = SCENES[-1]
    a = seg(t, 0.2, 0.9) * (1.0 - seg(t, s_outro['start'], s_outro['start'] + 0.7))
    if a <= 0.004:
        return
    gemini_star(c, 74, 54, 13, t, a)
    title_w = T(c, 'Google Gemini 4 Argon  ·  工作原理与实测', 100, 54, 21, SILVER, a, weight=600)
    chip(c, '18 Ar', 100 + title_w + 46, 54, 16, CYAN, PANEL2, 0.9, CYAN, 0.6, a, weight=600, mono=True, padx=12, h=28)
    for s in SCENES:
        if s['start'] <= t < s['start'] + s['dur']:
            sa = seg(t, s['start'], s['start'] + OVERLAP) * (1.0 - seg(t, s['start'] + s['dur'] - OVERLAP, s['start'] + s['dur']))
            if s.get('step'):
                T(c, s['step'], W - 64, 54, 21, SNOW, a * sa * 0.92, weight=600, align='r')
            if s.get('tag'):
                step_w = tw(s.get('step', ''), 21, 600)
                chip(c, s['tag'], W - 84 - step_w - tw(s['tag'], 16, 500) / 2 - 14, 54, 16,
                     VIOLET, PANEL, 0.85, VIOLET, 0.55, a * sa, weight=500, padx=14, h=28)
    x0, x1, y = 64, W - 64, 88
    line(c, x0, y, x1, y, BORDER, 0.45 * a, 2.0)
    prog_x = lerp(x0, x1, clamp(t / TOTAL))
    line(c, x0, y, prog_x, y, CYAN, 0.90 * a, 2.6)
    glow(c, prog_x, y, 16, CYAN, 0.55 * a)


class Cue:
    def __init__(self, sc):
        self.L = sc['lines']
        self.dur = sc['dur']

    def at(self, i):
        return self.L[i]['start'] if i < len(self.L) else self.dur

    def end(self, i):
        return self.L[i]['start'] + self.L[i]['dur']

    def w(self, i, sub, nth=0, after=False):
        return self.L[i]['start'] + word_time(self.L[i], sub, nth, after)


CUES = {s['id']: Cue(s) for s in SCENES}


# =================================================================
# 公共组件：几何光学与色散实验腔（读取 optics_report.json 实测数据）
# =================================================================
def draw_optical_chamber(c, x, y, w, h, t, mode='bad', morph=0.0, ray_prog=1.0, show_intuition=0.0):
    """
    在矩形区域 (x, y, w, h) 内绘制光学实验腔。
    光学坐标系为 [0..1000] x [60..540]，自动缩放到目标矩形。
    mode: 'bad' (未标定全反射), 'good' (标定后双波长聚焦), 'morph' (从 bad 连续插值到 good)
    """
    card(c, x, y, w, h, 1.0, CYAN if morph > 0.5 else ROSE)
    sx = w / 1020.0
    sy = h / 500.0

    def pt(p):
        return (x + (p[0] + 10.0) * sx, y + (p[1] - 55.0) * sy)

    # 内部坐标网格与刻度
    for gx in range(100, 960, 100):
        px, _ = pt((gx, 100))
        line(c, px, y + 18, px, y + h - 18, BORDER, 0.22, 1.0)
    for gy in range(120, 500, 80):
        _, py = pt((100, gy))
        line(c, x + 18, py, x + w - 18, py, BORDER, 0.22, 1.0)

    # 插值计算当前棱镜与反射镜参数
    bad_cfg = OPT['bad_config']
    good_cfg = OPT['calibrated_config']
    m = ease(morph) if mode == 'morph' else (1.0 if mode == 'good' else 0.0)
    cur_rot = lerp(bad_cfg['prism_rot_deg'], good_cfg['prism_rot_deg'], m)
    cur_apex = lerp(bad_cfg['apex_deg'], good_cfg['apex_deg'], m)
    cur_mir = lerp(bad_cfg['mirror_deg'], good_cfg['mirror_deg'], m)

    p_verts = [pt(v) for v in prism_vertices(370.0, 325.0, 135.0, cur_rot, cur_apex)]
    m_seg = [pt(v) for v in mirror_segment(690.0, 395.0, 160.0, cur_mir)]
    baffle = [pt(v) for v in OPT['baffle']]
    det = [pt(v) for v in OPT['detector']]

    # 1. 绘制遮光挡板
    line(c, baffle[0][0], baffle[0][1], baffle[1][0], baffle[1][1], AMBER, 0.85, 6.0)
    T(c, '遮光挡板', baffle[0][0] - 12, baffle[0][1] - 16, 17, AMBER, 0.85, align='c')

    # 2. 绘制反射镜与底座
    line(c, m_seg[0][0], m_seg[0][1] + 5, m_seg[1][0], m_seg[1][1] + 5, DIM, 0.7, 7.0)
    line(c, m_seg[0][0], m_seg[0][1], m_seg[1][0], m_seg[1][1], SNOW, 0.95, 3.6)
    T(c, f'反射镜 {cur_mir:+.1f}°', (m_seg[0][0] + m_seg[1][0]) / 2, m_seg[1][1] + 28, 17, SILVER, 0.88, mono=True, align='c')

    # 3. 绘制右侧双光谱传感器阵列
    line(c, det[0][0], det[0][1], det[1][0], det[1][1], BORDER, 0.85, 4.0)
    s1_pt = pt((900.0, OPT['good_rays']['488nm']['sensor_y']))
    s2_pt = pt((900.0, OPT['good_rays']['458nm']['sensor_y']))
    rrect(c, s2_pt[0] - 7, s2_pt[1] - 8, 16, 16, 3, PANEL2, 1.0, VIOLET, 0.9, 1.8)
    rrect(c, s1_pt[0] - 7, s1_pt[1] - 8, 16, 16, 3, PANEL2, 1.0, CYAN, 0.9, 1.8)
    T(c, 'S2 (458nm)', s2_pt[0] - 14, s2_pt[1] - 14, 15, VIOLET, 0.94, mono=True, align='r')
    T(c, 'S1 (488nm)', s1_pt[0] - 14, s1_pt[1] + 16, 15, CYAN, 0.94, mono=True, align='r')

    # 4. 绘制色散棱镜
    prism_path = skia.Path()
    prism_path.moveTo(*p_verts[0])
    prism_path.lineTo(*p_verts[1])
    prism_path.lineTo(*p_verts[2])
    prism_path.close()
    psh = skia.GradientShader.MakeLinear(
        [skia.Point(*p_verts[0]), skia.Point(*p_verts[2])],
        [col(CYAN, 0.24), col(BLUE, 0.16), col(VIOLET, 0.26)]
    )
    c.drawPath(prism_path, skia.Paint(AntiAlias=True, Shader=psh))
    poly(c, p_verts, mix(ROSE, CYAN, m), 0.92, 2.8, close=True)
    T(c, f'火石玻璃棱镜  顶角 {cur_apex:.0f}° · 倾角 {cur_rot:+.0f}°',
      (p_verts[1][0] + p_verts[2][0]) / 2, max(p_verts[1][1], p_verts[2][1]) + 28, 18, SILVER, 0.9, mono=True, align='c')

    # 5. 绘制激光发射器
    src_pt = pt((90.0, 310.0))
    rrect(c, src_pt[0] - 64, src_pt[1] - 22, 68, 44, 8, PANEL2, 1.0, CYAN, 0.9, 2.0)
    T(c, 'Ar+', src_pt[0] - 30, src_pt[1], 19, CYAN, 1.0, weight=700, mono=True, align='c')

    # 6. 直觉虚线（若开启）
    if show_intuition > 0.004:
        i_pts = [src_pt, pt((370.0, 265.0)), s1_pt]
        poly(c, i_pts, AMBER, 0.75 * show_intuition, 2.4)
        T(c, '直觉草图（未计折射与临界角）', (i_pts[1][0] + i_pts[2][0]) / 2, i_pts[1][1] - 22, 18, AMBER, show_intuition, align='c')

    # 7. 实时追踪当前角度下的双波长真实光线
    if ray_prog > 0.004:
        r488 = trace_wavelength(488.0, cur_rot, cur_mir, cur_apex)
        r458 = trace_wavelength(458.0, cur_rot, cur_mir, cur_apex)
        pts_488 = [pt(p) for p in r488['path']]
        pts_458 = [pt(p) for p in r458['path']]

        end_458 = trace_poly(c, pts_458, ray_prog, VIOLET, 0.92, 3.8, 12.0)
        end_488 = trace_poly(c, pts_488, ray_prog, CYAN, 0.95, 4.0, 12.0)

        # 光子脉冲沿光路行进
        for hue, r_pts, ph in ((CYAN, pts_488, 0.0), (VIOLET, pts_458, 0.42)):
            u = (t * 0.55 + ph) % 1.0
            if u <= ray_prog:
                p_Wave = trace_poly(c, r_pts, u, hue, 0.0, 0.0, 0.0)
                glow(c, p_Wave[0], p_Wave[1], 18, hue, 0.75)
                c.drawCircle(p_Wave[0], p_Wave[1], 4.2, P(SNOW, 0.95))

        # 若发生全反射，在出射面交点处画红色闪光与法线提示
        if r458['reason'] == 'total_internal_reflection' and ray_prog > 0.55:
            tir_pt = pts_458[2]
            pulse = 0.65 + 0.35 * math.sin(t * 7.0)
            glow(c, tir_pt[0], tir_pt[1], 38, ROSE, 0.65 * pulse)
            c.drawCircle(tir_pt[0], tir_pt[1], 7.0, P(ROSE, 1.0, 2.5))
            T(c, f"全反射! sinθt = {r458['sin_t']:.3f} > 1", tir_pt[0] + 18, tir_pt[1] - 16, 19, ROSE, 0.98, weight=600, mono=True)
        elif r488['ok'] and r458['ok'] and ray_prog > 0.92:
            glow(c, end_488[0], end_488[1], 28, CYAN, 0.7)
            glow(c, end_458[0], end_458[1], 28, VIOLET, 0.7)


# =================================================================
# 场景 0：开场（氩光之问）
# =================================================================
def s_intro(c, t, sc, cu):
    t_tir = cu.w(1, '斯涅尔') - 0.25
    t_title = cu.w(2, 'Gemini') - 0.35

    chamber_a = 1.0 - ease(seg(t, t_title, t_title + 0.65))
    if chamber_a > 0.004:
        with layer(c, chamber_a):
            intuition_a = ease(seg(t, 0.3, 1.1)) * (1.0 - ease(seg(t, t_tir, t_tir + 0.5)))
            tir_prog = ease(seg(t, t_tir, t_tir + 1.2))
            draw_optical_chamber(c, 70, 140, 1080, 740, t, mode='bad', morph=0.0, ray_prog=tir_prog, show_intuition=intuition_a)

            card(c, 1185, 140, 665, 740, 1.0, ROSE if t >= t_tir else AMBER)
            T(c, 'ARGON ION LASER  ·  光学实验台', 1225, 195, 20, CYAN, 0.9, weight=600, mono=True)
            T(c, '双波长色散与全反射', 1225, 252, 42, SNOW, 1.0, weight=600)
            line(c, 1225, 300, 1810, 300, BORDER, 0.8, 1.5)

            T(c, '入射波长 λ₁ / λ₂', 1225, 348, 22, SILVER)
            T(c, '488 nm  /  458 nm', 1225, 395, 38, CYAN, 1.0, weight=600, mono=True)

            T(c, '斯涅尔折射定律（Snell\'s Law）', 1225, 472, 22, SILVER)
            T(c, 'n₁ · sin θ₁ = n₂ · sin θ₂', 1225, 520, 36, SNOW, 0.95, weight=600, mono=True)

            if t < t_tir:
                chip(c, '直觉预期：直接穿出棱镜到达传感器', 1517, 650, 23, AMBER, PANEL2, 0.95, AMBER, 0.8, ease(seg(t, 0.8, 1.5)), padx=24)
            else:
                fa = ease(seg(t, t_tir + 0.3, t_tir + 0.8))
                rrect(c, 1225, 588, 585, 145, 14, mix(PANEL, ROSE, 0.18), fa, ROSE, fa, 2.0)
                cross_mark(c, 1268, 636, 22, ROSE, fa, 4.0)
                T(c, '出射面发生全反射（TIR）', 1304, 636, 30, ROSE, fa, weight=600)
                T(c, 'sin θt = 1.1127 > 1.000  ·  光束被困在棱镜内', 1255, 692, 22, SNOW, fa, mono=True)
                T(c, '靠直觉画线会算错，必须结合物理定律与代码校验', 1225, 795, 23, SILVER, fa)

    ta = ease(seg(t, t_title + 0.15, t_title + 0.85))
    if ta > 0.004:
        with layer(c, ta):
            gemini_star(c, 960, 305, 58, t, ta)
            chip(c, '18 Ar  ·  Google DeepMind Frontier Model', 960, 415, 20, CYAN, PANEL2, 0.92, CYAN, 0.65, ta, weight=600, mono=True, padx=26)
            T(c, 'Google Gemini 4 Argon', 960, 515 + (1.0 - ta) * 20, 92, SNOW, ta, weight=700, align='c')
            T(c, '原生多模态 · 稀疏混合专家 · 强化学习推理与实测闭环', 960, 615, 36, VIOLET, ease(seg(t, t_title + 0.5, t_title + 1.2)), weight=500, align='c')
            T(c, '一部完全由代码与真实几何光学计算驱动的科普短片', 960, 685, 25, SILVER, ease(seg(t, t_title + 0.9, t_title + 1.6)), align='c')


# =================================================================
# 场景 1：原生多模态切分（Native Multimodal Tokenization）
# =================================================================
MODALITIES = [
    ('TEXT · 文本与公式', 'n(λ) = A + B/λ²', BLUE, ['n(λ)', '=', 'A+B/λ²']),
    ('IMAGE · 光学图纸', '2D 视觉图块 (Patches)', CYAN, ['P_01', 'P_02', 'P_03']),
    ('AUDIO · 实验语音', '频谱帧 (Spectrogram)', VIOLET, ['A_01', 'A_02', 'A_03']),
    ('VIDEO · 动态视频', '时空管块 (Tubelets)', AMBER, ['V_t0', 'V_t1', 'V_t2']),
    ('PDF · 器件手册', '版面与图表 token', MINT, ['D_p1', 'D_tb', 'D_eq']),
]


def s_multimodal(c, t, sc, cu):
    t_tok = cu.w(1, '切分') - 0.35
    t_vec = cu.w(2, '向量空间') - 0.45

    # 左侧五类原生输入卡片
    for i, (title, sub, hue, toks) in enumerate(MODALITIES):
        cy = 188 + i * 145
        a_in = ease(seg(t, 0.15 + i * 0.12, 0.65 + i * 0.12))
        card(c, 74, cy - 56, 410, 112, a_in, hue, 14)
        T(c, title, 102, cy - 22, 22, hue, a_in, weight=600)
        T(c, sub, 102, cy + 18, 20, SNOW, a_in * 0.9, mono=True)

        # 右侧微缩多模态示意图标
        ix, iy = 420, cy
        if i == 0:
            chip(c, 'λ', ix, iy, 22, hue, PANEL2, 1.0, hue, 0.8, a_in, mono=True, padx=14)
        elif i == 1:
            for r in range(2):
                for k in range(2):
                    rrect(c, ix - 22 + k * 23, iy - 22 + r * 23, 19, 19, 3, PANEL2, a_in, hue, a_in, 1.5)
        elif i == 2:
            for k in range(7):
                bh = 10 + 24 * (0.5 + 0.5 * math.sin(t * 4.0 + k * 0.9))
                line(c, ix - 24 + k * 8, iy - bh / 2, ix - 24 + k * 8, iy + bh / 2, hue, a_in, 3.0)
        elif i == 3:
            for k in range(3):
                rrect(c, ix - 24 + k * 9, iy - 18 + k * 6, 28, 22, 3, PANEL, a_in, hue, a_in, 1.5)
        else:
            rrect(c, ix - 18, iy - 22, 36, 44, 4, PANEL2, a_in, hue, a_in, 1.6)
            for k in range(3):
                line(c, ix - 10, iy - 10 + k * 10, ix + 10, iy - 10 + k * 10, hue, a_in, 2.0)

        # 中间汇聚流线与离散 token
        p_flow = ease(seg(t, t_tok + i * 0.10, t_tok + 0.85 + i * 0.10))
        if p_flow > 0.004:
            p0 = (484, cy)
            p3 = (845, 478 + (i - 2) * 52)
            pts = bez_pts(p0, (640, cy), (710, p3[1]), p3, p_flow, 28)
            poly(c, pts, hue, 0.68 * p_flow, 2.6)
            for k, tk in enumerate(toks):
                u = clamp((p_flow * 1.25) - k * 0.25)
                if u > 0.05:
                    bx, by = bezier(p0, (640, cy), (710, p3[1]), p3, clamp(u * 0.78 + 0.12))
                    chip(c, tk, bx, by, 16, SNOW, mix(PANEL, hue, 0.28), 0.95, hue, 0.9, u, mono=True, padx=10, h=28)

    # 中央多模态编码棱镜核
    enc_a = ease(seg(t, t_tok - 0.1, t_tok + 0.6))
    if enc_a > 0.004:
        card(c, 835, 255, 250, 445, enc_a, VIOLET, 20)
        gemini_star(c, 960, 355, 34, t, enc_a, CYAN, VIOLET)
        T(c, '原生多模态', 960, 438, 28, SNOW, enc_a, weight=600, align='c')
        T(c, '统一编码器', 960, 478, 28, CYAN, enc_a, weight=600, align='c')
        T(c, 'Native Multimodal', 960, 532, 18, SILVER, enc_a, mono=True, align='c')
        T(c, 'Tokenizer & Patchifier', 960, 560, 17, SILVER, enc_a, mono=True, align='c')
        chip(c, '同源词表与嵌入', 960, 632, 18, VIOLET, PANEL2, 0.9, VIOLET, 0.7, enc_a, padx=18)

    # 右侧：共享高维向量空间矩阵
    vec_a = ease(seg(t, t_vec, t_vec + 0.75))
    if vec_a > 0.004:
        card(c, 1140, 155, 705, 725, vec_a, CYAN, 18)
        T(c, 'SHARED EMBEDDING SPACE  ·  统一高维向量序列', 1180, 208, 20, CYAN, vec_a, weight=600, mono=True)
        T(c, '不同模态的 token 变成同规格向量，直接拼成一条序列', 1180, 252, 23, SNOW, vec_a)

        cols_tok = [
            ('n(λ)', BLUE, '文本'),
            ('A+B/λ²', BLUE, '公式'),
            ('Patch_1', CYAN, '图像'),
            ('Patch_2', CYAN, '图像'),
            ('Audio_1', VIOLET, '音频'),
            ('Video_0', AMBER, '视频'),
            ('PDF_tb', MINT, '文档'),
        ]
        for k, (tk_name, hue, m_name) in enumerate(cols_tok):
            cx = 1212 + k * 88
            ca = ease(seg(t, t_vec + 0.15 + k * 0.08, t_vec + 0.65 + k * 0.08))
            arrow(c, 1085, 478, cx - 28, 330, hue, 0.35 * ca, 1.8, 8)
            chip(c, m_name, cx, 315, 15, hue, PANEL2, 0.9, hue, 0.7, ca, padx=10, h=26)
            chip(c, tk_name, cx, 358, 15, SNOW, mix(PANEL, hue, 0.25), 0.95, hue, 0.85, ca, mono=True, padx=8, w=78, h=30)

            # 向量维度数值条
            rrect(c, cx - 34, 392, 68, 390, 10, PANEL2, 0.9 * ca, hue, 0.55 * ca, 1.4)
            for d_idx in range(11):
                vy = 418 + d_idx * 32
                val = math.sin(k * 1.7 + d_idx * 0.95 + t * 1.6)
                bw = abs(val) * 26
                bar_col = hue if val >= 0 else VIOLET
                line(c, cx, vy, cx + (bw if val >= 0 else -bw), vy, bar_col, 0.85 * ca, 4.5)
                T(c, f'{val:+.2f}', cx, vy - 11, 11, SILVER, 0.65 * ca, mono=True, align='c')
        T(c, '* 示意：所有模态均映射为相同维度 d 的浮点向量，进入同一个 Transformer 主干', 1180, 832, 18, DIM, vec_a)


# =================================================================
# 场景 2：稀疏混合专家（Sparse Mixture-of-Experts）
# =================================================================
EXPERTS = [
    ('E1', '几何与光学', CYAN),
    ('E2', '符号数学推导', BLUE),
    ('E3', '视觉图块解析', VIOLET),
    ('E4', 'Python 代码合成', MINT),
    ('E5', '长视频时序', AMBER),
    ('E6', '物理常数校验', CYAN),
    ('E7', '文档结构分析', BLUE),
    ('E8', '安全与边界策略', ROSE),
]

MOE_TOKENS = [
    ('sin θt > 1', '光学不等式', (0, 1)),
    ('Patch_棱镜', '视觉几何图块', (2, 0)),
    ('def refract', '代码函数定义', (3, 1)),
    ('458 nm', '氩紫光谱参数', (5, 0)),
]


def s_moe(c, t, sc, cu):
    t_moe = cu.w(1, '稀疏混合专家') - 0.3
    t_route = cu.w(2, '门控路由') - 0.3
    t_cap = cu.w(3, '刀刃') - 0.3

    # 左侧：稠密模型 vs 稀疏混合专家对比卡
    card(c, 70, 145, 480, 745, 1.0, BLUE)
    T(c, 'ARCHITECTURE  ·  架构对比', 105, 195, 20, CYAN, 0.9, weight=600, mono=True)
    T(c, '稠密激活 vs 稀疏 MoE', 105, 245, 36, SNOW, 1.0, weight=600)

    # 稠密示意
    rrect(c, 105, 288, 410, 210, 14, PANEL2, 0.9, BORDER, 0.8)
    T(c, '传统稠密 Transformer (Dense)', 130, 322, 22, SILVER, 0.95, weight=600)
    T(c, '每个 token 都激活 100% 参数', 130, 354, 18, ROSE, 0.9)
    for r in range(3):
        for k in range(6):
            rrect(c, 130 + k * 60, 382 + r * 34, 48, 24, 5, mix(PANEL, ROSE, 0.45), 0.95, ROSE, 0.85, 1.5)

    # 稀疏 MoE 示意
    s_a = ease(seg(t, t_moe, t_moe + 0.65))
    rrect(c, 105, 520, 410, 235, 14, PANEL2, 0.95 * s_a, CYAN, 0.85 * s_a)
    T(c, 'Gemini 4 Argon 稀疏 MoE', 130, 554, 22, CYAN, s_a, weight=600)
    T(c, '每个 token 仅路由至少数专精专家', 130, 586, 18, MINT, s_a)
    active_demo = {(0, 1), (0, 4), (1, 0), (1, 3), (2, 2), (2, 5)}
    for r in range(3):
        for k in range(6):
            on = (r, k) in active_demo
            fill_c = mix(PANEL, CYAN, 0.55) if on else PANEL
            str_c = CYAN if on else BORDER
            rrect(c, 130 + k * 60, 616 + r * 36, 48, 25, 5, fill_c, s_a, str_c, s_a * (0.95 if on else 0.4), 1.6)

    chip(c, 'Google TPU Pods  ·  JAX + ML Pathways 从头训练', 310, 815, 17, AMBER, PANEL2, 0.9, AMBER, 0.7, s_a, padx=16)

    # 右侧主舞台：动态门控路由与专家激活
    card(c, 585, 145, 1265, 745, 1.0, VIOLET)
    T(c, 'SPARSE MIXTURE-OF-EXPERTS  ·  门控路由动态分发（示意）', 625, 195, 20, VIOLET, 0.95, weight=600, mono=True)
    T(c, '按 token 特征动态点亮专精专家，兼顾超大总容量与单步效率', 625, 242, 25, SNOW, 0.95)

    # 当前轮询激活哪个 token
    active_idx = int(max(0.0, t - t_route) / 1.45) % len(MOE_TOKENS)
    active_tok, _, active_exps = MOE_TOKENS[active_idx]

    # 1. 左侧待路由 token 列
    for i, (tk, desc, exps) in enumerate(MOE_TOKENS):
        ty = 345 + i * 112
        is_cur = (i == active_idx) and (t >= t_route - 0.2)
        hi = 1.0 if is_cur else 0.45
        hue = CYAN if is_cur else BORDER
        if is_cur:
            glow(c, 725, ty, 75, CYAN, 0.28)
        rrect(c, 625, ty - 38, 210, 76, 12, PANEL2, hi, hue, hi, 2.2 if is_cur else 1.4)
        T(c, tk, 730, ty - 10, 23, SNOW if is_cur else SILVER, hi, weight=600, mono=True, align='c')
        T(c, desc, 730, ty + 20, 16, CYAN if is_cur else DIM, hi, align='c')

    # 2. 中央门控路由器 G(x)
    gx, gy = 1045, 512
    glow(c, gx, gy, 115, VIOLET, 0.26)
    rrect(c, gx - 95, gy - 115, 190, 230, 22, PANEL2, 0.98, VIOLET, 0.95, 2.4)
    gemini_star(c, gx, gy - 52, 24, t, 1.0, CYAN, VIOLET)
    T(c, '门控路由', gx, gy + 4, 27, SNOW, 1.0, weight=600, align='c')
    T(c, 'Router G(x)', gx, gy + 40, 19, VIOLET, 0.95, mono=True, align='c')
    T(c, 'Top-K 权重选择', gx, gy + 76, 17, SILVER, 0.85, align='c')

    # 从当前 token 到 Router 的连线
    cur_ty = 345 + active_idx * 112
    pts_in = bez_pts((835, cur_ty), (915, cur_ty), (900, gy), (gx - 95, gy), 1.0, 24)
    poly(c, pts_in, CYAN, 0.88, 3.2)

    # 3. 右侧 8 个专家子网络（两列排布）与路由光线
    sum_x, sum_y = 1755, 512
    for idx, (eid, ename, ehue) in enumerate(EXPERTS):
        col_i = idx // 4
        row_i = idx % 4
        ex = 1345 + col_i * 235
        ey = 325 + row_i * 122
        selected = (idx in active_exps) and (t >= t_route - 0.1)

        # Router -> Expert 贝塞尔光束
        if selected:
            p_start = (gx + 95, gy)
            p_end = (ex - 92, ey)
            b_pts = bez_pts(p_start, (gx + 165, gy), (ex - 150, ey), p_end, 1.0, 28)
            poly(c, b_pts, ehue, 0.25, 10.0)
            poly(c, b_pts, ehue, 0.95, 3.2)
            u_pulse = (t * 1.4) % 1.0
            px, py = bezier(p_start, (gx + 165, gy), (ex - 150, ey), p_end, u_pulse)
            glow(c, px, py, 20, ehue, 0.85)
            c.drawCircle(px, py, 4.5, P(SNOW, 1.0))

            # Expert -> Combiner 汇总线
            if col_i == 0:
                line(c, ex + 92, ey, sum_x - 52, sum_y, ehue, 0.65, 2.4, dash=[8, 6])
            else:
                line(c, ex + 92, ey, sum_x - 52, sum_y, ehue, 0.85, 2.6)

        if selected:
            glow(c, ex, ey, 68, ehue, 0.28)
        rrect(c, ex - 92, ey - 38, 184, 76, 12,
              mix(PANEL2, ehue, 0.22) if selected else PANEL,
              0.96 if selected else 0.55,
              ehue if selected else BORDER,
              0.95 if selected else 0.45,
              2.4 if selected else 1.3)
        T(c, eid, ex - 64, ey - 10, 20, ehue if selected else DIM, 1.0, weight=700, mono=True)
        T(c, '激活' if selected else '待机', ex + 52, ey - 10, 15, MINT if selected else DIM, 0.9, align='c')
        T(c, ename, ex, ey + 18, 19, SNOW if selected else SILVER, 0.95 if selected else 0.5, weight=500, align='c')

    # 右端加权汇总节点
    rrect(c, sum_x - 52, sum_y - 54, 104, 108, 16, PANEL2, 0.95, MINT, 0.85, 2.0)
    T(c, 'Σ', sum_x, sum_y - 12, 34, MINT, 1.0, weight=700, align='c')
    T(c, '加权输出', sum_x, sum_y + 26, 16, SNOW, 0.9, align='c')

    T(c, '* 注：Google DeepMind 模型卡确认采用稀疏 MoE Transformer；具体层数、专家总数与每次激活比例未公开（本图 Top-2 / 8 专家为原理示意）',
      625, 848, 17, DIM, ease(seg(t, t_cap - 0.3, t_cap + 0.5)))


# =================================================================
# 场景 3：跨模态注意力（Cross-Modal Attention & 3D Space）
# =================================================================
CM_NODES = [
    ('图块: 棱镜出射面', (-1.25, -0.55, 0.35), CYAN),
    ('图块: 遮光挡板', (-1.05, 0.70, -0.45), CYAN),
    ('文本: “出射面全反射”', (0.05, -0.85, -0.30), BLUE),
    ('公式: n₁sinθ₁=n₂sinθ₂', (0.25, 0.15, 0.85), VIOLET),
    ('公式: n(λ)=A+B/λ²', (1.15, -0.40, 0.20), VIOLET),
    ('代码: sin2_t > 1.0', (1.10, 0.65, -0.35), MINT),
]

CM_ARCS = [
    (2, 0, 0.92),  # “出射面全反射” <-> 图块: 棱镜出射面
    (2, 3, 0.88),  # “出射面全反射” <-> 斯涅尔公式
    (2, 5, 0.95),  # “出射面全反射” <-> 代码 sin2_t > 1.0
    (0, 4, 0.76),  # 图块 <-> 柯西色散公式
    (3, 5, 0.84),  # 斯涅尔公式 <-> 代码
]


def proj3d(pt3, yaw, pitch=0.28, cx=555, cy=525, scale=215.0):
    x, y, z = pt3
    x1 = x * math.cos(yaw) + z * math.sin(yaw)
    z1 = -x * math.sin(yaw) + z * math.cos(yaw)
    y2 = y * math.cos(pitch) - z1 * math.sin(pitch)
    z2 = y * math.sin(pitch) + z1 * math.cos(pitch)
    persp = 3.6 / (3.6 + z2)
    return cx + x1 * scale * persp, cy + y2 * scale * persp, persp


def s_attention(c, t, sc, cu):
    t_lock = cu.w(1, '同时锁住') - 0.35
    t_upd = cu.w(2, '多层交替更新') - 0.35

    # 左舞台：三维跨模态表征空间与注意力光弧
    card(c, 70, 145, 970, 745, 1.0, CYAN)
    T(c, '3D CROSS-MODAL LATENT SPACE  ·  跨模态联合注意力空间', 108, 195, 20, CYAN, 0.9, weight=600, mono=True)
    T(c, '文字、图纸图块、物理公式与代码变量在同一次注意力计算中互相关联', 108, 240, 23, SNOW, 0.95)

    yaw = t * 0.32 - 0.4
    # 绘制 3D 坐标环与参考轴
    ring_pts = [proj3d((math.cos(a) * 1.45, 0.0, math.sin(a) * 1.45), yaw)[:2] for a in np.linspace(0, 2 * math.pi, 48)]
    poly(c, ring_pts, BORDER, 0.45, 1.5, close=True)
    for axis in (((-1.5, 0, 0), (1.5, 0, 0)), ((0, -1.1, 0), (0, 1.1, 0)), ((0, 0, -1.5), (0, 0, 1.5))):
        p1 = proj3d(axis[0], yaw)
        p2 = proj3d(axis[1], yaw)
        line(c, p1[0], p1[1], p2[0], p2[1], BORDER, 0.35, 1.2)

    proj_nodes = [proj3d(p, yaw) for _, p, _ in CM_NODES]
    lock_a = ease(seg(t, t_lock, t_lock + 0.8))

    # 绘制跨模态注意力弧线
    if lock_a > 0.004:
        for i, j, weight in CM_ARCS:
            x1, y1, _ = proj_nodes[i]
            x2, y2, _ = proj_nodes[j]
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 58 * weight
            b_pts = bez_pts((x1, y1), (mx, my), (mx, my), (x2, y2), lock_a, 26)
            hue = mix(CM_NODES[i][2], CM_NODES[j][2], 0.5)
            poly(c, b_pts, hue, 0.24 * lock_a, 9.0)
            poly(c, b_pts, hue, 0.90 * lock_a, 2.8)
            u_p = (t * 0.85 + i * 0.21) % 1.0
            if u_p <= lock_a:
                px, py = bezier((x1, y1), (mx, my), (mx, my), (x2, y2), u_p)
                glow(c, px, py, 16, hue, 0.8)
                c.drawCircle(px, py, 3.8, P(SNOW, 0.95))

    # 绘制 3D 节点标签
    for idx, ((name, _, hue), (nx, ny, s_p)) in enumerate(zip(CM_NODES, proj_nodes)):
        glow(c, nx, ny, 34 * s_p, hue, 0.35)
        c.drawCircle(nx, ny, 7.5 * s_p, P(hue, 1.0))
        c.drawCircle(nx, ny, 3.2 * s_p, P(SNOW, 1.0))
        chip(c, name, nx, ny - 28 * s_p, 16, SNOW, PANEL2, 0.92, hue, 0.85, 0.95, mono=True, padx=12, h=28)

    # 右舞台：跨模态注意力热力矩阵 + 多层表征演进
    card(c, 1075, 145, 775, 425, 1.0, VIOLET)
    T(c, 'CROSS-ATTENTION WEIGHTS  ·  跨模态注意力热力示意', 1112, 192, 19, VIOLET, 0.9, weight=600, mono=True)
    short_names = ['图:出射面', '图:挡板', '文:全反射', '式:斯涅尔', '式:柯西', '码:sin2_t']
    col_hdrs = ['出射', '挡板', '全反', '斯涅', '柯西', '代码']
    mx0, my0, cell = 1235, 258, 48
    for k, (nm, chdr) in enumerate(zip(short_names, col_hdrs)):
        T(c, nm, mx0 - 14, my0 + k * cell + cell / 2, 15, SILVER, 0.9, mono=True, align='r')
        T(c, chdr, mx0 + k * cell + cell / 2, my0 - 16, 14, SILVER, 0.88, align='c')
    for r in range(6):
        for k in range(6):
            base_w = 0.85 if r == k else 0.12
            for a_i, a_j, aw in CM_ARCS:
                if (r == a_i and k == a_j) or (r == a_j and k == a_i):
                    base_w = aw * (0.35 + 0.65 * lock_a)
            hue = CYAN if base_w > 0.7 else VIOLET if base_w > 0.35 else PANEL2
            rrect(c, mx0 + k * cell + 3, my0 + r * cell + 3, cell - 6, cell - 6, 5,
                  mix(PANEL2, hue, base_w), 0.95, BORDER, 0.45, 1.0)

    # 右侧说明文字
    T(c, '高亮单元格：', 1555, 290, 20, SNOW, 0.95, weight=600)
    T(c, '查询词“出射面全反射”', 1555, 330, 18, CYAN, 0.9)
    T(c, '同时强烈关注：', 1555, 362, 18, SILVER, 0.9)
    T(c, '· 图块: 棱镜出射面', 1555, 398, 18, SNOW, lock_a, mono=True)
    T(c, '· 公式: 斯涅尔定律', 1555, 430, 18, SNOW, lock_a, mono=True)
    T(c, '· 代码: sin2_t > 1.0', 1555, 462, 18, MINT, lock_a, mono=True)

    # 右下卡片：多层交替更新演进
    card(c, 1075, 595, 775, 295, 1.0, BLUE)
    T(c, 'LAYER ABSTRACTION  ·  多层交替更新表征', 1112, 640, 19, BLUE, 0.9, weight=600, mono=True)
    stages = [
        ('浅层', '边缘像素 · 词元符号', BLUE),
        ('中层', '棱镜界面 · 折射方程', CYAN),
        ('深层', '临界角冲突 · 全反射诊断', VIOLET),
        ('输出层', '精确角度标定与验证代码', MINT),
    ]
    for i, (lv, desc, hue) in enumerate(stages):
        sa = ease(seg(t, t_upd + i * 0.22, t_upd + 0.65 + i * 0.22))
        sy = 688 + i * 46
        chip(c, lv, 1158, sy, 16, hue, PANEL2, 0.95, hue, 0.8, 0.35 + 0.65 * sa, weight=600, w=86, h=32)
        T(c, desc, 1222, sy, 20, SNOW if sa > 0.5 else SILVER, 0.4 + 0.6 * sa, weight=500)
        line(c, 1520, sy, 1520 + 280 * sa, sy, hue, 0.85 * sa, 4.5)


# =================================================================
# 场景 4：百万统一窗口与长程解码（Unified 1M Context & Long Decode）
# =================================================================
def s_context(c, t, sc, cu):
    t_pool = cu.w(1, '共享') - 0.3
    t_long = cu.w(1, '长程解码') - 0.3
    t_cache = cu.w(2, '隐式缓存') - 0.3

    # 顶部百万窗口主看板
    card(c, 70, 140, 1780, 445, 1.0, CYAN)
    T(c, 'UNIFIED INPUT + OUTPUT CONTEXT WINDOW  ·  统一百万级上下文池', 112, 192, 20, CYAN, 0.9, weight=600, mono=True)
    num_p = eout(seg(t, 0.25, 1.35))
    cur_toks = int(round(1048576 * num_p))
    T(c, f'{cur_toks:,} tokens', 112, 268, 72, SNOW, 1.0, weight=700, mono=True)
    chip(c, '输入 + 输出共享同一 1M 容量池', 1075, 264, 21, CYAN, PANEL2, 0.92, CYAN, 0.75, ease(seg(t, t_pool, t_pool + 0.6)), padx=20)
    chip(c, 'Long Decode 最长可连续生成至 1M', 1565, 264, 21, VIOLET, PANEL2, 0.92, VIOLET, 0.75, ease(seg(t, t_long, t_long + 0.6)), padx=20)

    # 统一容量条形矩阵（展示 Input + Synchronous 64K Output + Long Decode 扩展区）
    bx, by, bw, bh = 112, 345, 1696, 130
    rrect(c, bx, by, bw, bh, 14, PANEL2, 0.95, BORDER, 0.85, 1.8)

    in_frac = 0.28
    sync_frac = 0.14
    long_p = ease(seg(t, t_long, t_long + 1.25))
    long_frac = 0.54 * long_p

    # 绘制内部微缩 token 粒子格栅
    cols_n, rows_n = 80, 8
    cw, ch_cell = (bw - 24) / cols_n, (bh - 24) / rows_n
    for k in range(cols_n):
        f_pos = k / cols_n
        for r in range(rows_n):
            cx = bx + 12 + k * cw
            cy = by + 12 + r * ch_cell
            if f_pos < in_frac:
                hue, al = BLUE, 0.82
            elif f_pos < in_frac + sync_frac:
                hue, al = CYAN, 0.88 * ease(seg(t, t_pool + 0.1, t_pool + 0.7))
            elif f_pos < in_frac + sync_frac + long_frac:
                hue, al = VIOLET, 0.88
            else:
                hue, al = BORDER, 0.22
            if al > 0.01:
                rrect(c, cx + 1.5, cy + 1.5, cw - 3, ch_cell - 3, 2, hue, al)

    # 分界标注
    x_in_end = bx + 12 + in_frac * (bw - 24)
    x_sync_end = bx + 12 + (in_frac + sync_frac) * (bw - 24)
    line(c, x_in_end, by - 12, x_in_end, by + bh + 12, SNOW, 0.8, 2.2)
    line(c, x_sync_end, by - 12, x_sync_end, by + bh + 12, CYAN, 0.85, 2.2, dash=[8, 6])

    T(c, '多模态输入 (代码库 / 视频 / PDF / 提示词)', bx + 16, by + bh + 38, 20, BLUE, 0.95, weight=600)
    T(c, '同步上限 64K (65,536)', (x_in_end + x_sync_end) / 2, by + bh + 38, 19, CYAN, 0.95, weight=600, mono=True, align='c')
    if long_p > 0.05:
        T(c, 'Long Decode 长程连续生成扩展区 → 直达 1,048,576 统一上限', x_sync_end + 24, by + bh + 38, 20, VIOLET, long_p, weight=600)

    # 下方两张卡片：长程解码机制 vs 隐式上下文缓存
    ca = ease(seg(t, t_long - 0.1, t_long + 0.6))
    card(c, 70, 610, 865, 280, ca, VIOLET)
    T(c, 'LONG DECODE  ·  超长连续输出', 108, 660, 20, VIOLET, ca, weight=600, mono=True)
    T(c, '突破单次 64K 输出限制，适配整库重构与长篇形式化证明', 108, 708, 24, SNOW, ca, weight=600)
    T(c, '· 默认同步上限：65,536 tokens（流式 / SDK）', 108, 762, 20, SILVER, ca, mono=True)
    T(c, '· 开启 Long Decode：最高可用 (1,048,576 − 输入 token 数)', 108, 804, 20, CYAN, ca, mono=True)
    T(c, '· SDK 自动续接长输出轨迹，无需手动拆分任务', 108, 846, 20, SILVER, ca)

    cb = ease(seg(t, t_cache, t_cache + 0.7))
    card(c, 985, 610, 865, 280, cb, MINT)
    T(c, 'IMPLICIT CACHING  ·  默认隐式缓存', 1025, 660, 20, MINT, cb, weight=600, mono=True)
    T(c, '满 4,096 tokens 自动启用前缀缓存，无需手动管理缓存对象', 1025, 708, 24, SNOW, cb, weight=600)
    T(c, '-95%', 1695, 775, 74, MINT, cb, weight=700, mono=True, align='c')
    T(c, '缓存命中输入费用减免', 1695, 838, 19, SILVER, cb, align='c')
    T(c, '· 触发门槛：Prompt ≥ 4,096 tokens 自动生效', 1025, 766, 20, SILVER, cb, mono=True)
    T(c, '· 架构变更：移除旧版显式 cached_content 接口', 1025, 808, 20, AMBER, cb, mono=True)
    T(c, '· 多轮 Agent 循环复用长背景资料时显著降低成本', 1025, 848, 20, SILVER, cb)


# =================================================================
# 场景 5：强化学习思考与思维签名（Thinking Levels & Thought Signatures）
# =================================================================
def s_thinking(c, t, sc, cu):
    t_lv = cu.w(1, 'low') - 0.25
    t_med = cu.w(1, 'medium') - 0.15
    t_high = cu.w(1, 'high') - 0.15
    t_prune = cu.w(2, '小角度') - 0.3
    t_sig = cu.w(3, '思维签名') - 0.35

    # 左主舞台：多步推理树与假设剪枝
    card(c, 70, 140, 1300, 505, 1.0, VIOLET)
    T(c, 'REINFORCEMENT LEARNING FOR REASONING  ·  多步推演与定理证明后训练', 108, 190, 20, VIOLET, 0.9, weight=600, mono=True)
    T(c, '回答前在内部推演多条物理与数学分支，排除近似陷阱', 108, 236, 24, SNOW, 0.95)

    root_pt = (195, 425)
    branches = [
        ('分支 A：小角度近似', '假设 sin θ ≈ θ (线性近似)', '高折射率下出射角误差 > 18%', (530, 315), (915, 315), False, t_prune),
        ('分支 B：忽略波长色散', '假设 488nm 与 458nm 折射率相同', '漏掉 458nm 优先触发全反射', (530, 425), (915, 425), False, t_prune + 0.55),
        ('分支 C：精确向量斯涅尔 + 柯西色散', 'n(458)=1.7802, n(488)=1.7564', '求得顶角 44°、倾角 +4° 双束聚焦', (530, 535), (915, 535), True, t_prune + 1.10),
    ]

    for b_idx, (b_title, b_step, b_res, p1, p2, ok, t_b) in enumerate(branches):
        ba = ease(seg(t, 0.35 + b_idx * 0.2, 0.95 + b_idx * 0.2))
        eval_a = ease(seg(t, t_b, t_b + 0.55))
        hue = (MINT if ok else ROSE) if eval_a > 0.3 else (CYAN if ok else SILVER)

        pts1 = bez_pts((root_pt[0] + 75, root_pt[1]), (340, root_pt[1]), (355, p1[1]), (p1[0] - 135, p1[1]), ba, 22)
        poly(c, pts1, hue, 0.75 * ba, 2.6)
        rrect(c, p1[0] - 135, p1[1] - 34, 270, 68, 12, PANEL2, 0.95 * ba, hue, 0.85 * ba, 1.8)
        T(c, b_title, p1[0], p1[1] - 9, 18, SNOW, ba, weight=600, align='c')
        T(c, b_step, p1[0], p1[1] + 16, 15, SILVER, ba, mono=True, align='c')

        line(c, p1[0] + 135, p1[1], p2[0] - 155, p2[1], hue, 0.8 * ba, 2.4)
        rrect(c, p2[0] - 155, p2[1] - 34, 310, 68, 12,
              mix(PANEL2, hue, 0.18 * eval_a), 0.95 * ba, hue, 0.9 * ba, 2.0)
        T(c, b_res, p2[0] - 12, p2[1], 17, SNOW, ba, weight=500, align='c')
        if eval_a > 0.1:
            if ok:
                check(c, p2[0] + 128, p2[1], 18, MINT, eval_a, 3.6)
            else:
                cross_mark(c, p2[0] + 128, p2[1], 16, ROSE, eval_a, 3.6)

    # 根节点与最终采纳节点
    chip(c, '光路标定问题', root_pt[0], root_pt[1], 20, SNOW, PANEL2, 1.0, CYAN, 0.95, 1.0, weight=600, padx=18, h=48)
    final_a = ease(seg(t, t_prune + 1.3, t_prune + 1.9))
    if final_a > 0.004:
        arrow(c, 1070, 535, 1155, 535, MINT, final_a, 3.0, 11)
        rrect(c, 1160, 495, 180, 80, 14, mix(PANEL2, MINT, 0.25), final_a, MINT, final_a, 2.2)
        T(c, '生成验证脚本', 1250, 523, 19, MINT, final_a, weight=600, align='c')
        T(c, 'optics_verify.py', 1250, 550, 15, SNOW, final_a, mono=True, align='c')

    # 左下卡片：跨轮次思维签名（Thought Signatures）
    sig_a = ease(seg(t, t_sig, t_sig + 0.7))
    card(c, 70, 670, 1300, 220, max(0.25, sig_a), CYAN)
    T(c, 'THOUGHT SIGNATURES  ·  多轮工具调用中的思维签名保持', 108, 715, 20, CYAN, max(0.4, sig_a), weight=600, mono=True)
    steps_sig = [
        ('第 1 轮推理', '推导临界角公式 + 发起工具调用', 240, BLUE),
        ('thought_signature', '在对话历史中完整回传推理状态签名', 680, VIOLET),
        ('第 2 轮推理', '接收实测结果 + 延续上一轮脉络修正参数', 1125, MINT),
    ]
    for idx, (st_title, st_sub, sx, shue) in enumerate(steps_sig):
        rrect(c, sx - 145, 748, 290, 108, 14, PANEL2, 0.95 * sig_a, shue, 0.85 * sig_a, 1.8)
        T(c, st_title, sx, 782, 22, shue, sig_a, weight=600, mono=True, align='c')
        T(c, st_sub, sx, 820, 17, SNOW, sig_a, align='c')
        if idx < 2:
            arrow(c, sx + 152, 802, steps_sig[idx + 1][2] - 152, 802, shue, sig_a, 2.8, 11)

    # 右侧卡片：三档 thinking_level 控制器
    card(c, 1405, 140, 445, 750, 1.0, AMBER)
    T(c, 'THINKING LEVEL', 1445, 192, 20, AMBER, 0.95, weight=600, mono=True)
    T(c, '三档思考深度调节', 1445, 240, 34, SNOW, 1.0, weight=600)
    T(c, 'generation_config.thinking_level', 1445, 282, 17, SILVER, 0.85, mono=True)

    # 计算当前拨杆位置：0=low, 1=medium, 2=high
    knob = 1.0
    if t >= t_lv:
        knob = lerp(1.0, 0.0, ease(seg(t, t_lv, t_lv + 0.35)))
    if t >= t_med:
        knob = lerp(knob, 1.0, ease(seg(t, t_med, t_med + 0.35)))
    if t >= t_high:
        knob = lerp(knob, 2.0, ease(seg(t, t_high, t_high + 0.45)))

    tiers = [
        ('high', '深度定理证明 · 复杂工程重构', 375, VIOLET),
        ('medium', '默认档位 · 兼顾推理深度与响应速度', 515, CYAN),
        ('low', '轻量快速响应 · 降低思考 token 开销', 655, BLUE),
    ]
    line(c, 1475, 375, 1475, 655, BORDER, 0.8, 4.0)
    ky = lerp(655, 375, knob / 2.0)
    glow(c, 1475, ky, 36, AMBER, 0.75)
    c.drawCircle(1475, ky, 12, P(AMBER, 1.0))
    c.drawCircle(1475, ky, 5, P(BG, 1.0))

    for idx_t, (t_name, t_desc, ty, thue) in enumerate(tiers):
        dist = abs((2 - idx_t) - knob)
        act = clamp(1.0 - dist * 0.7)
        c.drawCircle(1475, ty, 6, P(thue, 0.9))
        rrect(c, 1510, ty - 42, 305, 84, 12, mix(PANEL2, thue, 0.22 * act), 0.95, thue, 0.4 + 0.6 * act, 1.8)
        T(c, t_name, 1535, ty - 12, 24, thue if act > 0.6 else SNOW, 1.0, weight=700, mono=True)
        if t_name == 'medium':
            chip(c, '默认 Default', 1735, ty - 12, 14, CYAN, PANEL, 0.9, CYAN, 0.7, 1.0, padx=10, h=24)
        T(c, t_desc, 1535, ty + 20, 16, SILVER, 0.9)

    T(c, '* 思考产生的 thinking tokens 计入输出用量', 1435, 782, 16, DIM)
    T(c, '  建议设置 max_output_tokens ≥ 32,768', 1435, 810, 16, DIM, mono=True)


# =================================================================
# 场景 6：工具执行与物理实测标定（Verified Optical Calibration）
# =================================================================
def s_calibration(c, t, sc, cu):
    t_bad = cu.w(1, '五十二度') - 0.3
    t_fix = cu.w(2, '四十四度') - 0.35
    t_pass = cu.w(3, '五项单元测试') - 0.3

    morph = ease(seg(t, t_fix, t_fix + 1.35))
    ray_p = ease(seg(t, 0.25, 1.15))

    # 左侧：实时动态标定的光学实验腔
    draw_optical_chamber(c, 70, 140, 1060, 750, t, mode='morph', morph=morph, ray_prog=ray_p, show_intuition=0.0)

    # 右侧：实测数据与单元测试验收面板
    card(c, 1165, 140, 685, 750, 1.0, MINT if morph > 0.6 else ROSE)
    T(c, 'OPTICS_VERIFY.PY  ·  本地几何光学实测报告', 1205, 190, 20, CYAN, 0.95, weight=600, mono=True)
    status_txt = 'PASS · 双波长校准通过' if morph > 0.6 else 'FAIL · 出射面全反射锁死'
    status_col = MINT if morph > 0.6 else ROSE
    T(c, status_txt, 1205, 244, 38, status_col, 1.0, weight=700)

    # 柯西折射率实测值
    rrect(c, 1205, 288, 605, 108, 12, PANEL2, 0.95, BORDER, 0.8)
    T(c, '柯西色散实测折射率  n(λ) = A + B / λ²', 1230, 318, 18, SILVER)
    T(c, f"λ₁ = 488nm (青蓝): n = {OPT['indices']['488nm']:.6f}", 1230, 352, 20, CYAN, 1.0, mono=True)
    T(c, f"λ₂ = 458nm (靛紫): n = {OPT['indices']['458nm']:.6f}", 1230, 380, 20, VIOLET, 1.0, mono=True)

    # 标定前后参数动态对比
    cur_sin = lerp(OPT['bad_rays']['458nm']['sin_t'], OPT['good_rays']['458nm']['sin_t'], morph)
    rrect(c, 1205, 415, 605, 155, 12, PANEL2, 0.95, status_col, 0.75, 1.8)
    T(c, '458nm 出射角正弦  sin θt（临界阈值 = 1.000）', 1230, 446, 18, SILVER)
    T(c, f'{cur_sin:.4f}', 1230, 502, 54, status_col, 1.0, weight=700, mono=True)
    T(c, f"传感器落点分离间距: Δy = {OPT['separation_px']:.2f} px" if morph > 0.6 else 'sin θt > 1.000 · 无法折射出棱镜',
      1465, 502, 20, SNOW, 0.95, mono=True)

    # 进度条显示 sin_t 相对临界角 1.0 的位置
    bar_x, bar_y, bar_w = 1230, 544, 550
    line(c, bar_x, bar_y, bar_x + bar_w, bar_y, BORDER, 0.8, 6.0)
    crit_x = bar_x + bar_w * (1.0 / 1.25)
    line(c, crit_x, bar_y - 10, crit_x, bar_y + 10, ROSE, 1.0, 2.5)
    line(c, bar_x, bar_y, bar_x + bar_w * clamp(cur_sin / 1.25), bar_y, status_col, 0.95, 6.0)

    # 5 项单元测试状态列表
    tests_list = [
        'test_01  柯西正常色散率校验 (n_458 > n_488)',
        'test_02  斯涅尔折射光路可逆性校验',
        'test_03  未标定基线全反射故障捕获',
        'test_04  标定后双波长无遮挡聚焦检验',
        f"test_05  {OPT['grid_sweeps']} 组角度与波长网格扫描一致性",
    ]
    p_a = ease(seg(t, t_pass - 0.3, t_pass + 0.6))
    for idx, t_str in enumerate(tests_list):
        ty = 612 + idx * 46
        done = (idx < 3 and t >= t_bad) or (morph > 0.65) or (p_a > 0.3)
        ic_col = MINT if done else DIM
        if done:
            check(c, 1225, ty, 15, MINT, 1.0, 3.2)
        else:
            c.drawCircle(1225, ty, 5, P(DIM, 0.7))
        T(c, t_str, 1252, ty, 19, SNOW if done else SILVER, 0.95, mono=True)


# =================================================================
# 场景 7：评测坐标与能力边界（Official Benchmarks & Known Limits）
# =================================================================
BENCH_DATA = [
    ('Vibe Code Bench', '可视化与前端代码生成', 91.9, 90.3, 89.6),
    ('LVBench', '长视频多模态深度理解', 91.7, 83.7, 87.5),
    ('GraphWalks (256k–1M)', '百万上下文图搜索 F1', 84.2, 66.8, 71.8),
    ('DeepSWE v1.1', '软件工程自主智能体', 77.9, 74.2, 74.1),
]

LIMITS_DATA = [
    ('幻觉风险仍存', '基础模型仍可能生成不实细节，', '关键工程与科学结论必须配合工具实测'),
    ('高强度思考偶发延时', '在 high 思考档位或长程解码下，', '复杂请求耗时较长，接口建议设置长超时'),
    ('知识截止于 2026 年 3 月', '2026 年 3 月之后的动态事实，', '需接入 Google Search Grounding 检索核实'),
    ('输出模态为纯文本', '原生理解文本、图像、音频、视频与 PDF，', '但不直接输出生成图像或音频流'),
]


def s_benchmarks(c, t, sc, cu):
    t_b1 = cu.w(1, '九十一点九') - 0.4
    t_b2 = cu.w(2, '各有胜负') - 0.4
    t_lim = cu.w(3, '已知局限') - 0.35

    # 左侧：Google DeepMind 模型卡基准评测对比
    card(c, 70, 140, 1085, 750, 1.0, CYAN)
    T(c, 'GOOGLE DEEPMIND MODEL CARD  ·  官方基准对比', 108, 190, 20, CYAN, 0.95, weight=600, mono=True)
    T(c, '多模态、长窗口与软件工程表现突出，不同赛题各有胜负', 108, 236, 24, SNOW, 0.95)

    # 图例
    chip(c, 'Gemini 4 Argon', 755, 190, 15, CYAN, PANEL2, 0.95, CYAN, 0.85, 1.0, mono=True, padx=12, h=26)
    chip(c, 'Claude Opus 5.5', 918, 190, 15, AMBER, PANEL2, 0.95, AMBER, 0.7, 1.0, mono=True, padx=12, h=26)
    chip(c, 'GPT-6 Astra', 1066, 190, 15, SILVER, PANEL2, 0.95, BORDER, 0.8, 1.0, mono=True, padx=12, h=26)

    for idx, (b_name, b_desc, v_ar, v_op, v_as) in enumerate(BENCH_DATA):
        by = 305 + idx * 122
        bp = eout(seg(t, t_b1 + idx * 0.18, t_b1 + 0.95 + idx * 0.18))
        T(c, b_name, 108, by - 14, 22, SNOW, 1.0, weight=600, mono=True)
        T(c, b_desc, 108, by + 16, 17, SILVER, 0.9)

        bars = [(v_ar, CYAN, 26), (v_op, AMBER, 0), (v_as, DIM, -26)]
        for r_i, (val, bhue, _) in enumerate(bars):
            ry = by - 22 + r_i * 22
            bw = 540 * (val / 100.0) * bp
            rrect(c, 430, ry - 7, 540, 14, 4, PANEL2, 0.7)
            rrect(c, 430, ry - 7, max(6, bw), 14, 4, bhue, 0.95 if r_i == 0 else 0.72)
            T(c, f'{val:.1f}%', 442 + bw, ry, 16, SNOW if r_i == 0 else SILVER, bp, weight=700 if r_i == 0 else 500, mono=True)

    # 客观对照补充说明
    comp_a = ease(seg(t, t_b2, t_b2 + 0.6))
    rrect(c, 108, 792, 1005, 68, 12, PANEL2, 0.92 * comp_a, BORDER, 0.8 * comp_a)
    T(c, '客观对照：同一份官方模型卡中，FrontierSWE v2（GPT-6 Astra 65.5% vs Argon 55.0%）与 Terminal-Bench 4.0',
      130, 816, 17, SILVER, comp_a)
    T(c, '（Claude Opus 5.5 66.4% vs Argon 57.4%）由其他模型领先——评测分数取决于具体任务分布与测试环境。',
      130, 842, 17, SILVER, comp_a)

    # 右侧：模型卡明确披露的已知局限与能力边界
    lim_a = ease(seg(t, t_lim - 0.1, t_lim + 0.65))
    card(c, 1190, 140, 660, 750, 1.0, AMBER)
    T(c, 'KNOWN LIMITATIONS  ·  官方模型卡披露边界', 1230, 190, 20, AMBER, 0.95, weight=600, mono=True)
    T(c, '认清能力边界，才是工程落地的起点', 1230, 236, 26, SNOW, 0.95, weight=600)

    for idx, (l_title, l_d1, l_d2) in enumerate(LIMITS_DATA):
        ly = 325 + idx * 135
        la = 0.38 + 0.62 * ease(seg(t, t_lim + idx * 0.16, t_lim + 0.65 + idx * 0.16))
        rrect(c, 1230, ly - 44, 580, 110, 14, PANEL2, 0.95 * la, AMBER if lim_a > 0.2 else BORDER, 0.85 * la, 1.6)
        chip(c, f'0{idx + 1}', 1268, ly - 12, 16, AMBER, PANEL, 0.95, AMBER, 0.8, la, weight=700, mono=True, padx=10, h=28)
        T(c, l_title, 1308, ly - 12, 23, SNOW, la, weight=600)
        T(c, l_d1, 1255, ly + 22, 18, SILVER, la)
        T(c, l_d2, 1255, ly + 46, 18, SILVER, la)


# =================================================================
# 场景 8：多模态视觉自检闭环（Visual-Code Self-Inspection Loop）
# =================================================================
_THUMBS = {}


def scene_thumb(sc_id, local_t):
    k = (sc_id, local_t)
    if k not in _THUMBS:
        s = skia.Surface(360, 202)
        gc = s.getCanvas()
        gc.save()
        gc.scale(360.0 / W, 202.0 / H)
        background(gc, local_t)
        for sc in SCENES:
            if sc['id'] == sc_id:
                SCENE_FUNCS[sc_id](gc, local_t, sc, CUES[sc_id])
                break
        gc.restore()
        _THUMBS[k] = s.makeImageSnapshot()
    return _THUMBS[k]


def s_meta(c, t, sc, cu):
    t_read = cu.w(1, '读回视觉通道') - 0.35
    t_loop = cu.w(2, '闭环') - 0.35

    # 左上：实时滚动的本片 Skia 渲染源码窗口
    card(c, 70, 140, 940, 575, 1.0, BLUE)
    for k, dot_col in enumerate((ROSE, AMBER, MINT)):
        c.drawCircle(106 + k * 22, 176, 6.5, P(dot_col, 0.9))
    T(c, 'render.py  ·  本片几何光学与逐帧动画源码（实时截取）', 200, 176, 18, SILVER, 0.95, mono=True)
    line(c, 70, 204, 1010, 204, BORDER, 0.8, 1.4)

    c.save()
    c.clipRect(skia.Rect.MakeXYWH(85, 212, 910, 490))
    scroll = t * 2.8
    base_line = 210 + int(scroll)
    frac_y = scroll - int(scroll)
    for idx in range(20):
        ln_no = (base_line + idx) % max(1, len(SRC_LINES))
        code_txt = SRC_LINES[ln_no][:66]
        cy = 232 + (idx - frac_y) * 25
        T(c, f'{ln_no + 1:4d}', 95, cy, 16, DIM, 0.8, mono=True)
        hue = VIOLET if any(code_txt.lstrip().startswith(k) for k in ('def ', 'class ', 'for ', 'if ', 'elif ', 'return ')) else (
            CYAN if '=' in code_txt else (MINT if ('"' in code_txt or "'" in code_txt) else SNOW))
        T(c, code_txt, 158, cy, 16, hue, 0.92, mono=True)
    c.restore()

    # 右上：6 张本片真实渲染样张与多模态视觉扫描框
    card(c, 1040, 140, 810, 575, 1.0, CYAN)
    T(c, 'MULTIMODAL VISUAL QA  ·  样帧视觉读图自检', 1078, 182, 19, CYAN, 0.95, weight=600, mono=True)
    thumb_specs = [
        ('multimodal', 8.0, '01 五模态切分'),
        ('moe', 9.0, '02 稀疏 MoE 路由'),
        ('attention', 8.0, '03 三维注意力'),
        ('thinking', 11.0, '05 推理树与签名'),
        ('calibration', 12.0, '06 光路标定实测'),
        ('benchmarks', 10.0, '07 官方评测与边界'),
    ]
    scan_idx = int(max(0.0, t - t_read) * 1.1) % 6
    for idx, (sid, lt, label_txt) in enumerate(thumb_specs):
        col_i = idx % 2
        row_i = idx // 2
        tx_p = 1076 + col_i * 382
        ty_p = 216 + row_i * 160
        img = scene_thumb(sid, lt)
        c.save()
        c.translate(tx_p, ty_p)
        c.scale(356.0 / 360.0, 136.0 / 202.0)
        c.drawImage(img, 0, 0)
        c.restore()
        is_scan = (idx == scan_idx) and (t >= t_read - 0.2)
        rrect(c, tx_p, ty_p, 356, 136, 8, None, 0.0, MINT if is_scan else BORDER, 0.95 if is_scan else 0.7, 2.4 if is_scan else 1.4)
        rrect(c, tx_p + 8, ty_p + 102, 148, 26, 6, 0x050814, 0.82)
        T(c, label_txt, tx_p + 16, ty_p + 115, 14, SNOW, 0.95, weight=500)
        if is_scan:
            check(c, tx_p + 334, ty_p + 22, 14, MINT, 1.0, 3.0)

    # 底部：5 步工程闭环流水线
    steps_pipe = [
        ('01 编写光学与渲染代码', BLUE),
        ('02 运行斯涅尔单元测试', CYAN),
        ('03 渲染 1080p 关键帧样张', VIOLET),
        ('04 视觉通道读图自检排版', AMBER),
        ('05 八进程并行合成成片', MINT),
    ]
    for i, (p_txt, phue) in enumerate(steps_pipe):
        px = 235 + i * 362
        py = 805
        pa = ease(seg(t, 0.3 + i * 0.22, 0.85 + i * 0.22))
        glow(c, px, py, 65, phue, 0.22 * pa)
        chip(c, p_txt, px, py, 20, SNOW, PANEL2, 0.96, phue, 0.9, pa, weight=600, w=305, h=56, r=14)
        if i < 4:
            arrow(c, px + 158, py, px + 362 - 158, py, phue, 0.85 * pa, 2.6, 10)

    loop_a = ease(seg(t, t_loop, t_loop + 0.75))
    if loop_a > 0.004:
        b_pts = bez_pts((1321, 835), (1200, 902), (720, 902), (597, 835), loop_a, 32)
        poly(c, b_pts, MINT, 0.85 * loop_a, 2.8)
        T(c, '发现重叠或光路偏差 → 立即修改代码重跑（自检闭环）', 960, 886, 18, MINT, loop_a, weight=600, align='c')


# =================================================================
# 场景 9：片尾（穿透棱镜的，是经得起检验的计算）
# =================================================================
def s_outro(c, t, sc, cu):
    a = ease(seg(t, 0.1, 0.85))
    gemini_star(c, 960, 245, 56, t, a, CYAN, VIOLET)
    chip(c, '18 Ar  ·  Sparse MoE  ·  Native Multimodal', 960, 345, 19, CYAN, PANEL2, 0.92, CYAN, 0.7, a, weight=600, mono=True, padx=24)
    T(c, 'Google Gemini 4 Argon', 960, 435, 86, SNOW, a, weight=700, align='c')
    T(c, '每一帧均由代码与实测几何光学数据驱动渲染  ·  0 张外部素材图  ·  0 次视频模型调用', 960, 512, 24, SILVER, a, align='c')

    badges = [
        ('原生五模态输入', BLUE),
        ('稀疏混合专家 MoE', VIOLET),
        ('1,048,576 统一窗口 + 长程解码', CYAN),
        ('三档思考 + 思维签名 + 实测闭环', MINT),
    ]
    for i, (b_txt, bhue) in enumerate(badges):
        bx = 305 + i * 435
        ba = ease(seg(t, 0.45 + i * 0.12, 1.0 + i * 0.12))
        chip(c, b_txt, bx, 595, 20, SNOW, PANEL2, 0.95, bhue, 0.85, ba, weight=600, padx=22, h=46)

    # 官方资料来源表
    src_a = ease(seg(t, 0.9, 1.6))
    card(c, 250, 665, 1420, 175, src_a, BORDER, 16)
    for i, (s_name, s_url) in enumerate(SOURCES):
        sy = 708 + i * 44
        T(c, s_name, 300, sy, 19, CYAN, src_a, weight=600)
        T(c, s_url, 555, sy, 19, SILVER, src_a, mono=True)

    T(c, '片中稀疏路由与内部表征为通用原理示意；Argon 具体层数、专家总数与激活参数量未公开  ·  旁白：微软 Yunxi 语音合成',
      960, 878, 18, DIM, src_a, align='c')


SCENE_FUNCS = {
    'intro': s_intro,
    'multimodal': s_multimodal,
    'moe': s_moe,
    'attention': s_attention,
    'context': s_context,
    'thinking': s_thinking,
    'calibration': s_calibration,
    'benchmarks': s_benchmarks,
    'meta': s_meta,
    'outro': s_outro,
}


def render_frame(c, t):
    background(c, t)
    last = len(SCENES) - 1
    for i, sc in enumerate(SCENES):
        tt = t - sc['start']
        if 0.0 <= tt <= sc['dur']:
            a = 1.0
            if i > 0:
                a *= ease(seg(tt, 0.0, OVERLAP))
            if i < last:
                a *= 1.0 - ease(seg(tt, sc['dur'] - OVERLAP, sc['dur']))
            if a <= 0.004:
                continue
            with layer(c, a):
                SCENE_FUNCS[sc['id']](c, tt, sc, CUES[sc['id']])
    draw_hud(c, t)
    draw_subs(c, t)
    fade = seg(t, 0.0, 0.7) * (1.0 - seg(t, TOTAL - 1.3, TOTAL))
    if fade < 0.999:
        c.drawRect(skia.Rect.MakeWH(W, H), P(0x000000, 1.0 - fade))


def main():
    mode = sys.argv[1]
    if mode == 'still':
        s = skia.Surface(W, H)
        render_frame(s.getCanvas(), float(sys.argv[2]))
        s.makeImageSnapshot().save(sys.argv[3], skia.kPNG)
        return
    f0, f1, out = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    buf = np.zeros((H, W, 4), np.uint8)
    surf = skia.Surface(buf)
    canvas = surf.getCanvas()
    cmd = [
        'ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba',
        '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
        '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '18', '-threads', '2',
        '-g', str(FPS * 2), '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', out,
    ]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    raw_view = memoryview(buf).cast('B')
    for f in range(f0, f1):
        render_frame(canvas, f / FPS)
        enc.stdin.write(raw_view)
        if (f - f0) % 400 == 0:
            print(f'[{os.path.basename(out)}] {f - f0}/{f1 - f0}', file=sys.stderr, flush=True)
    enc.stdin.close()
    if enc.wait() != 0:
        sys.exit('ffmpeg chunk encode failed')


if __name__ == '__main__':
    main()
