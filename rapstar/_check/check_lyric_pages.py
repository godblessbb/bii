"""datode.com/rapstar/ 作品页（逐字歌词 + 极简播放条）离线验收。

用法：/opt/Alphie/.venv/bin/python rapstar/_check/check_lyric_pages.py [--evidence <截图目录>]

不连外网：本地起一个支持 Range 的静态服务器（和 GitHub Pages 一样，Chromium 才能对 mp3 seek），
Playwright（Chromium）打开 rapstar/ 下的真实页面、跑页面自己的 JS；外网请求（Google 统计等）一律拦下。
音频在无头浏览器里拿不到时长 / 放不出来时才替身 HTMLMediaElement（输出里写明）。

S  静态：三张作品页都在、列表页链得过去；head 里 Google tag、OG / twitter 卡片、JSON-LD、favicon、允许缩放；
   返回曲目列表的链接；共用模板（assets/lyric-page.css / .js）+ 每首一份 data/<slug>.lyrics.json；
   歌词 JSON 结构对、时间递增；小熊的歌词与 AnyBeats 工程逐字逐 tick 换算一致、按句分行；Baby / Payphone 歌词与核对过的权威原文逐字一致；
   小熊页面 / 歌词 / 共用脚本里没有写死替身音频的时长。
B  浏览器（桌面 1280×800、手机竖屏 390×844、手机横屏 844×390）：
   B1 歌词行数 = JSON 行数，段落名画出来了；播放条里只有一个按钮（播放）和一个进度条，页面上没有 BPM / 设备 / 循环 / 效果 / 录音 / 导出；
   B2 跳到某个字的中间：这个字 now 且从左往右填了一部分、前面的字 lit、后面的字 dim，这一行是当前行（aria-current）并且在歌词区正中；
   B3 真播放：时间在走，字跟着亮，当前行跟着换、换完仍在正中（自动滚动）；
   B4 点某一行：从这一行开始播放；
   B5 进度条：热区 ≥ 24px、细条 ≤ 6px；鼠标 / 手指拖动中只预览（currentTime 不动），松手才跳；键盘 → / ← ±5 秒；
   B6 Media Session：标题 = 页面歌名、封面 = 本页卡片图、处理器齐全、setPositionState 报真实时长；
   B7 ended 后播放键 aria-label 复位为「播放」、图标复位；
   B8 三种尺寸下 返回 / 播放 / 进度条 都完整可见且点得到、没有横向溢出、每一行歌词都不超出歌词区；
   B9 暂停时用户自己滚歌词不被抢回去，按播放后滚回当前行。
"""
from __future__ import annotations

import argparse
import functools
import http.server
import io
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAP = ROOT / 'rapstar'
SITE = 'https://datode.com/rapstar/'
SONGS = {
    'yequ-remix': dict(title='夜曲 × 玫瑰花的葬礼 × 短发女孩', audio='yequ-remix.mp3', lang='zh'),
    'xiaoxiong-sayyes': dict(title='关于小熊 × Say Yes', audio='xiaoxiong-sayyes.mp3', lang='zh'),
    'payphone-cover': dict(title='Payphone (Wiz Khalifa Verse Cover)', audio='payphone-cover.mp3', lang='en'),
    'baby-cover': dict(title='Baby Cover', audio='baby-cover11.mp3', lang='en'),
}
PLAY_PATH = 'M8 5v14l11-7z'
GTAG = 'G-7DEXQT23DE'
PROJECT_COPIES = [ROOT / 'evidence' / 'ct_9f1bcd23' / 'align' / 'xiaoxiong_sayyes.project.json',
                  Path('/root/alphie_followups/rapstar_inputs/xiaoxiong/xiaoxiong_sayyes.project.json')]
# 小熊按句分行（推翻 ct_9f1bcd23 的一小节一行）；手机竖屏 390×844 下当前行（30px）折成两行的句子在自然停顿处再拆一次
XIAOXIONG_LINES = [
    '他是一只绒毛玩偶', '他是绿色的',
    '样子是北极熊', '应该是怕热的',
    '但是他是那年春',
    '那男孩带着女孩在', '热闹的垦丁街',
    '用飞镖射到的',
    '他们合照了几张', '在星巴克',
    '身上穿着', '鲜艳的扶桑花色',
    '那时小熊的表情', '还有些生涩',
    '从此他们的生活', '都有他跟着',
    '有他跟着的时候', '他们大致都快乐',
    '他睡女孩枕头旁', '男孩睡外侧',
    '他是当他们吵架', '又和好的药',
    '他们拿他逗对方', '发自内心的笑',
    '他看着他们打闹', '有时被丢来丢去',
    '看过他们打炮', '看过女孩抽搐',
    '他有时夜晚祷告', '能一直跟着他们',
    '没有忧虑', '不管哪里都去',
    '关于小熊的事', '也关于你',
]
FORBIDDEN_UI =['BPM', 'bpm', '输入设备', '设备', '循环', '效果', '录音', '导出', 'Export', 'Record', 'Loop', 'Effects']

# 核对过的权威原文（只收翻唱实际唱到的部分）；来源见 evidence/ct_9f1bcd23/report.md
CANON = {
    'baby-cover': [
        "Luda!",
        "When I was 13, I had my first love",
        "There was nobody that compared to my baby",
        "And nobody came between us or could ever come above",
        "She had me goin' crazy",
        "Oh, I was starstruck",
        "She woke me up daily",
        "Don't need no Starbucks",
        "She made my heart pound",
        "And skip a beat when I see her in the street and",
        "At school on the playground",
        "But I really wanna see her on the weekend",
        "She knows she got me dazin'",
        "'Cause she was so amazin'",
        "And now my heart is breakin'",
        "But I just keep on sayin'",
    ],
    'payphone-cover': [
        "Man, fuck that shit",
        "I'll be out spending all this money",
        "While you sitting 'round wondering",
        "Why it wasn't you who came up from nothing",
        "Made it from the bottom",
        "Now when you see me I'm stunning",
        "And all of my cars start with a push of a button",
        "Telling me the chances I blew up",
        "Or whatever you call it",
        "Switched the number to my phone",
        "So you never could call it",
        "Don't need my name on my show",
        "You can tell it I'm ballin'",
        "Swish, what a shame could have got picked",
        "Had a really good game but you missed your last shot",
        "So you talk about who you see at the top",
        "Or what you could have saw",
        "But sad to say it's over for",
        "Phantom pulled up valet open doors",
        "Wiz like go away, got what you was looking for",
        "Now it's me who they want",
        "So you can go and take that little piece of shit with you",
    ],
}

