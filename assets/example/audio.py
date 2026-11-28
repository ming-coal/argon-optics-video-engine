# -*- coding: utf-8 -*-
"""
合成 Argon 光谱氛围配乐与光学音效，混入微软 Yunxi 旁白，输出 work/mix.wav（48 kHz 立体声）。
"""
import json
from pathlib import Path
import wave

import numpy as np
from scipy.signal import butter, sosfilt, oaconvolve
from script import word_time

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'
TL = json.loads((WORK / 'timeline.json').read_text(encoding='utf-8'))
SR = 48000
N = int((TL['total'] + 1.0) * SR)
SC = {s['id']: s for s in TL['scenes']}
_ORDER = [s['id'] for s in TL['scenes']]


def S(name, pos):
    """按 id 取场景；id 被改写或镜头被裁剪时按位置兜底，避免 KeyError 中断整条音频链。"""
    if name in SC:
        return SC[name]
    if pos < len(_ORDER):
        return SC[_ORDER[pos]]
    raise KeyError(f'缺少场景 {name!r}，位置 {pos} 也越界（共 {len(_ORDER)} 镜）')


def line_with(sc, kw):
    """按关键词取场景内的一句文案；找不到时退回最后一句。"""
    for l in sc['lines']:
        if kw in l['text']:
            return l
    return sc['lines'][-1]
rng = np.random.default_rng(18)  # 18 Ar


def hz(m):
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def lp(x, f, o=2):
    return sosfilt(butter(o, f, 'low', fs=SR, output='sos'), x, axis=-1)


def hp(x, f, o=2):
    return sosfilt(butter(o, f, 'high', fs=SR, output='sos'), x, axis=-1)


def add(buf, sig, t):
    i = int(round(t * SR))
    if i >= buf.shape[-1] or i + sig.shape[-1] <= 0:
        return
    if i < 0:
        sig = sig[..., -i:]
        i = 0
    j = min(buf.shape[-1], i + sig.shape[-1])
    buf[..., i:j] += sig[..., :j - i]


# ---------- 配乐：D 小调 / F Lydian 晶体光谱铺底（84 BPM） ----------
BPM = 84
BEAT = 60.0 / BPM
BAR = 4.0 * BEAT
# Dm9 -> Bbmaj7(#11) -> Fmaj9 -> C6/9
CHORDS = [
    [38, 50, 53, 57, 60, 64],
    [34, 46, 53, 57, 60, 64],
    [41, 53, 57, 60, 64, 67],
    [36, 48, 52, 57, 60, 62],
]
SEGLEN = 2.0 * BAR
music = np.zeros((2, N), dtype=np.float64)
nseg = int(N / SR / SEGLEN) + 2
XF = 0.85

for k in range(nseg):
    t0 = k * SEGLEN - XF / 2.0
    L = SEGLEN + XF
    n = int(L * SR)
    tt = np.arange(n) / SR
    env = np.minimum(1.0, np.minimum(tt / XF, (L - tt) / XF))
    env = env * env * (3.0 - 2.0 * env)
    ch = CHORDS[k % len(CHORDS)]
    seg_buf = np.zeros((2, n), dtype=np.float64)
    for m in ch[1:]:
        f = hz(m)
        for side, det in ((0, -0.0020), (1, 0.0020)):
            ph = rng.uniform(0, 2 * np.pi)
            w = (np.sin(2 * np.pi * f * (1 + det) * tt + ph)
                 + 0.24 * np.sin(4 * np.pi * f * tt + ph)
                 + 0.09 * np.sin(6 * np.pi * f * tt + ph))
            seg_buf[side] += w * (1.0 + 0.16 * np.sin(2 * np.pi * 0.21 * tt + ph))
    seg_buf *= 0.021
    bass = 0.085 * np.sin(2 * np.pi * hz(ch[0]) * tt) * (1.0 - np.exp(-tt * 3.5))
    seg_buf += bass
    add(music, seg_buf * env, max(0.0, t0))

music = lp(music, 2800)

# 晶体琶音（模拟棱镜分光闪烁）
arp = np.zeros((2, N), dtype=np.float64)
step = BEAT / 2.0
pattern = [2, 4, 5, 3, 5, 4]
for i in range(int(N / SR / step)):
    t = i * step
    if t < 6.0 or rng.random() < 0.32:
        continue
    ch = CHORDS[int(t / SEGLEN) % len(CHORDS)]
    m = ch[pattern[i % len(pattern)]] + 12
    n = int(1.1 * SR)
    tt = np.arange(n) / SR
    note = (np.sin(2 * np.pi * hz(m) * tt) + 0.28 * np.sin(4 * np.pi * hz(m) * tt)) * np.exp(-tt * 4.8) * (1.0 - np.exp(-tt * 450))
    pan = 0.5 + 0.38 * np.sin(i * 0.85)
    add(arp, np.vstack([note * (1.0 - pan), note * pan]) * 0.048, t)

