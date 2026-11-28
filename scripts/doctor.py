#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Argon 环境自检：缺什么一目了然。

用法：
    python3 scripts/doctor.py
    python3 scripts/doctor.py --project /path/to/project
"""
import argparse
import importlib.util
import json
import os
import shutil
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_MODULES = ['skia', 'numpy', 'scipy', 'edge_tts']
BINARIES = ['ffmpeg', 'ffprobe']
FONTS = ['PingFang SC', 'Menlo', 'Hiragino Sans GB', 'Heiti SC',
         'Noto Sans CJK SC', 'Microsoft YaHei', 'DejaVu Sans Mono']


def module_status(name):
    try:
        return bool(importlib.util.find_spec(name))
    except (ImportError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', default=None, help='可选：检查工程里的 work/*.json')
    args = ap.parse_args()

    problems = []
    print('== Python 模块 ==')
    for m in CORE_MODULES:
        ok = module_status(m)
        note = '' if m != 'edge_tts' else '  （只出静帧可不装）'
        print(f'  {"OK  " if ok else "MISS"} {m}{note}')
        if not ok and m != 'edge_tts':
            problems.append(f'pip install {"skia-python" if m == "skia" else m}')
    if not module_status('edge_tts'):
        problems.append('pip install edge-tts（若要跑 tts.py）')

    print('== 外部二进制 ==')
    for b in BINARIES:
        ok = bool(shutil.which(b))
        print(f'  {"OK  " if ok else "MISS"} {b}: {shutil.which(b) or ""}')
        if not ok:
            problems.append(f'安装 {b} 并加入 PATH')

    print('== 字体（按 Skia 匹配，缺字会逐字回退） ==')
    try:
        import skia
        for fam in FONTS:
            tf = skia.Typeface(fam, skia.FontStyle(400, skia.FontStyle.kNormal_Width,
                                                   skia.FontStyle.kUpright_Slant))
            print(f'  {"OK  " if tf else "MISS"} {fam}')
    except ImportError:
        print('  SKIP 未装 skia，无法检查字体')

    if args.project:
        print('== 工程数据 ==')
        for rel in ('work/timeline.json', 'work/optics_report.json'):
            p = os.path.join(os.path.abspath(args.project), rel)
            try:
                with open(p, encoding='utf-8') as f:
                    json.load(f)
                ok = True
            except Exception as exc:
                ok = False
                print(f'       {exc}')
            print(f'  {"OK  " if ok else "MISS"} {rel}')
            if not ok:
                problems.append(f'缺少或损坏：{p}')

    if problems:
        print('\n待处理：')
        for p in dict.fromkeys(problems):
            print('  -', p)
        sys.exit(1)
    print('\n环境就绪。')


if __name__ == '__main__':
    main()
