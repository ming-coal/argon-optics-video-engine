#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一键搭建 Argon 风格视频工程。

把 assets/example 里的 worked example 全量复制到新工程（扁平结构，
与原工程一致），带上自带的 timeline.json / optics_report.json，
并替换片名与输出文件名。不覆盖已存在文件（除非 --force）。

用法：
    python3 scaffold.py <新工程目录> --slug ep001 --title "你的片名"
"""
import argparse
import json
import os
import shutil
import sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE_SRC = os.path.join(SKILL, 'assets', 'example')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dest', help='新工程目录（不存在则创建）')
    ap.add_argument('--slug', default='argon_new', help='输出文件名标识，如 ep001')
    ap.add_argument('--title', default='Gemini 4 Argon', help='封面主标题')
    ap.add_argument('--force', action='store_true', help='覆盖已存在文件')
    args = ap.parse_args()

    dest = os.path.abspath(args.dest)
    work = os.path.join(dest, 'work')
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.join(work, 'tts'), exist_ok=True)
    os.makedirs(os.path.join(work, 'stills'), exist_ok=True)

    copied = []
    for name in sorted(os.listdir(EXAMPLE_SRC)):
        src = os.path.join(EXAMPLE_SRC, name)
        if not os.path.isfile(src) or not name.endswith('.py'):
            continue
        dst = os.path.join(dest, name)
        if os.path.exists(dst) and not args.force:
            print(f'SKIP (exists) {dst}', file=sys.stderr)
            continue
        with open(src, encoding='utf-8') as f:
            text = f.read()
        if name == 'build.py':
            text = text.replace('Gemini_4_Argon_工作原理.mp4',
                                f'{args.slug}_工作原理.mp4')
        elif name == 'cover.py':
            text = text.replace('Google Gemini 4 Argon', args.title)
            text = text.replace('Gemini 4 Argon', args.title)
        with open(dst, 'w', encoding='utf-8') as f:
            f.write(text)
        copied.append(dst)

    src_work = os.path.join(EXAMPLE_SRC, 'work')
    for name in sorted(os.listdir(src_work)):
        src = os.path.join(src_work, name)
        dst = os.path.join(work, name)
        if not os.path.isfile(src):
            continue
        if os.path.exists(dst) and not args.force:
            print(f'SKIP (exists) {dst}', file=sys.stderr)
            continue
        shutil.copy2(src, dst)
        copied.append(dst)

    print(f'Scaffolded {len(copied)} files into {dest}')
    print('Title:', args.title)
    print('Output:', os.path.join(dest, f'{args.slug}_工作原理.mp4'))
    print('\nNext:')
    print('  1. Rewrite script.py::SCENES / SOURCES for this episode')
    print('  2. Replace each render.py::s_* graphic with THIS episode evidence')
    print('  3. If optics geometry changed: python3 optics_verify.py')
    print('  4. python3 tts.py (optional) → render.py still → build.py 8 → cover.py')


if __name__ == '__main__':
    main()
