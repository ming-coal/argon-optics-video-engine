# -*- coding: utf-8 -*-
"""
使用微软 Yunxi（zh-CN-YunxiNeural）合成旁白，提取 WordBoundary 词级时间戳，
输出相对路径时间线 work/timeline.json。
"""
import asyncio
import json
import subprocess
import wave
from pathlib import Path

import edge_tts
from script import SCENES

HERE = Path(__file__).resolve().parent
WORK = HERE / 'work'
VOICE = 'zh-CN-YunxiNeural'
RATE = '+6%'
FPS = 60
GAP = 0.30
OVERLAP = 0.55


async def synth_one(idx: int, text: str, sem: asyncio.Semaphore) -> dict:
    tts_dir = WORK / 'tts'
    mp3 = tts_dir / f'{idx:02d}.mp3'
    wav = tts_dir / f'{idx:02d}.wav'
    meta = tts_dir / f'{idx:02d}.json'

    if meta.is_file() and wav.is_file():
        cached = json.loads(meta.read_text(encoding='utf-8'))
        if cached.get('text') == text and cached.get('voice') == VOICE and cached.get('rate') == RATE:
            return cached

    async with sem:
        words_raw = []
        for attempt in range(3):
            words_raw.clear()
            try:
                comm = edge_tts.Communicate(text, VOICE, rate=RATE, boundary='WordBoundary')
                with mp3.open('wb') as f:
                    async for ev in comm.stream():
                        if ev['type'] == 'audio':
                            f.write(ev['data'])
                        elif ev['type'] == 'WordBoundary':
                            words_raw.append((ev['offset'] / 1e7, ev['duration'] / 1e7, ev['text']))
                if mp3.stat().st_size > 0 and words_raw:
                    break
            except Exception as exc:
                if attempt == 2:
                    raise
                print(f'retry tts {idx:02d}: {exc}', flush=True)
                await asyncio.sleep(1.2 * (attempt + 1))

        await asyncio.to_thread(
            subprocess.run,
            ['ffmpeg', '-y', '-v', 'error', '-i', str(mp3), '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', str(wav)],
            check=True,
        )
        with wave.open(str(wav), 'rb') as wf:
            dur = round(wf.getnframes() / wf.getframerate(), 3)

        words = []
        pos = 0
        for t, d, w in words_raw:
            found = text.find(w, pos)
            if found < 0:
                continue
            words.append({'i': found, 'text': w, 't': round(t, 3), 'd': round(d, 3)})
            pos = found + len(w)

        info = {
            'text': text,
            'voice': VOICE,
            'rate': RATE,
            'wav': f'work/tts/{idx:02d}.wav',
            'dur': dur,
            'words': words,
        }
        meta.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'clip {idx:02d} ({dur:5.2f}s): {text[:26]}...', flush=True)
        return info


async def main():
    (WORK / 'tts').mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(3)
    all_texts = [line for sc in SCENES for line in sc['lines']]
    clips = await asyncio.gather(*(synth_one(i, txt, sem) for i, txt in enumerate(all_texts)))

    timeline = {'fps': FPS, 'voice': VOICE, 'overlap': OVERLAP, 'scenes': []}
    cursor = 0.45
    clip_idx = 0
    for sc in SCENES:
        local = sc.get('lead', 0.80)
        lines_out = []
        for _ in sc['lines']:
            c = dict(clips[clip_idx])
            c['start'] = round(local, 3)
            lines_out.append(c)
            local += c['dur'] + GAP
            clip_idx += 1
        dur = round(local - GAP + sc.get('tail', 1.05), 3)
        timeline['scenes'].append({
            'id': sc['id'],
            'step': sc['step'],
            'tag': sc['tag'],
            'start': round(cursor, 3),
            'dur': dur,
            'lines': lines_out,
        })
        print(f"{sc['id']:12s} start={cursor:6.2f}s  dur={dur:5.2f}s", flush=True)
        cursor += dur - OVERLAP

    last = timeline['scenes'][-1]
    timeline['total'] = round(last['start'] + last['dur'], 3)
    (WORK / 'timeline.json').write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"Total duration: {timeline['total']:.2f}s ({timeline['total']/60:.2f} min)", flush=True)


if __name__ == '__main__':
    asyncio.run(main())