# 拿不到时长 / 放不出来时才用：替身时长与 play/pause（时间按真实时钟走），页面自己的 JS 照常跑
STUB_MEDIA = """(dur) => {
  const a = document.getElementById('audio');
  let base = 0, t0 = 0, paused = true;
  const now = () => paused ? base : Math.min(dur, base + (performance.now() - t0) / 1000);
  Object.defineProperty(a, 'duration', { get: () => dur });
  Object.defineProperty(a, 'paused', { get: () => paused });
  Object.defineProperty(a, 'currentTime', { get: now, set: (v) => { base = v; t0 = performance.now(); a.dispatchEvent(new Event('seeked')); } });
  a.play = () => { base = now(); t0 = performance.now(); paused = false; a.dispatchEvent(new Event('play')); return Promise.resolve(); };
  a.pause = () => { base = now(); paused = true; a.dispatchEvent(new Event('pause')); };
  a.dispatchEvent(new Event('loadedmetadata'));
}"""

MS_SPY = """(() => {
  const ms = navigator.mediaSession;
  window.__ms = { handlers: {}, pos: [] };
  window.__ptypes = [];
  document.addEventListener('pointerdown', (e) => window.__ptypes.push(e.pointerType), true);
  if (!ms) return;
  const sah = ms.setActionHandler.bind(ms);
  ms.setActionHandler = (a, h) => { window.__ms.handlers[a] = h; return sah(a, h); };
  if (ms.setPositionState) {
    const sps = ms.setPositionState.bind(ms);
    ms.setPositionState = (s) => { window.__ms.pos.push(s); return sps(s); };
  }
})();"""

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print('FAIL', msg, flush=True)


def ok(msg: str) -> None:
    print('ok  ', msg, flush=True)


def check(cond, msg: str) -> bool:
    (ok if cond else fail)(msg)
    return bool(cond)


def fmt(sec: float) -> str:
    return f'{int(sec // 60)}:{int(sec % 60):02d}'


def line_text(line: dict, lang: str) -> str:
    sep = '' if lang == 'zh' else ' '
    return sep.join(w['text'] for w in line['words'])


# ============================== S 静态 ==============================

def png_size(path: Path) -> tuple[int, int]:
    """PNG 的宽高（读 IHDR，不依赖 PIL）"""
    head = path.read_bytes()[:24]
    if head[:8] != b'\x89PNG\r\n\x1a\n':
        return (0, 0)
    return int.from_bytes(head[16:20], 'big'), int.from_bytes(head[20:24], 'big')


def head_meta(src: str) -> dict:
    out = {}
    for m in re.finditer(r'<meta\s+(?:property|name)="([^"]+)"\s+content="([^"]*)"', src):
        out.setdefault(m.group(1), m.group(2))
    return out


