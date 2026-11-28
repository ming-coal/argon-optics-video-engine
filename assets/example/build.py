# -*- coding: utf-8 -*-
"""
并行分段渲染 1080p60 视频并混流音轨，输出 Gemini_4_Argon_工作原理.mp4。
"""
import json
import math
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'
OUT_MP4 = HERE / 'Gemini_4_Argon_工作原理.mp4'


def main():
    n_jobs = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    t0 = time.time()
    tl = json.loads((WORK / 'timeline.json').read_text(encoding='utf-8'))
    total_frames = int(math.ceil(tl['total'] * tl['fps']))

    audio_proc = subprocess.Popen([sys.executable, str(HERE / 'audio.py')], cwd=HERE)

    chunks = []
    procs = []
    for i in range(n_jobs):
        f0 = (total_frames * i) // n_jobs
        f1 = (total_frames * (i + 1)) // n_jobs
        part = WORK / f'chunk_{i:02d}.mp4'
        chunks.append(part)
        procs.append(subprocess.Popen([sys.executable, str(HERE / 'render.py'), 'chunk', str(f0), str(f1), str(part)], cwd=HERE))

    for p in procs:
        if p.wait() != 0:
            sys.exit('chunk render failed')
    if audio_proc.wait() != 0:
        sys.exit('audio synthesis failed')

    print(f'Rendered {total_frames} frames in {time.time() - t0:.1f}s', flush=True)

    concat_txt = WORK / 'chunks.txt'
    concat_txt.write_text(''.join(f"file '{c.name}'\n" for c in chunks), encoding='utf-8')
    video_mp4 = WORK / 'video.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(concat_txt), '-c', 'copy', str(video_mp4)], check=True)

    tmp_out = WORK / 'final_tmp.mp4'
    subprocess.run([
        'ffmpeg', '-y', '-v', 'error',
        '-i', str(video_mp4), '-i', str(WORK / 'mix.wav'),
        '-map', '0:v:0', '-map', '1:a:0',
        '-c:v', 'copy',
        '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
        '-ar', '48000', '-c:a', 'aac', '-b:a', '192k',
        '-shortest', '-movflags', '+faststart',
        str(tmp_out),
    ], check=True)
    tmp_out.replace(OUT_MP4)
    for c in chunks:
        c.unlink(missing_ok=True)
    print(f'Output {OUT_MP4} in {time.time() - t0:.1f}s', flush=True)


if __name__ == '__main__':
    main()
