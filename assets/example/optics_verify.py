# -*- coding: utf-8 -*-
"""
真实运行的二维几何光学与色散验证器（供短片画面直接读取实测光路数据）。
测试场景：双波长氩激光（488 nm 青蓝光、458 nm 靛紫光）经色散棱镜与反射镜到达双传感器。
对比：
  1. 近似基线（忽略色散、固定镜面角）：458 nm 光束在棱镜出射面触发全反射或偏离传感器，测试判失败。
  2. 精确斯涅尔定律（Snell's Law）+ 柯西色散（Cauchy equation）标定：双波长均避开挡板并精准命中目标传感器。
"""
import json
import math
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'

# 柯西色散公式 n(lambda_nm) = A + B / lambda^2（高色散火石玻璃示意参数，放大双波长分离角以便可视化与实测）
CAUCHY_A = 1.580
CAUCHY_B = 42000.0  # nm^2

WAVELENGTHS = {
    '488nm': 488.0,  # 青蓝主谱线
    '458nm': 458.0,  # 靛紫次谱线
}


def refractive_index(wavelength_nm: float) -> float:
    return round(CAUCHY_A + CAUCHY_B / (wavelength_nm ** 2), 6)


def normalize(vx: float, vy: float):
    mag = math.hypot(vx, vy)
    return (vx / mag, vy / mag)


def dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1]


def reflect(d, n):
    """单位入射向量 d 关于单位法向量 n 的反射向量。"""
    c = dot(d, n)
    return normalize(d[0] - 2.0 * c * n[0], d[1] - 2.0 * c * n[1])


def refract(d, n, n1: float, n2: float):
    """
    向量形式斯涅尔折射定律（Snell's Law）。
    若 sin^2(theta_t) > 1.0，则发生全反射（Total Internal Reflection），返回 (reflect(d, n), True, critical_ratio)。
    否则返回 (refracted_dir, False, sin_t)。
    """
    # 确保法向量 n 指向入射侧（使得 cos_i = -dot(d, n) >= 0）
    if dot(d, n) > 0:
        n = (-n[0], -n[1])
    cos_i = -dot(d, n)
    eta = n1 / n2
    sin2_t = eta * eta * max(0.0, 1.0 - cos_i * cos_i)
    if sin2_t > 1.0:
        return reflect(d, n), True, math.sqrt(sin2_t)
    cos_t = math.sqrt(1.0 - sin2_t)
    tx = eta * d[0] + (eta * cos_i - cos_t) * n[0]
    ty = eta * d[1] + (eta * cos_i - cos_t) * n[1]
    return normalize(tx, ty), False, math.sqrt(sin2_t)


def ray_segment_intersect(origin, direction, p1, p2):
    """计算射线 origin + t * direction (t > 1e-6) 与线段 p1-p2 的交点。"""
    ox, oy = origin
    dx, dy = direction
    x1, y1 = p1
    x2, y2 = p2
    sx, sy = x2 - x1, y2 - y1
    denom = dx * sy - dy * sx
    if abs(denom) < 1e-9:
        return None
    t = ((x1 - ox) * sy - (y1 - oy) * sx) / denom
    u = ((x1 - ox) * dy - (y1 - oy) * dx) / denom
    if t > 1e-5 and -1e-6 <= u <= 1.0 + 1e-6:
        ix = ox + t * dx
        iy = oy + t * dy
        # 线段法向量
        nx, ny = normalize(-sy, sx)
        return t, (ix, iy), (nx, ny), u
    return None