def static_checks() -> dict:
    data = {}
    for slug, s in SONGS.items():
        print(f'\n===== S {slug} =====')
        page = RAP / f'{slug}.html'
        if not check(page.is_file(), f'S [{slug}] rapstar/{slug}.html 存在'):
            continue
        src = page.read_text(encoding='utf-8')
        meta = head_meta(src)
        check(f'googletagmanager.com/gtag/js?id={GTAG}' in src and f"gtag('config', '{GTAG}')" in src, f'S [{slug}] Google tag {GTAG} 还在')
        vp = re.sub(r'\s+', '', meta.get('viewport', '').lower())
        check(vp and 'user-scalable=no' not in vp and not re.search(r'maximum-scale=1(\.0*)?(,|$)', vp), f'S [{slug}] viewport 允许缩放（{meta.get("viewport")!r}）')
        title = s['title']
        want = {
            'og:type': 'music.song', 'og:title': title, 'og:url': f'{SITE}{slug}.html', 'og:image': f'{SITE}{slug}-card.png',
            'og:image:width': '1200', 'og:image:height': '630', 'og:audio': f'{SITE}{s["audio"]}', 'og:audio:type': 'audio/mpeg',
            'twitter:card': 'summary_large_image', 'twitter:title': title, 'twitter:image': f'{SITE}{slug}-card.png',
        }
        import html as _html
        bad = {k: meta.get(k) for k, v in want.items() if _html.unescape(meta.get(k, '')) != v}
        check(not bad, f'S [{slug}] OG / twitter 卡片齐全且指向本页{"，不对：" + str(bad) if bad else ""}')
        check(bool(meta.get('og:description')) and bool(meta.get('twitter:description')) and bool(meta.get('description')), f'S [{slug}] description / og:description / twitter:description 都有')
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', src, re.S)
        try:
            ld = json.loads(m.group(1)) if m else {}
        except ValueError:
            ld = {}
        check(ld.get('@type') == 'MusicRecording' and ld.get('name') == title and ld.get('url') == f'{SITE}{slug}.html'
              and ld.get('audio') == f'{SITE}{s["audio"]}' and ld.get('image') == f'{SITE}{slug}-card.png'
              and ld.get('byArtist', {}).get('name') == '04bot', f'S [{slug}] JSON-LD MusicRecording 正确（{ld.get("name")!r}）')
        for href in ('/rapstar/favicon-32.png', '/rapstar/favicon-192.png', '/rapstar/apple-touch-icon.png'):
            check(f'href="{href}"' in src and (ROOT / href.lstrip('/')).is_file(), f'S [{slug}] favicon {href} 引用了且文件在')
        check(re.search(r'<a href="/rapstar/" class="[^"]*back-link[^"]*" aria-label="返回曲目列表"', src) is not None, f'S [{slug}] 有返回曲目列表的链接（/rapstar/）')
        check('href="assets/lyric-page.css"' in src and 'src="assets/lyric-page.js"' in src, f'S [{slug}] 用共用模板 assets/lyric-page.css / .js')
        check(f'data-lyrics="data/{slug}.lyrics.json"' in src and f'data-card="{slug}-card.png"' in src, f'S [{slug}] body 上写了本页歌词 JSON 与卡片图')
        check(re.search(rf'<audio id="audio" src="{re.escape(s["audio"])}"', src) is not None and (RAP / s['audio']).is_file(), f'S [{slug}] 音频 {s["audio"]} 引用了且文件在')
        card = RAP / f'{slug}-card.png'
        if check(card.is_file(), f'S [{slug}] 卡片图 {slug}-card.png 在'):
            size = png_size(card)
            check(size == (1200, 630) and card.stat().st_size <= 300 * 1024, f'S [{slug}] 卡片图 {size}、{card.stat().st_size // 1024}KB（要 1200×630、≤ 300KB）')
        icon = RAP / 'apple-touch-icon.png'
        if icon.is_file():
            check(png_size(icon) == (180, 180), f'S [{slug}] apple-touch-icon 实测 {png_size(icon)}')
        for old in ('waveform', 'cover-pulse', 'rewindBtn', 'forwardBtn', 'AudioContext'):
            check(old not in src, f'S [{slug}] 旧播放页的 {old} 已去掉')
        jf = RAP / 'data' / f'{slug}.lyrics.json'
        if not check(jf.is_file(), f'S [{slug}] 歌词 JSON data/{slug}.lyrics.json 在'):
            continue
        d = json.loads(jf.read_text(encoding='utf-8'))
        data[slug] = d
        lines = d.get('lines') or []
        words = [w for l in lines for w in l.get('words', [])]
        shape = bool(lines) and all(l.get('words') for l in lines) and all(
            isinstance(w.get('text'), str) and w['text'].strip() and isinstance(w.get('start'), (int, float)) and isinstance(w.get('dur'), (int, float)) and w['dur'] > 0
            for w in words)
        check(d.get('version') == 1 and shape, f'S [{slug}] 歌词 JSON 结构对：{len(lines)} 行 {len(words)} 个字 / 词，每个都有 text / start / dur')
        starts = [w['start'] for w in words]
        check(all(b > a for a, b in zip(starts, starts[1:])) and starts and starts[0] >= 0, f'S [{slug}] 字的起点严格递增')
        check(all(l['words'][0]['start'] == min(w['start'] for w in l['words']) for l in lines), f'S [{slug}] 每行按时间排好')
        check(bool(lines) and bool(lines[0].get('section')), f'S [{slug}] 第一行带段落名（{lines[0].get("section") if lines else None!r}）')

    # ---- 小熊：与 AnyBeats 工程逐字换算一致 ----
    print('\n===== S 小熊 vs AnyBeats 工程 =====')
    projs = [p for p in PROJECT_COPIES if p.is_file()]
    if check(bool(projs), f'S AnyBeats 工程文件在（{[str(p) for p in projs]}）') and 'xiaoxiong-sayyes' in data:
        texts = [p.read_bytes() for p in projs]
        check(all(t == texts[0] for t in texts), 'S 仓库里存的工程拷贝和原始工程逐字节一致')
        p = json.loads(texts[0])
        tpb, bpm, off = p['ticksPerBeat'], p['bpm'], p['offsetMs']
        check((bpm, off, tpb) == (95, 0, 48), f'S 工程 bpm={bpm} offsetMs={off} ticksPerBeat={tpb}')
        bar_ticks = 4 * tpb
        exp, exp_secs, g = [], {}, 0
        for sec in p['sections']:
            for b in sec['bars']:
                ws = sorted((w for w in b['words'] if w.get('text')), key=lambda w: w['tick'])
                if ws:
                    exp_secs.setdefault(sec['label'], len(exp))
                exp += [(w['text'], off / 1000 + (g * bar_ticks + w['tick']) / tpb * 60 / bpm, w['len'] / tpb * 60 / bpm) for w in ws]
                g += 1
        got = data['xiaoxiong-sayyes']['lines']
        flat = [w for l in got for w in l['words']]
        same = len(exp) == len(flat) and all(
            t == w['text'] and abs(st - w['start']) < 1e-3 and abs(du - w['dur']) < 1e-3 for (t, st, du), w in zip(exp, flat))
        check(same, f'S 小熊歌词逐字 = 工程换算（{len(flat)}/{len(exp)} 个字，按顺序摊平比 text / start / dur；秒 = (小节序号 × 192 + tick) ÷ 48 × 60 ÷ 95）')
        texts = [line_text(l, 'zh') for l in got]
        diff = [(i + 1, t, c) for i, (t, c) in enumerate(zip(texts, XIAOXIONG_LINES)) if t != c]
        check(len(texts) == len(XIAOXIONG_LINES) and not diff, f'S 小熊按句分行（{len(texts)}/{len(XIAOXIONG_LINES)} 行{"，不一致：" + str(diff[:3]) if diff else ""}）')
        starts = {sum(len(l['words']) for l in got[:i]): l.get('section') for i, l in enumerate(got)}
        want_secs = {k: lab for lab, k in exp_secs.items()}
        check(all(starts.get(k) == lab for k, lab in want_secs.items()) and all(s is None for k, s in starts.items() if k not in want_secs),
              f'S 小熊段落名落在工程里各段第一个字所在的行（{ {lab: k + 1 for lab, k in exp_secs.items()} }，其余行不带段落名）')
        secs = [l.get('section') for l in got if l.get('section')]
        check(secs == ['Rap · 关于小熊', '淡出 · 女声'], f'S 小熊段落名 {secs}（预备 2 小节没有词，不出行）')
        check(abs(got[0]['words'][0]['start'] - 8 * 60 / 95) < 1e-3, f'S 小熊第一个字在第 3 小节起点 {got[0]["words"][0]["start"]:.3f}s（= 2 小节 × 4 拍 × 60/95）')

    # ---- Baby / Payphone：与权威原文逐字一致 ----
    print('\n===== S 英文歌词 vs 权威原文 =====')
    for slug, canon in CANON.items():
        if slug not in data:
            continue
        got = [line_text(l, 'en') for l in data[slug]['lines']]
        diff = [(i + 1, g, c) for i, (g, c) in enumerate(zip(got, canon)) if g != c]
        check(len(got) == len(canon) and not diff, f'S [{slug}] 歌词与核对过的原文逐字一致（{len(got)}/{len(canon)} 行{"，不一致：" + str(diff[:3]) if diff else ""}）')
        check(bool(data[slug].get('lyrics_sources')), f'S [{slug}] 歌词 JSON 里写了原文来源')

    # ---- 替身音频：不写死时长 ----
    print('\n===== S 替身音频 =====')
    page = (RAP / 'xiaoxiong-sayyes.html').read_text(encoding='utf-8') if (RAP / 'xiaoxiong-sayyes.html').is_file() else ''
    lyr = (RAP / 'data' / 'xiaoxiong-sayyes.lyrics.json').read_text(encoding='utf-8') if (RAP / 'data' / 'xiaoxiong-sayyes.lyrics.json').is_file() else ''
    js = (RAP / 'assets' / 'lyric-page.js').read_text(encoding='utf-8') if (RAP / 'assets' / 'lyric-page.js').is_file() else ''
    hits = [pat for pat in (r'"duration"', r'\bduration\s*:', r'durationSec', r'0:5\d\b', r'\b55\.\d', r'STANDIN', r'xiaoxiong_b3_inst')
            if re.search(pat, page) or re.search(pat, lyr)]
    check(not hits, f'S 小熊页面 / 歌词 JSON 里没有写死时长或替身特征{"：" + str(hits) if hits else ""}')
    check('audio.duration' in js and not re.search(r'duration\s*[:=]\s*\d', js), 'S 共用脚本的时长只从 audio.duration 读')

    # ---- 列表页 ----
    print('\n===== S 列表页 =====')
    idx = (RAP / 'index.html').read_text(encoding='utf-8')
    m = re.search(r'const TRACKS = (\[.*?\]);', idx)
    tracks = json.loads(m.group(1)) if m else []
    urls = {t['id']: t['url'] for t in tracks}
    for slug in SONGS:
        check(urls.get(slug) == f'{slug}.html' and (RAP / urls[slug]).is_file(), f'S 列表页有 {slug} → {urls.get(slug)}')
    return data


