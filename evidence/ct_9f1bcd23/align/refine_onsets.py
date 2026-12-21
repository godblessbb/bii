"""对齐结果的人工核对辅助：算人声起音（onset），把每个词的起点吸到附近的起音上，并画频谱 + 词边界图给人看。

用法：/opt/Alphie/.venv/bin/python -I refine_onsets.py <音频> <对齐.json> <输出.json> <图目录> [--skip 秒] [--snap 秒]
  --skip：音频开头丢掉多少秒（Baby 干声 → 成品时间轴 = 丢掉 lags[1]/48000 秒）
  --snap：吸附窗口（默认 0.09 秒；whisper 起点前后这么近有起音才吸过去，没有就保留原值）
输出 json 每词多 start0（吸附前）、onset_dt（最终起点到最近起音的距离，正数 = 起音在后）。
"""
import json, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SR, HOP, WIN = 16000, 80, 1024  # 5 ms 一帧

def load(path, skip):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(skip), '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(np.float64)

def spec(x):
    w = np.hanning(WIN)
    n = 1 + (len(x) - WIN) // HOP
    fr = np.stack([x[i * HOP:i * HOP + WIN] * w for i in range(n)])
    return np.abs(np.fft.rfft(fr, axis=1)) ** 2

def onsets(S):
    f = np.fft.rfftfreq(WIN, 1 / SR)
    band = (f >= 250) & (f <= 5000)
    e = np.log10(S[:, band].sum(1) + 1e-9)
    d = np.maximum(0, e[3:] - e[:-3])  # 15 ms 的抬升
    d = np.convolve(d, np.ones(3) / 3, 'same')
    thr = np.median(d) + 1.5 * d.std()
    pk = [i for i in range(2, len(d) - 2) if d[i] >= thr and d[i] == d[i - 4:i + 5].max()]
    return np.array([(i + 1.5) * HOP / SR + WIN / 2 / SR for i in pk]), e

def main():
    a = sys.argv
    audio, src, out, figdir = a[1:5]
    skip = float(a[a.index('--skip') + 1]) if '--skip' in a else 0.0
    snap = float(a[a.index('--snap') + 1]) if '--snap' in a else 0.09
    x = load(audio, skip)
    S = spec(x)
    on, e = onsets(S)
    lines = json.load(open(src))
    words = [w for l in lines for w in l['words']]
    for w in words:
        w['start0'] = w['start']
        d = on - w['start']
        k = int(np.argmin(np.abs(d)))
        if abs(d[k]) <= snap:
            w['start'] = round(float(on[k]), 3)
    for i, w in enumerate(words):  # 终点：不超过下一个词的起点，至少 60 ms
        nxt = words[i + 1]['start'] if i + 1 < len(words) else w['end']
        w['end'] = round(max(w['start'] + 0.06, min(w['end'], nxt)), 3)
        k = int(np.argmin(np.abs(on - w['start'])))
        w['onset_dt'] = round(float(on[k] - w['start']), 3)
    json.dump(lines, open(out, 'w'), ensure_ascii=False, indent=1)
    # 图：每 6 秒一张，频谱（0–5 kHz，灰度）+ 起音（底部红点）+ 词起点（蓝线 + 词）
    dur = len(x) / SR
    f = np.fft.rfftfreq(WIN, 1 / SR)
    top = np.searchsorted(f, 5000)
    L = np.log10(S[:, :top] + 1e-10)
    L = np.clip((L - np.percentile(L, 30)) / (np.percentile(L, 99.5) - np.percentile(L, 30)), 0, 1)
    try:
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 13)
    except OSError:
        font = ImageFont.load_default()
    t0 = 0.0
    n = 0
    while t0 < dur:
        t1 = min(dur, t0 + 6)
        i0, i1 = int(t0 * SR / HOP), int(t1 * SR / HOP)
        img = Image.fromarray((255 - L[i0:i1].T[::-1] * 255).astype(np.uint8)).convert('RGB').resize((1500, 260))
        W, H = 1500, 340
        canvas = Image.new('RGB', (W, H), 'white')
        canvas.paste(img, (0, 40))
        dr = ImageDraw.Draw(canvas)
        px = lambda t: int((t - t0) / (t1 - t0) * W)
        for s in range(int(t0), int(t1) + 1):
            dr.line([(px(s), 300), (px(s), 310)], fill='black'); dr.text((px(s) + 2, 312), f'{s}s', fill='black', font=font)
        for o in on:
            if t0 <= o < t1: dr.ellipse([px(o) - 3, 292, px(o) + 3, 298], fill='red')
        for j, w in enumerate(words):
            if t0 <= w['start'] < t1:
                xx = px(w['start'])
                dr.line([(xx, 40), (xx, 300)], fill=(0, 90, 255), width=2)
                dr.text((xx + 2, 4 + (j % 2) * 16), w['text'], fill=(0, 60, 200), font=font)
        canvas.save(f'{figdir}/{n:02d}_{t0:04.1f}s.png')
        n += 1
        t0 += 6
    for l in lines:
        ws = l['words']
        print(f"{ws[0]['start']:6.2f} (asr {ws[0]['start0']:6.2f}, onset_dt {ws[0]['onset_dt']:+.3f})  {l['line']}")

if __name__ == '__main__':
    main()
