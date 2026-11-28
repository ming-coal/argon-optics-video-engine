# Argon 流水线与数据契约

## 执行顺序

```
script.py(SCENES/SOURCES)
   │
   ├─ tts.py ──► work/timeline.json（唯一时间线事实源；脚手架已自带一份）
   │                │
   │                ├─► render.py still / chunk
   │                └─► audio.py ──► work/mix.wav
   │
   ├─ optics_verify.py ──► work/optics_report.json（唯一光学事实源）
   │
   └─ build.py（8 路 render.py chunk → concat → mux）
   └─ cover.py（3:4 / 4:3 两版）
```

`render.py` import 期只读 JSON，不联网；`tts.py` 需要访问微软语音服务。

## 时间线字段

```json
{
  "fps": 60,
  "voice": "zh-CN-YunxiNeural",
  "overlap": 0.55,
  "scenes": [
    {"id": "intro", "step": "...", "tag": "...", "start": 0.45, "dur": 24.0,
     "lines": [{"text": "...", "wav": "work/tts/00.wav", "dur": 4.2,
                "start": 0.8, "words": [{"i": 0, "text": "你", "t": 0.0, "d": 0.18}]}]}
  ],
  "total": 325.754
}
```

注意与 `infographic-video-engine` 的区别：本引擎 **overlap = 0.55**，
镜头交叠由 `render_frame` 处理；不要拿另一套的 0.6 / `s6-timeline.json` 口径混用。

## 编码与混音

- 逐帧：`ffmpeg -f rawvideo -pix_fmt rgba -s 1920x1080 -r 60 -i -`，
  `-vf scale=out_color_matrix=bt709:out_range=tv,format=yuv420p`，
  `-c:v libx264 -preset fast -crf 18 -g 120`，bt709 三标记。
- 拼接：`ffmpeg -f concat -safe 0 -i chunks.txt -c copy video.mp4`。
- 合流：`ffmpeg -i video.mp4 -i mix.wav -c:v copy -af loudnorm=I=-16:TP=-1.5:LRA=11
  -ar 48000 -c:a aac -b:a 192k -shortest -movflags +faststart`。
- **loudnorm 只在 ffmpeg 侧做一次**；`audio.py` 不要再加总线响度归一。

## 常用命令

```bash
python3 tts.py                       # 重新配音，覆盖 work/timeline.json
python3 optics_verify.py             # 刷新 work/optics_report.json
python3 render.py still 12 /tmp/f.png
python3 render.py chunk 0 600 work/chunk_00.mp4
python3 audio.py                     # 生成 work/mix.wav（依赖 work/tts/*.wav）
python3 build.py 8                   # 完整出片
python3 cover.py                     # cover_3x4.png / cover_4x3.png
```
