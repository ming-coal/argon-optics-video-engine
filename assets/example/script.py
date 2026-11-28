# -*- coding: utf-8 -*-
"""
Gemini 4 Argon 工作原理与工作方式 —— 10 场景原创分镜脚本与词级锚点工具。
全程不包含任何客户端品牌字样。
"""

SCENES = [
    {
        'id': 'intro',
        'step': '00 引言 · 氩光之问',
        'tag': '物理光路实测案例',
        'lead': 0.75,
        'tail': 1.05,
        'lines': [
            '一束双波长氩离子激光射入棱镜。按直觉画图，它会顺利折射到右侧的传感器。',
            '但只要代入真实的斯涅尔折射定律，这束光就会在出射面触发全反射，被死死困在棱镜内部。',
            '这就是 Google Gemini 四 Argon 要面对的挑战：不仅看懂多模态图文，还要用稀疏混合专家与深度推理，算出真正走得通的物理光路。',
        ],
    },
    {
        'id': 'multimodal',
        'step': '01 原生多模态 · Multimodal',
        'tag': 'Google DeepMind 模型卡',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '第一步，是原生多模态输入。不同于只读文字的模型，Gemini 四 Argon 从底层就同时接收五类信息。',
            '无论是公式文本、光学图纸、实验音频、长视频，还是整份 PDF 手册，都会被切分成离散的 token。',
            '图像和视频帧切成视觉图块，音频切成频谱片段，与文字一起映射到同一个高维向量空间。',
        ],
    },
    {
        'id': 'moe',
        'step': '02 稀疏混合专家 · Sparse MoE',
        'tag': '官方架构 + 路由示意',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '进入网络后，它并不像传统稠密模型那样，让每一个词都激活全部参数。',
            '模型卡确认，Argon 采用大规模稀疏混合专家 Transformer 架构，在谷歌 TPU 集群上从头训练而成。',
            '每一层的门控路由会按当前 token 的特征，动态点亮少数专精的专家子网络：算折射率找物理专家，写脚本找代码专家。',
            '这样既拥有庞大的总知识容量，又把单次推理算力集中在刀刃上。不过具体层数与专家数量，官方并未公开。',
        ],
    },
    {
        'id': 'attention',
        'step': '03 跨模态注意力 · Cross-Attention',
        'tag': '通用原理 · 跨模态对齐',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '被激活的层与注意力机制配合，让不同模态的线索在同一次计算里互相印证。',
            '当模型读到“出射面全反射”这几个字，注意力会同时锁住图纸里的棱镜右边界、色散公式里的波长项，以及代码里的正弦判断。',
            '经过多层交替更新，零散的像素、符号和公式，逐渐汇聚成对三维几何与物理约束的统一表征。',
        ],
    },
    {
        'id': 'context',
        'step': '04 百万统一窗口 · 1M Long Decode',
        'tag': 'Gemini API 官方规格',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '在容量上，Gemini 四 Argon 提供一百零四万八千五百七十六个 token 的统一上下文窗口。',
            '输入与输出共享这片百万级池子：常规同步输出上限是六万五千五百三十六，开启长程解码后，单次任务可连续生成直达百万上限。',
            '对于超过四千零九十六个 token 的长提示词，系统还默认开启隐式缓存，命中的重复上下文可节省百分之九十五的输入开销。',
        ],
    },
    {
        'id': 'thinking',
        'step': '05 强化学习思考 · Thinking & Signatures',
        'tag': 'RL 后训练 + 思维签名',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '面对复杂工程与数学推导，Argon 在后训练阶段引入了针对多步推理与定理证明的强化学习。',
            '调用接口时，开发者可以在 low、默认的 medium 和 high 三档思考强度之间调节内部推演深度。',
            '以棱镜标定为例：内部思考会先排除小角度近似，再发现四百五十八纳米紫光折射率更高、更容易触碰临界角。',
            '而在多轮工具调用之间，独有的思维签名机制会跨轮次保留推理状态，避免每次调完工具就忘了前一步的推导脉络。',
        ],
    },
    {
        'id': 'calibration',
        'step': '06 工具验证与标定 · Verified Optics',
        'tag': '本片实测 · 斯涅尔定律校验',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '但内部思考仍然不等于物理验证。要把光路真正调通，必须让模型写出几何光学代码并实际运行。',
            '在未标定的基线测试里，棱镜顶角五十二度、倾角负十二度，出射角正弦达到一点一一，直接触发全反射断言失败。',
            '结合柯西色散公式重新求解后，将顶角标定为四十四度、倾角正四度，青蓝光与靛紫光双双避开挡板，经反射镜精准落入双传感器。',
            '五项单元测试与一百四十四组网格扫描全部通过。画面里的每一条折线，都来自这份真实跑通的实测数据。',
        ],
    },
    {
        'id': 'benchmarks',
        'step': '07 评测坐标与边界 · Benchmarks & Limits',
        'tag': 'DeepMind 官方评测卡',
        'lead': 0.80,
        'tail': 1.05,
        'lines': [
            '这种多模态理解与长程推理能力，也反映在谷歌 DeepMind 公布的基准评测中。',
            '在考察可视化代码生成的 Vibe Code Bench 上，Argon 取得百分之九十一点九；长视频理解 LVBench 达到百分之九十一点七。',
            '在百万窗口图搜索 GraphWalks 与软件工程 DeepSWE 上，它同样位居前列；不过在部分终端科学测试上，其他前沿模型各有胜负。',
            '模型卡也明确列出了已知局限：它仍可能产生幻觉，高强度思考偶发延时，知识截止于二零二六年三月，且不直接生成图像或音频。',
        ],
    },
    {
        'id': 'meta',
        'step': '08 视觉自检闭环 · Visual-Code Loop',
        'tag': '本片真实制作流水线',
        'lead': 0.80,
        'tail': 1.15,
        'lines': [
            '你现在看到的这部短片，正是用这套多模态工程闭环做出来的。',
            '模型先编写光路验证与 Skia 逐帧渲染代码，输出关键帧样张；再把渲染出的图片读回视觉通道，自查文字重叠与光路卡点。',
            '写代码、跑物理测试、渲染画面、视觉读图检查、合成双封面与整片，每一步都由可执行的程序与可核验的结果闭环驱动。',
        ],
    },
    {
        'id': 'outro',
        'step': '',
        'tag': 'Vibe 知识大赏',
        'lead': 0.75,
        'tail': 3.60,
        'lines': [
            '从原生多模态与稀疏混合专家，到思维签名与实测标定，这就是 Google Gemini 四 Argon 的工作原理与工作方式。',
            '真正可靠的智能，不只是画出一条看似通畅的线，而是让每一束光都经得起定律与代码的检验。',
        ],
    },
]

