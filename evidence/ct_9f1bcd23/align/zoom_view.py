"""频谱 + 起音（红点）+ 能量（绿线）+ 页面歌词 JSON 里每个词的起点（蓝线）：人工核对用。
用法：python -I zoom_view.py <本目录> <音频> <丢掉开头秒数> <歌词 json> <起 s> <止 s> <输出 png>"""
import sys, json
import numpy as np
sys.path.insert(0, sys.argv[1])
from refine_onsets import load, spec, onsets, SR, HOP, WIN
from PIL import Image, ImageDraw, ImageFont
audio, skip, data, t0, t1, out = sys.argv[2], float(sys.argv[3]), sys.argv[4], float(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
x = load(audio, skip); S = spec(x); on, e = onsets(S)
f = np.fft.rfftfreq(WIN, 1/SR); top = np.searchsorted(f, 5000)
L = np.log10(S[:, :top] + 1e-10); L = np.clip((L - np.percentile(L, 30)) / (np.percentile(L, 99.5) - np.percentile(L, 30)), 0, 1)
i0, i1 = int(t0*SR/HOP), int(t1*SR/HOP)
W, H = 1500, 380
img = Image.fromarray((255 - L[i0:i1].T[::-1]*255).astype(np.uint8)).convert('RGB').resize((W, 260))
c = Image.new('RGB', (W, H), 'white'); c.paste(img, (0, 40)); d = ImageDraw.Draw(c)
font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 14)
px = lambda t: int((t-t0)/(t1-t0)*W)
# energy curve
ee = e[i0:i1]; ee = (ee-ee.min())/(ee.max()-ee.min()+1e-9)
pts = [(int(k/len(ee)*W), 370-int(v*60)) for k, v in enumerate(ee)]; d.line(pts, fill=(0,150,0), width=2)
step = 0.1 if t1 - t0 <= 3 else 0.5
t = np.ceil(t0 / step) * step
while t < t1:
    d.line([(px(t), 300), (px(t), 306)], fill='black'); d.text((px(t)+2, 306), f'{t:.1f}', fill='black', font=font); t += step
for o in on:
    if t0 <= o < t1: d.ellipse([px(o)-4, 296, px(o)+4, 304], fill='red')
words = [w for l in json.load(open(data))['lines'] for w in l['words']]
for j, w in enumerate(words):
    if t0 <= w['start'] < t1:
        d.line([(px(w['start']), 40), (px(w['start']), 300)], fill=(0,90,255), width=2); d.text((px(w['start'])+3, 4+(j%2)*17), w['text'], fill=(0,60,200), font=font)
c.save(out)
