"""每行起点抽查：页面歌词 JSON 里每行第一个词的起点 vs 实际演唱（人声起音）。

用法：/opt/Alphie/.venv/bin/python -I report_offsets.py <仓库根> <Baby 干声 vocal.wav>
- Baby：在干声上找起音（干声先按 lags.npy 的 62452 采样 = 1.301083 秒平移到成品时间轴）；
- Payphone：没有干声，在成品 mp3 上找起音（鼓也会出起音，所以只当参考，最终以人工看频谱为准）。
「最近起音 Δ」= 离这一行起点最近的起音 − 起点（秒，正数 = 实际唱得比歌词标的晚）；
「whisper Δ」= 最终起点 − whisper 原始起点（人工修过的行会大）。输出 markdown 表。
"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from refine_onsets import load, spec, onsets

root = Path(sys.argv[1]); vocal = sys.argv[2]
here = Path(__file__).resolve().parent
for slug, audio, skip, aligned in [('baby-cover', vocal, 1.301083, 'baby.aligned.json'),
                                   ('payphone-cover', str(root / 'rapstar' / 'payphone-cover.mp3'), 0.0, 'payphone.aligned.json')]:
    on, _ = onsets(spec(load(audio, skip)))
    d = json.load(open(root / 'rapstar' / 'data' / f'{slug}.lyrics.json'))
    al = json.load(open(here / aligned))
    print(f'\n### {slug}（起音来源：{"干声 vocal.wav" if slug == "baby-cover" else "成品 payphone-cover.mp3"}）\n')
    print('| 行 | 歌词 | 起点 s | 最近起音 Δ s | whisper 原始起点 s | 人工改动 s |')
    print('|---|---|---|---|---|---|')
    ds = []
    for i, (l, a) in enumerate(zip(d['lines'], al)):
        s = l['words'][0]['start']
        k = int(np.argmin(np.abs(on - s))); dt = float(on[k] - s); ds.append(abs(dt))
        w0 = a['words'][0]['start0']
        text = ' '.join(w['text'] for w in l['words'])
        print(f'| {i + 1} | {text} | {s:.2f} | {dt:+.3f} | {w0:.2f} | {s - w0:+.2f} |')
    ds = np.array(ds)
    print(f'\n行首与最近起音的偏差：中位数 {np.median(ds) * 1000:.0f} ms，最大 {ds.max() * 1000:.0f} ms，≤ 100 ms 的行 {int((ds <= 0.1).sum())}/{len(ds)}')