# ============================== B 浏览器 ==============================

def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *x):
            pass

        def send_head(self):
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', (self.headers.get('Range') or '').strip())
            path = self.translate_path(self.path)
            if not m or not os.path.isfile(path):
                return super().send_head()
            data = Path(path).read_bytes()
            size = len(data)
            a, b = m.groups()
            start, end = (max(0, size - int(b)), size - 1) if a == '' else (int(a), min(size - 1, int(b)) if b else size - 1)
            if start >= size or start > end:
                self.send_error(416)
                return None
            self.send_response(206)
            self.send_header('Content-Type', self.guess_type(path))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.send_header('Content-Length', str(end - start + 1))
            self.end_headers()
            return io.BytesIO(data[start:end + 1])
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'


VISIBLE_HITTABLE = """e => {
  const r = e.getBoundingClientRect();
  if (!(r.top >= 0 && r.left >= 0 && r.bottom <= innerHeight + 0.5 && r.right <= innerWidth + 0.5 && r.width > 0)) return false;
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return !!hit && (hit === e || e.contains(hit));
}"""

CUR_STATE = """() => {
  const sc = document.getElementById('scroller').getBoundingClientRect();
  const cur = document.querySelector('.line[aria-current="true"]');
  const lines = [...document.querySelectorAll('.line')];
  if (!cur) return null;
  const r = cur.getBoundingClientRect();
  return { idx: lines.indexOf(cur), off: (r.top + r.height / 2) - (sc.top + sc.height / 2), t: document.getElementById('audio').currentTime,
           inside: r.top >= sc.top - 1 && r.bottom <= sc.bottom + 1 };
}"""