# 轻柔脉冲低鼓与高频微粒
perc = np.zeros((2, N), dtype=np.float64)
k_n = int(0.32 * SR)
kt = np.arange(k_n) / SR
kick = np.sin(2 * np.pi * (46 * kt + 58 * (1 - np.exp(-kt * 32)) / 32)) * np.exp(-kt * 9.5) * 0.28
hat = hp(rng.normal(0, 1, int(0.05 * SR)), 7200) * np.exp(-np.arange(int(0.05 * SR)) / SR * 75) * 0.042
k_start, k_end = S('multimodal', 1)['start'], S('outro', -1)['start']
for i in range(int(N / SR / BEAT)):
    t = i * BEAT
    if k_start <= t < k_end and i % 4 in (0, 2):
        add(perc, np.vstack([kick, kick]), t)
    if S('moe', 2)['start'] <= t < k_end:
        add(perc, np.vstack([hat * 0.7, hat]) if i % 2 else np.vstack([hat, hat * 0.7]), t + BEAT / 2.0)

# 立体声卷积混响
ir_n = int(2.2 * SR)
irt = np.arange(ir_n) / SR
ir = np.vstack([lp(rng.normal(0, 1, ir_n), 5200) * np.exp(-irt * 2.7) for _ in range(2)])
ir /= np.abs(ir).sum(axis=1, keepdims=True) / 5.8
dry = music + arp
wet = np.vstack([oaconvolve(dry[i], ir[i])[:N] for i in range(2)])
music = dry + 0.34 * wet + perc

ts = np.arange(N) / SR
outro_t = S('outro', -1)['start']
shape = np.clip(ts / 3.5, 0.0, 1.0) * np.clip((TL['total'] - ts) / 3.2, 0.0, 1.0)
music *= shape

# ---------- 旁白（Yunxi 48kHz 归一与闪避） ----------
voice = np.zeros(N, dtype=np.float64)
speech = []
for s in TL['scenes']:
    for l in s['lines']:
        wav_path = HERE / l['wav']
        with wave.open(str(wav_path), 'rb') as wf:
            x = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float64) / 32768.0
        t = s['start'] + l['start']
        add(voice, x, t)
        speech.append((t, t + len(x) / SR))

voice = hp(voice, 90)
voice *= (10.0 ** (-19.0 / 20.0)) / np.sqrt(np.mean(voice[np.abs(voice) > 1e-4] ** 2))

duck = np.ones(N, dtype=np.float64)
for a, b in speech:
    duck[max(0, int((a - 0.08) * SR)):min(N, int((b + 0.06) * SR))] = 0.46
duck = np.convolve(duck, np.ones(int(0.24 * SR)) / int(0.24 * SR), mode='same')

# ---------- 光学与转场音效 ----------
sfx = np.zeros((2, N), dtype=np.float64)


def whoosh(d=0.95):
    n = int(d * SR)
    tt = np.arange(n) / SR
    x = rng.normal(0, 1, n)
    out = np.zeros(n)
    for k in range(8):
        a, b = k * n // 8, (k + 1) * n // 8
        fc = 420 + 1900 * (k + 0.5) / 8.0
        out[a:b] = lp(x, fc)[a:b]
    env = np.exp(-((tt - d * 0.52) / (d * 0.21)) ** 2)
    return out * env * 0.062


def chime(freqs, d=0.45, amp=0.045):
    n = int(d * SR)
    tt = np.arange(n) / SR
    sig = sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * (6.5 + idx * 1.5)) for idx, f in enumerate(freqs))
    sig *= (1.0 - np.exp(-tt * 600)) * (amp / max(1, len(freqs)))
    return np.vstack([sig, sig])


for s in TL['scenes'][1:]:
    w = whoosh()
    add(sfx, np.vstack([w, w[::-1] * 0.6 + w * 0.4]), s['start'] - 0.45)

# 全反射告警音效与标定通过双音和弦
_intro = S('intro', 0)
_ln = line_with(_intro, '全反射')
t_tir = _intro['start'] + _ln['start'] + word_time(_ln, '全反射')
add(sfx, chime([311.1, 293.7], d=0.55, amp=0.055), t_tir)

_cal = S('calibration', 6)
_ln2 = line_with(_cal, '四十四度')
t_cal = _cal['start'] + _ln2['start'] + word_time(_ln2, '四十四度')
add(sfx, chime([587.3, 880.0, 1174.7], d=0.75, amp=0.055), t_cal)

add(sfx, chime([587.3, 739.9, 880.0, 1318.5], d=2.8, amp=0.05), outro_t + 0.35)

mix_bus = voice[None, :] * 1.0 + music * duck[None, :] * 0.50 + sfx * 0.80
mix_bus /= max(1e-9, np.abs(mix_bus).max()) / 0.89

out_wav = WORK / 'mix.wav'
with wave.open(str(out_wav), 'wb') as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SR)
    wf.writeframes((mix_bus.T * 32767.0).astype(np.int16).tobytes())

v_rms = np.sqrt(np.mean(voice[np.abs(voice) > 1e-4] ** 2))
m_rms = np.sqrt(np.mean((music * duck[None, :]) ** 2))
print(f'wrote {out_wav.name}  voice rms {20 * np.log10(v_rms):.1f} dB  music rms {20 * np.log10(m_rms):.1f} dB')