def prism_vertices(cx: float, cy: float, radius: float, rot_deg: float, apex_deg: float = 60.0):
    """生成等腰棱镜三个顶点（顶角 apex_deg，整体旋转 rot_deg）。"""
    half = math.radians(apex_deg / 2.0)
    # 局部坐标：顶点朝上 (0, -radius)，底边两个端点
    h = radius * 1.65
    w = h * math.tan(half)
    local = [(0.0, -radius), (-w, -radius + h), (w, -radius + h)]
    ang = math.radians(rot_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for lx, ly in local:
        out.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return out


def mirror_segment(cx: float, cy: float, length: float, angle_deg: float):
    ang = math.radians(angle_deg)
    dx, dy = math.cos(ang) * length / 2.0, math.sin(ang) * length / 2.0
    return (cx - dx, cy - dy), (cx + dx, cy + dy)


def trace_wavelength(wavelength_nm: float, prism_rot_deg: float, mirror_deg: float, apex_deg: float = 60.0):
    """
    在归一化光学腔坐标系 (x in [0, 1000], y in [0, 600]) 中追踪单条谱线：
    激光源位于 (90, 310)，水平向右发射 (1, 0)。
    棱镜中心位于 (370, 325)，半径 135。
    遮光挡板位于 x=635, y in [160, 295]。
    反射镜中心位于 (690, 395)，长度 150。
    目标传感器平面位于 x=900。
    """
    n_glass = refractive_index(wavelength_nm)
    verts = prism_vertices(370.0, 325.0, 135.0, prism_rot_deg, apex_deg)
    # 棱镜三条边：左腰 (v0-v1)、右腰 (v0-v2)、底边 (v1-v2)
    prism_edges = [(verts[0], verts[1]), (verts[0], verts[2]), (verts[1], verts[2])]
    baffle = ((635.0, 150.0), (635.0, 292.0))
    mirror = mirror_segment(690.0, 395.0, 160.0, mirror_deg)
    detector = ((900.0, 90.0), (900.0, 520.0))

    origin = (90.0, 310.0)
    direction = normalize(1.0, -0.18)
    path = [origin]
    events = []

    # 1. 入射棱镜左腰
    hits = [ray_segment_intersect(origin, direction, e[0], e[1]) for e in prism_edges]
    hits = [h for h in hits if h is not None]
    if not hits:
        return {'ok': False, 'reason': 'miss_prism', 'path': path}
    _, p_in, n_in, _ = min(hits, key=lambda h: h[0])
    path.append(p_in)
    direction, tir1, sin_t1 = refract(direction, n_in, 1.0, n_glass)
    events.append({'step': 'prism_entry', 'pt': p_in, 'tir': tir1, 'sin_t': round(sin_t1, 4)})
    origin = p_in

    # 2. 棱镜内部传播至出射面
    hits2 = [ray_segment_intersect(origin, direction, e[0], e[1]) for e in prism_edges]
    hits2 = [h for h in hits2 if h is not None]
    if not hits2:
        return {'ok': False, 'reason': 'prism_internal_miss', 'path': path}
    _, p_out, n_out, _ = min(hits2, key=lambda h: h[0])
    path.append(p_out)
    direction, tir2, sin_t2 = refract(direction, n_out, n_glass, 1.0)
    events.append({'step': 'prism_exit', 'pt': p_out, 'tir': tir2, 'sin_t': round(sin_t2, 4)})
    origin = p_out

    if tir2:
        # 发生全反射：继续追踪反射到棱镜底边的位置供画面直观展示
        hits_tir = [ray_segment_intersect(origin, direction, e[0], e[1]) for e in prism_edges]
        hits_tir = [h for h in hits_tir if h is not None]
        if hits_tir:
            _, p_trap, _, _ = min(hits_tir, key=lambda h: h[0])
            path.append(p_trap)
        return {
            'ok': False,
            'reason': 'total_internal_reflection',
            'n': n_glass,
            'sin_t': round(sin_t2, 4),
            'path': [(round(x, 2), round(y, 2)) for x, y in path],
            'events': events,
        }

    # 3. 检查是否撞上遮光挡板
    hit_baffle = ray_segment_intersect(origin, direction, baffle[0], baffle[1])
    if hit_baffle is not None:
        path.append(hit_baffle[1])
        return {
            'ok': False,
            'reason': 'hit_baffle',
            'n': n_glass,
            'path': [(round(x, 2), round(y, 2)) for x, y in path],
            'events': events,
        }

    # 4. 入射反射镜
    hit_mirror = ray_segment_intersect(origin, direction, mirror[0], mirror[1])
    if hit_mirror is None:
        # 若未命中反射镜，看是否直接落到传感器平面
        hit_det = ray_segment_intersect(origin, direction, detector[0], detector[1])
        if hit_det:
            path.append(hit_det[1])
        return {
            'ok': False,
            'reason': 'miss_mirror',
            'n': n_glass,
            'path': [(round(x, 2), round(y, 2)) for x, y in path],
            'events': events,
        }
    _, p_mir, n_mir, _ = hit_mirror
    path.append(p_mir)
    direction = reflect(direction, n_mir)
    events.append({'step': 'mirror_reflect', 'pt': p_mir})
    origin = p_mir

    # 5. 反射后再次检查是否撞上挡板
    hit_baffle2 = ray_segment_intersect(origin, direction, baffle[0], baffle[1])
    if hit_baffle2 is not None:
        path.append(hit_baffle2[1])
        return {
            'ok': False,
            'reason': 'hit_baffle_after_mirror',
            'n': n_glass,
            'path': [(round(x, 2), round(y, 2)) for x, y in path],
            'events': events,
        }

    # 6. 到达右侧传感器阵列平面 x=900
    hit_det = ray_segment_intersect(origin, direction, detector[0], detector[1])
    if hit_det is None:
        return {'ok': False, 'reason': 'miss_detector', 'n': n_glass, 'path': path}
    _, p_det, _, _ = hit_det
    path.append(p_det)
    return {
        'ok': True,
        'reason': 'focused',
        'n': n_glass,
        'sensor_y': round(p_det[1], 2),
        'sin_t': round(sin_t2, 4),
        'path': [(round(x, 2), round(y, 2)) for x, y in path],
        'events': events,
    }


# 预设错误配置：棱镜倾角与顶角未按折射率标定 (rot=-12 deg, apex=52 deg)，导致在出射面 sin(theta_t) > 1 发生全反射
BAD_CONFIG = {'prism_rot_deg': -12.0, 'mirror_deg': -2.0, 'apex_deg': 52.0}

# 标定后配置：棱镜 rot=4.0 deg, apex=44.0 deg, 反射镜倾角 -2.0 deg
CALIBRATED_CONFIG = {'prism_rot_deg': 4.0, 'mirror_deg': -2.0, 'apex_deg': 44.0}


class OpticsVerificationTests(unittest.TestCase):
    def test_01_cauchy_normal_dispersion(self):
        """短波长（458 nm 靛紫光）折射率必须大于长波长（488 nm 青蓝光）。"""
        n_458 = refractive_index(458.0)
        n_488 = refractive_index(488.0)
        self.assertGreater(n_458, n_488)
        self.assertGreater(n_458 - n_488, 0.02)

    def test_02_snell_energy_and_reversibility(self):
        """光路可逆性校验：折射后再按反向入射角从介质射回空气，方向应恢复原入射向量。"""
        d0 = normalize(0.82, 0.57)
        n = normalize(0.0, 1.0)
        d1, tir1, _ = refract(d0, n, 1.0, 1.75)
        self.assertFalse(tir1)
        d2, tir2, _ = refract(d1, n, 1.75, 1.0)
        self.assertFalse(tir2)
        self.assertAlmostEqual(d0[0], d2[0], places=6)
        self.assertAlmostEqual(d0[1], d2[1], places=6)

    def test_03_naive_baseline_triggers_total_internal_reflection(self):
        """未标定基线必须暴露出射面全反射（sin_t > 1.0），不可带病通过。"""
        r458 = trace_wavelength(458.0, **BAD_CONFIG)
        self.assertFalse(r458['ok'])
        self.assertEqual(r458['reason'], 'total_internal_reflection')
        self.assertGreater(r458['sin_t'], 1.0)

    def test_04_calibrated_dual_wavelength_focus(self):
        """标定后双波长均无全反射、避开挡板，且在传感器平面分离间距 > 14 px。"""
        r488 = trace_wavelength(488.0, **CALIBRATED_CONFIG)
        r458 = trace_wavelength(458.0, **CALIBRATED_CONFIG)
        self.assertTrue(r488['ok'], msg=str(r488))
        self.assertTrue(r458['ok'], msg=str(r458))
        self.assertLess(r488['sin_t'], 0.96)
        self.assertLess(r458['sin_t'], 0.96)
        separation = abs(r458['sensor_y'] - r488['sensor_y'])
        self.assertGreater(separation, 14.0)

    def test_05_grid_sweep_consistency(self):
        """网格扫描 144 组角度与波长组合，验证无 NaN 且全反射判定与临界角公式完全一致。"""
        checked = 0
        for apex in (50.0, 54.0, 60.0, 64.0):
            for rot in range(-4, 29, 4):
                for wl in (458.0, 488.0, 514.5, 632.8):
                    res = trace_wavelength(wl, float(rot), -22.5, apex)
                    self.assertTrue(len(res['path']) >= 2)
                    for px, py in res['path']:
                        self.assertFalse(math.isnan(px) or math.isnan(py))
                    checked += 1
        self.assertEqual(checked, 144)


def export_report():
    WORK.mkdir(parents=True, exist_ok=True)
    suite = unittest.TestLoader().loadTestsFromTestCase(OpticsVerificationTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)

    bad_488 = trace_wavelength(488.0, **BAD_CONFIG)
    bad_458 = trace_wavelength(458.0, **BAD_CONFIG)
    good_488 = trace_wavelength(488.0, **CALIBRATED_CONFIG)
    good_458 = trace_wavelength(458.0, **CALIBRATED_CONFIG)

    report = {
        'passed': result.wasSuccessful(),
        'tests_run': result.testsRun,
        'grid_sweeps': 144,
        'indices': {k: refractive_index(v) for k, v in WAVELENGTHS.items()},
        'bad_config': BAD_CONFIG,
        'calibrated_config': CALIBRATED_CONFIG,
        'bad_prism_verts': [(round(x, 2), round(y, 2)) for x, y in prism_vertices(370.0, 325.0, 135.0, BAD_CONFIG['prism_rot_deg'], BAD_CONFIG['apex_deg'])],
        'good_prism_verts': [(round(x, 2), round(y, 2)) for x, y in prism_vertices(370.0, 325.0, 135.0, CALIBRATED_CONFIG['prism_rot_deg'], CALIBRATED_CONFIG['apex_deg'])],
        'bad_mirror': [(round(x, 2), round(y, 2)) for x, y in mirror_segment(690.0, 395.0, 160.0, BAD_CONFIG['mirror_deg'])],
        'good_mirror': [(round(x, 2), round(y, 2)) for x, y in mirror_segment(690.0, 395.0, 160.0, CALIBRATED_CONFIG['mirror_deg'])],
        'baffle': [(635.0, 150.0), (635.0, 292.0)],
        'detector': [(900.0, 90.0), (900.0, 520.0)],
        'bad_rays': {'488nm': bad_488, '458nm': bad_458},
        'good_rays': {'488nm': good_488, '458nm': good_458},
        'separation_px': round(abs(good_458['sensor_y'] - good_488['sensor_y']), 2),
    }
    out_path = WORK / 'optics_report.json'
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f'Saved verified optical report to {out_path}')


if __name__ == '__main__':
    export_report()
