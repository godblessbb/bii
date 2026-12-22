"""生成小熊页的分享卡片 rapstar/xiaoxiong-sayyes-card.png（1200×630），仿现有 baby / payphone 卡片：
模糊的「飽」底图 + 圆形「飽」+ RAPSTAR · 04BOT / 歌名 / 04bot · Personal Mix + 右下角播放圆点。

用法：/opt/Alphie/.venv/bin/python -I make_card.py <仓库根>
"""
import base64, io, sys
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]).resolve()
rap = root / 'rapstar'
bao = Image.open(rap / 'bao.png').convert('RGB')
W = bao.width
m = int(W * 0.1)
buf = io.BytesIO(); bao.crop((m, m, W - m, W - m)).resize((600, 600), Image.LANCZOS).save(buf, 'PNG')
src = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
html = f'''<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1200px;height:630px;overflow:hidden;position:relative;font-family:"Noto Sans CJK SC","Noto Sans",sans-serif;color:#fff;background:#4a4560}}
.bg{{position:absolute;inset:-80px;background:url({src}) center/1500px no-repeat;filter:blur(30px)}}
.tint{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(78,78,118,.82) 0%,rgba(92,74,104,.80) 60%,rgba(118,88,118,.82) 100%)}}
.disc{{position:absolute;left:90px;top:175px;width:280px;height:280px;border-radius:50%;background:url({src}) center/cover;box-shadow:0 18px 50px rgba(0,0,0,.25)}}
.txt{{position:absolute;left:430px;top:150px;right:60px}}
.k{{font-size:28px;letter-spacing:1px;opacity:.92}}
.t{{font-size:60px;font-weight:700;line-height:1.2;margin-top:12px;letter-spacing:1px;white-space:nowrap}}
.s{{font-size:30px;opacity:.88;margin-top:14px}}
.play{{position:absolute;right:78px;bottom:58px;width:58px;height:58px;border-radius:50%;background:#6366f1;display:flex;align-items:center;justify-content:center}}
</style></head><body><div class="bg"></div><div class="tint"></div><div class="disc"></div>
<div class="txt"><div class="k">RAPSTAR &nbsp;·&nbsp; 04BOT</div><div class="t">夜曲 × 玫瑰花的葬礼<br>× 短发女孩</div><div class="s">04bot &nbsp;·&nbsp; Personal Mix</div></div>
<div class="play"><svg width="26" height="26" viewBox="0 0 24 24" fill="#fff"><path d="M8 5v14l11-7z"/></svg></div>
</body></html>'''
with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={'width': 1200, 'height': 630})
    pg.set_content(html); pg.wait_for_timeout(300)
    png = pg.screenshot()
    br.close()
card = Image.open(io.BytesIO(png)).convert('RGB').quantize(colors=256, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG).convert('RGB')
out = rap / 'yequ-remix-card.png'
card.save(out, 'PNG', optimize=True)
print(out.name, card.size, out.stat().st_size)