def browser_checks(data: dict, shots: Path) -> None:
    from playwright.sync_api import sync_playwright
    srv, origin = serve()
    consoles: list[str] = []
    stubbed: list[str] = []

    def router(route):
        return route.continue_() if route.request.url.startswith(origin + '/') else route.abort()

    with sync_playwright() as p:
        br = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--autoplay-policy=no-user-gesture-required'])

        def new_ctx(w, h, mobile, dark=False):
            ctx = br.new_context(viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile,
                                 device_scale_factor=2 if mobile else 1, color_scheme='dark' if dark else 'light')
            ctx.route('**/*', router)
            ctx.add_init_script(MS_SPY)
            return ctx

        def open_page(ctx, slug):
            pg = ctx.new_page()
            pg.on('console', lambda m: consoles.append(f'{m.type}: {m.text}'))
            pg.on('pageerror', lambda e: consoles.append(f'pageerror: {e}'))
            pg.goto(f'{origin}/rapstar/{slug}.html')
            pg.wait_for_function("() => document.getElementById('stage').hasAttribute('data-ready')", timeout=8000)
            try:
                pg.wait_for_function("() => document.getElementById('audio').duration > 0", timeout=6000)
            except Exception:
                stubbed.append(f'{slug}: duration')
                pg.evaluate(STUB_MEDIA, 60)
            pg.wait_for_timeout(150)
            return pg

        def settle(pg, ms=450):
            pg.wait_for_timeout(ms)

        def seek(pg, t):
            pg.evaluate("(t) => { const a = document.getElementById('audio'); a.currentTime = t; a.dispatchEvent(new Event('timeupdate')); }", t)
            pg.wait_for_function("(t) => Math.abs(document.getElementById('audio').currentTime - t) < 0.05", arg=t, timeout=3000)
            settle(pg)

        def cur(pg):
            # 换行时整列在滑（320 ms 的动画）；等它滑完再量当前行的位置
            try:
                pg.wait_for_function("() => !document.getElementById('lyrics').getAnimations().length", timeout=1500)
            except Exception:
                pass
            return pg.evaluate(CUR_STATE)

        def wait_playing(pg):
            try:
                pg.wait_for_function("() => !document.getElementById('audio').paused && document.getElementById('playBtn').getAttribute('aria-label') === '暂停'", timeout=5000)
                return True
            except Exception:
                return False

        for slug, s in SONGS.items():
            if slug not in data:
                continue
            d = data[slug]
            lines = d['lines']
            print(f'\n===== B {slug} =====')

            # ---------- B1 / B2 / B9 桌面 ----------
            ctx = new_ctx(1280, 800, False)
            pg = open_page(ctx, slug)
            n_lines = pg.eval_on_selector_all('.line', 'els => els.length')
            n_secs = pg.eval_on_selector_all('.sec', 'els => els.map(e => e.textContent)')
            check(n_lines == len(lines), f'B1 [{slug}] 歌词画了 {n_lines} 行（JSON {len(lines)} 行）')
            check(n_secs == [l['section'] for l in lines if l.get('section')], f'B1 [{slug}] 段落名 {n_secs}')
            dom_text = [l for l in pg.eval_on_selector_all('.line', 'els => els.map(e => [...e.querySelectorAll(".bg")].map(g => g.textContent))')]
            sep = '' if s['lang'] == 'zh' else ' '
            want_text = [line_text(l, s['lang']) for l in lines]
            got_text = [sep.join(g) for g in dom_text]
            check(got_text == want_text, f'B1 [{slug}] 页面上的歌词文字 = JSON')
            ui = pg.evaluate("""() => {
              const dock = document.querySelector('.dock');
              const vis = (e) => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
              const labels = [...document.querySelectorAll('[aria-label],[title]')].filter(e => !e.classList.contains('line')).map(e => (e.getAttribute('aria-label') || '') + ' ' + (e.getAttribute('title') || ''));
              const chrome = [...document.querySelectorAll('header, .dock')].map(e => e.innerText).join(' ');
              return { buttons: [...dock.querySelectorAll('button, [role="button"], input, select, a')].filter(vis).map(e => e.id || e.className),
                       sliders: [...dock.querySelectorAll('[role="slider"], input[type="range"]')].filter(vis).map(e => e.id),
                       inputs: document.querySelectorAll('input, select, textarea').length,
                       text: chrome + ' ' + labels.join(' '),
                       title: document.querySelector('.title h1').textContent, dockTitle: dock.querySelector('.song-h b').textContent };
            }""")
            check(ui['buttons'] == ['playBtn'] and ui['sliders'] == ['progressBar'] and ui['inputs'] == 0,
                  f'B1 [{slug}] 播放条只有播放键 + 进度条（按钮 {ui["buttons"]}，滑块 {ui["sliders"]}，输入框 {ui["inputs"]}）')
            bad = [w for w in FORBIDDEN_UI if w in ui['text']]
            check(not bad, f'B1 [{slug}] 页面控件 / 文字里没有录音工具的东西{"：" + str(bad) if bad else ""}')
            check(ui['title'] == s['title'] and ui['dockTitle'] == s['title'], f'B1 [{slug}] 标题 / 播放条歌名 = {s["title"]!r}')

            # B2 跳到一个字的中间
            li = min(len(lines) - 1, len(lines) // 2)
            wi = min(2, len(lines[li]['words']) - 1)
            w = lines[li]['words'][wi]
            t = w['start'] + w['dur'] * 0.5
            seek(pg, t)
            st = pg.evaluate("""([li, wi]) => {
              const line = document.querySelectorAll('.line')[li];
              const chs = [...line.querySelectorAll('.ch')];
              const all = [...document.querySelectorAll('.ch')];
              const me = chs[wi], k = all.indexOf(me);
              return { me: me.dataset.state, fill: parseFloat(me.style.getPropertyValue('--fill')),
                       before: all.slice(0, k).filter(c => c.dataset.state !== 'lit').length,
                       after: all.slice(k + 1).filter(c => c.dataset.state !== 'dim').length,
                       cur: line.getAttribute('aria-current'), cls: line.className };
            }""", [li, wi])
            check(st['me'] == 'now' and 20 <= st['fill'] <= 80, f'B2 [{slug}] 跳到第 {li + 1} 行第 {wi + 1} 个字的中间：这个字正在唱、填了 {st["fill"]}%')
            prev_overlap = sum(1 for x in [ww for l in lines for ww in l['words']] if x['start'] < t < x['start'] + x['dur']) - 1
            check(st['before'] == 0 and st['after'] <= prev_overlap, f'B2 [{slug}] 前面的字全亮（未亮 {st["before"]}）、后面的字全暗（未暗 {st["after"]}）')
            cs = cur(pg)
            check(st['cur'] == 'true' and 'cur' in st['cls'] and cs and abs(cs['off']) <= 6, f'B2 [{slug}] 这一行是当前行（大字）且在歌词区正中（偏 {cs["off"] if cs else None:.1f}px）')
            colors = pg.evaluate("""() => { const g = (s) => { const e = document.querySelector(s); return e ? getComputedStyle(e).color : null; };
              return { lit: g('.ch[data-state="lit"]'), dim: g('.ch[data-state="dim"]'), page: getComputedStyle(document.body).backgroundColor,
                       cur: parseFloat(getComputedStyle(document.querySelector('.line.cur')).fontSize), next: parseFloat(getComputedStyle(document.querySelector('.line.next') || document.querySelector('.line.cur')).fontSize) }; }""")
            check(colors['lit'] == 'rgb(17, 17, 17)' and colors['dim'] == 'rgb(189, 189, 183)' and colors['page'] == 'rgb(239, 239, 236)' and colors['cur'] > colors['next'],
                  f'B2 [{slug}] AnyBeats 录音页配色：唱过 {colors["lit"]}、没唱 {colors["dim"]}、页面底 {colors["page"]}；当前行 {colors["cur"]}px > 下一行 {colors["next"]}px')
            pg.screenshot(path=str(shots / f'{slug}-desktop-1280x800.png'))

            # B9 暂停时自己滚歌词不被抢回去；按播放后滚回当前行
            before = pg.evaluate("() => document.getElementById('scroller').scrollTop")
            pg.mouse.move(640, 300)
            pg.mouse.wheel(0, 260)
            pg.wait_for_timeout(900)
            after = pg.evaluate("() => document.getElementById('scroller').scrollTop")
            check(after - before > 100, f'B9 [{slug}] 暂停时滚轮能自己翻歌词，且没被抢回去（scrollTop {before:.0f} → {after:.0f}）')
            pg.click('#playBtn')
            playing = wait_playing(pg)
            settle(pg, 600)
            cs = cur(pg)
            check(playing and cs and abs(cs['off']) <= 8, f'B9 [{slug}] 按播放后滚回当前行（偏 {cs["off"] if cs else None:.1f}px）')

            # B3 真播放：跨过一次换行，当前行跟着换且仍在正中
            k = min(len(lines) - 1, 3)
            pg.evaluate("() => document.getElementById('audio').pause()")
            seek(pg, max(0, lines[k]['words'][0]['start'] - 0.9))
            idx0 = cur(pg)['idx']
            pg.click('#playBtn')
            playing = wait_playing(pg)
            pg.wait_for_function("(t) => document.getElementById('audio').currentTime > t", arg=lines[k]['words'][0]['start'] + 0.2, timeout=6000)
            settle(pg, 500)
            cs = cur(pg)
            lit = pg.evaluate("""() => { const t = document.getElementById('audio').currentTime; return [...document.querySelectorAll('.ch')].filter(c => c.dataset.state !== 'dim').length; }""")
            exp_lit = sum(1 for l in lines for ww in l['words'] if ww['start'] <= cs['t'])
            check(playing and idx0 == k - 1 and cs['idx'] >= k and abs(cs['off']) <= 8,
                  f'B3 [{slug}] 播放中当前行自己从第 {idx0 + 1} 行换到第 {cs["idx"] + 1} 行，并自动滚到正中（偏 {cs["off"]:.1f}px，t={cs["t"]:.2f}）')
            check(abs(lit - exp_lit) <= 2, f'B3 [{slug}] 播放中字跟着亮：已亮 {lit} 个（按时间应亮 {exp_lit} 个）')
            pg.evaluate("() => document.getElementById('audio').pause()")

            # B4 点某一行从那里播
            target = min(len(lines) - 1, 5)
            pg.eval_on_selector_all('.line', f'(els) => els[{target}].scrollIntoView({{block: "center"}})')
            pg.wait_for_timeout(100)
            pg.locator('.line').nth(target).click()
            playing = wait_playing(pg)
            settle(pg)
            cs = cur(pg)
            t0 = lines[target]['words'][0]['start']
            check(playing and cs['idx'] == target and t0 - 0.3 <= cs['t'] <= t0 + 1.0 and abs(cs['off']) <= 8,
                  f'B4 [{slug}] 点第 {target + 1} 行：从 {cs["t"]:.2f}s 开始播放（这一行 {t0:.2f}s 起），它成为当前行并在正中')
            pg.evaluate("() => document.getElementById('audio').pause()")
            ctx.close()

            # ---------- 深色模式截图 ----------
            ctx = new_ctx(1280, 800, False, dark=True)
            pg = open_page(ctx, slug)
            seek(pg, t)
            bgc = pg.evaluate("() => getComputedStyle(document.body).backgroundColor")
            check(bgc == 'rgb(20, 20, 20)', f'B2 [{slug}] 系统深色模式换成 AnyBeats 夜场底色（{bgc}）')
            pg.screenshot(path=str(shots / f'{slug}-desktop-dark-1280x800.png'))
            ctx.close()

            # ---------- B5 进度条 + B8 手机竖屏 ----------
            ctx = new_ctx(390, 844, True)
            pg = open_page(ctx, slug)
            cdp = ctx.new_cdp_session(pg)
            dur = pg.evaluate("() => document.getElementById('audio').duration")
            bar = pg.eval_on_selector('#progressBar', 'e => { const r = e.getBoundingClientRect(); return {x: r.x, y: r.y, w: r.width, h: r.height}; }')
            track_h = pg.eval_on_selector('#progressBar .progress-track', 'e => e.getBoundingClientRect().height')
            cx = bar['x'] + bar['w'] / 2
            edges = pg.evaluate("""([x, ys]) => ys.map(y => { const h = document.elementFromPoint(x, y), b = document.getElementById('progressBar'); return !!h && (h === b || b.contains(h)); })""",
                                [cx, [bar['y'] + 1, bar['y'] + bar['h'] - 1]])
            check(bar['h'] >= 24 and all(edges), f'B5 [{slug}] 进度条热区高 {bar["h"]:.0f}px（≥ 24），上下边缘都点得到')
            check(track_h <= 6, f'B5 [{slug}] 视觉细条 {track_h:.0f}px（≤ 6）')

            def touch(kind, x, y):
                pts = [] if kind == 'touchEnd' else [{'x': x, 'y': y, 'id': 1, 'radiusX': 4, 'radiusY': 4, 'force': 1}]
                cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': pts})

            y = bar['y'] + bar['h'] / 2 + 8
            x0, x1, x2 = bar['x'] + bar['w'] * 0.2, bar['x'] + bar['w'] * 0.5, bar['x'] + bar['w'] * 0.75
            t_before = pg.evaluate("() => document.getElementById('audio').currentTime")
            touch('touchStart', x0, y)
            for i in range(1, 9):
                touch('touchMove', x0 + (x2 - x0) * i / 8, y)
            pg.wait_for_timeout(120)
            mid = pg.evaluate("""() => ({ t: document.getElementById('audio').currentTime,
              fill: parseFloat(document.getElementById('progressFill').style.width) || 0,
              label: document.getElementById('currentTime').textContent })""")
            touch('touchEnd', 0, 0)
            pg.wait_for_timeout(250)
            t1 = pg.evaluate("() => document.getElementById('audio').currentTime")
            check('touch' in pg.evaluate('() => window.__ptypes'), f'B5 [{slug}] 进度条收到 touch 类型的 pointer 事件')
            check(abs(mid['fill'] - 75) < 3 and mid['label'] == fmt(0.75 * dur) and abs(mid['t'] - t_before) < 0.3,
                  f'B5 [{slug}] 手指拖动中只预览：{mid["fill"]:.1f}%、{mid["label"]}，currentTime 没动（{mid["t"]:.2f}）')
            check(abs(t1 - 0.75 * dur) < 1.0, f'B5 [{slug}] 松手后跳到 {t1:.2f}s（期望 ≈ {0.75 * dur:.2f}）')
            pg.mouse.move(x2, bar['y'] + bar['h'] / 2)
            pg.mouse.down()
            pg.mouse.move(x1, bar['y'] + bar['h'] / 2, steps=6)
            t_mid = pg.evaluate("() => document.getElementById('audio').currentTime")
            pg.mouse.up()
            pg.wait_for_timeout(200)
            t2 = pg.evaluate("() => document.getElementById('audio').currentTime")
            check(abs(t_mid - t1) < 0.3 and abs(t2 - 0.5 * dur) < 1.0, f'B5 [{slug}] 鼠标拖动：拖动中不跳（{t_mid:.2f}），松手到 {t2:.2f}s（期望 ≈ {0.5 * dur:.2f}）')
            pg.focus('#progressBar')
            pg.keyboard.press('ArrowRight')
            t3 = pg.evaluate("() => document.getElementById('audio').currentTime")
            pg.keyboard.press('ArrowLeft')
            pg.keyboard.press('ArrowLeft')
            t4 = pg.evaluate("() => document.getElementById('audio').currentTime")
            check(abs(t3 - t2 - 5) < 0.3 and abs(t4 - t2 + 5) < 0.3, f'B5 [{slug}] 键盘 → / ← ±5 秒（{t2:.1f} → {t3:.1f} → {t4:.1f}）')
            ctx.close()

            for name, (w_, h_, mobile) in {'portrait-390x844': (390, 844, True), 'landscape-844x390': (844, 390, True), 'desktop-1280x800': (1280, 800, False)}.items():
                ctx = new_ctx(w_, h_, mobile)
                pg = open_page(ctx, slug)
                seek(pg, t)
                vis = {k: pg.eval_on_selector(sel, VISIBLE_HITTABLE) for k, sel in {'返回': '.back-link', '播放': '#playBtn', '进度条': '#progressBar'}.items()}
                over = pg.evaluate("""() => ({ page: document.documentElement.scrollWidth - innerWidth,
                  lines: [...document.querySelectorAll('.line')].filter(l => l.scrollWidth > l.clientWidth + 1).length,
                  stage: document.getElementById('scroller').getBoundingClientRect().height,
                  dockTop: document.querySelector('.dock').getBoundingClientRect().top,
                  scBottom: document.getElementById('scroller').getBoundingClientRect().bottom })""")
                cs = cur(pg)
                missing = [k for k, v in vis.items() if not v]
                check(not missing, f'B8 [{slug}] {name}：返回 / 播放 / 进度条 都完整可见且点得到{"，缺：" + "、".join(missing) if missing else ""}')
                check(over['page'] <= 0 and over['lines'] == 0, f'B8 [{slug}] {name}：没有横向溢出（页面多出 {over["page"]}px，超宽的行 {over["lines"]}）')
                check(over['stage'] >= 120 and over['scBottom'] <= over['dockTop'] + 1 and cs and cs['inside'] and abs(cs['off']) <= 8,
                      f'B8 [{slug}] {name}：歌词区高 {over["stage"]:.0f}px、在播放条上方，当前行完整显示在正中（偏 {cs["off"] if cs else None:.1f}px）')
                pg.screenshot(path=str(shots / f'{slug}-{name}.png'))
                if name.startswith('landscape'):
                    pg.tap('#playBtn')
                    check(wait_playing(pg), f'B8 [{slug}] 横屏下点得动播放键（开始播放，aria-label 变「暂停」）')
                ctx.close()

            # ---------- B6 Media Session + B7 ended ----------
            ctx = new_ctx(390, 844, True)
            pg = open_page(ctx, slug)
            dur = pg.evaluate("() => document.getElementById('audio').duration")
            pg.tap('#playBtn')
            playing = wait_playing(pg)
            ms = pg.evaluate("""() => { const ms = navigator.mediaSession, md = ms && ms.metadata;
              return { title: md ? md.title : null, artist: md ? md.artist : null, album: md ? md.album : null,
                       art: md ? Array.from(md.artwork || []).map(a => a.src) : [],
                       handlers: Object.keys(window.__ms.handlers).filter(k => typeof window.__ms.handlers[k] === 'function'),
                       state: ms ? ms.playbackState : null, pos: window.__ms.pos }; }""")
            check(ms['title'] == s['title'] and ms['artist'] == '04bot' and ms['album'] == 'Personal Mix', f'B6 [{slug}] 锁屏信息：{ms["title"]!r} / {ms["artist"]!r} / {ms["album"]!r}')
            check(bool(ms['art']) and all(a.endswith(f'/rapstar/{slug}-card.png') for a in ms['art']), f'B6 [{slug}] 锁屏封面是本页卡片图（{ms["art"]}）')
            want = {'play', 'pause', 'seekbackward', 'seekforward', 'seekto'}
            check(want <= set(ms['handlers']), f'B6 [{slug}] 处理器 {sorted(ms["handlers"])}')
            check(playing and ms['state'] == 'playing', f'B6 [{slug}] 播放中 playbackState = {ms["state"]!r}')
            check(any(abs(x.get('duration', 0) - dur) < 0.01 for x in ms['pos']), f'B6 [{slug}] setPositionState 报了真实时长 {dur:.2f}')
            r = pg.evaluate("""() => { const h = window.__ms.handlers, a = document.getElementById('audio');
              h.seekto({ action: 'seekto', seekTime: 12 }); const t1 = a.currentTime;
              h.seekforward({ action: 'seekforward' }); const t2 = a.currentTime;
              h.seekbackward({ action: 'seekbackward', seekOffset: 5 }); const t3 = a.currentTime;
              h.pause({ action: 'pause' }); const p1 = [a.paused, document.getElementById('playBtn').getAttribute('aria-label')];
              return [t1, t2, t3, p1]; }""")
            check(abs(r[0] - 12) < 0.3 and abs(r[1] - 22) < 0.3 and abs(r[2] - 17) < 0.3 and r[3] == [True, '播放'],
                  f'B6 [{slug}] seekto 12 → 快进 → 快退 5 → 暂停：{r[0]:.1f} / {r[1]:.1f} / {r[2]:.1f} / {r[3]}')
            pg.evaluate("() => window.__ms.handlers.play({ action: 'play' })")
            check(wait_playing(pg), f'B6 [{slug}] 锁屏 play 处理器能继续播放')
            pg.evaluate("() => document.getElementById('audio').dispatchEvent(new Event('ended'))")
            pg.wait_for_timeout(150)
            e = pg.evaluate("() => [document.getElementById('playBtn').getAttribute('aria-label'), document.getElementById('playIcon').getAttribute('d')]")
            check(e == ['播放', PLAY_PATH], f'B7 [{slug}] ended 后播放键 aria-label = {e[0]!r}、图标复位')
            if not stubbed:
                pg.evaluate("() => { const a = document.getElementById('audio'); window.__ended = false; a.addEventListener('ended', () => window.__ended = true); a.play(); a.currentTime = a.duration - 0.5; }")
                try:
                    pg.wait_for_function('() => window.__ended', timeout=8000)
                    pg.wait_for_timeout(100)
                    e = pg.evaluate("() => [document.getElementById('playBtn').getAttribute('aria-label'), document.getElementById('playIcon').getAttribute('d')]")
                    check(e == ['播放', PLAY_PATH], f'B7 [{slug}] 真放到结尾后同样复位（{e[0]!r}）')
                except Exception:
                    fail(f'B7 [{slug}] 跳到结尾前 0.5 秒后没等到 ended')
            ctx.close()

        # 列表页截图 + 链接点得进
        print('\n===== B 列表页 =====')
        ctx = new_ctx(390, 844, True)
        pg = ctx.new_page()
        pg.on('pageerror', lambda e: consoles.append(f'pageerror: {e}'))
        pg.goto(f'{origin}/rapstar/')
        hrefs = pg.eval_on_selector_all('a.song', 'els => els.map(e => e.getAttribute("href"))')
        check(sorted(hrefs) == sorted(f'{x}.html' for x in SONGS), f'B 列表页卡片 {hrefs}')
        pg.screenshot(path=str(shots / 'index-390x844.png'))
        pg.click('a.song[href="xiaoxiong-sayyes.html"]')
        pg.wait_for_url('**/rapstar/xiaoxiong-sayyes.html')
        ok('B 列表页点「关于小熊 × Say Yes」进到作品页')
        pg.click('.back-link')
        pg.wait_for_url('**/rapstar/')
        ok('B 作品页的返回键回到列表页')
        ctx.close()
        br.close()
    srv.shutdown()
    if stubbed:
        print('\n注意：无头浏览器拿不到音频时长，以下页面替身了 duration / play / pause：', stubbed)
    errs = [m for m in consoles if m.startswith('pageerror') or m.startswith('error')]
    errs = [m for m in errs if 'ERR_' not in m and 'Failed to load resource' not in m]
    check(not errs, f'页面没有脚本错误{"：" + str(errs[:3]) if errs else ""}')


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--evidence', default=os.environ.get('RAPSTAR_CHECK_EVIDENCE', ''))
    a = ap.parse_args()
    shots = Path(a.evidence) if a.evidence else Path(tempfile.mkdtemp(prefix='rapstar_lyric_check_'))
    shots.mkdir(parents=True, exist_ok=True)
    print('screenshots ->', shots)
    data = static_checks()
    browser_checks(data, shots)
    print(f'\n{len(failures)} failure(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