SOURCES = [
    ('Google DeepMind 模型卡', 'deepmind.google/models/model-cards/gemini-4-argon'),
    ('Gemini API 官方文档', 'ai.google.dev/gemini-api/docs/models/gemini-4-argon'),
    ('Google 官方发布博客', 'blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-argon'),
]


def norm_char(ch: str) -> str:
    return ch.casefold() if ch.isalnum() else ''


def word_time(line: dict, sub: str, nth: int = 0, after: bool = False) -> float:
    """
    在单句配音 line 中查找子串 sub 第 nth 次出现的位置，并映射回 edge-tts WordBoundary 时间戳（秒）。
    若 TTS 对数字/英文做了规范化，则按无标点字符比例回退。
    """
    txt = line['text']
    pos = -1
    for _ in range(nth + 1):
        pos = txt.find(sub, pos + 1)
        if pos < 0:
            break
    if pos < 0:
        return line['dur'] * 0.5
    target = pos + (len(sub) if after else 0)
    words = line.get('words', [])
    for w in words:
        w_start = w['i']
        w_end = w['i'] + len(w['text'])
        if w_start <= target <= w_end:
            frac = (target - w_start) / max(1, len(w['text']))
            return round(w['t'] + frac * w['d'], 3)
        if w_start > target:
            return round(w['t'], 3)
    return round(line['dur'] * (target / max(1, len(txt))), 3)
