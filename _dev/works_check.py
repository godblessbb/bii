"""datode.com/#/works 作品页离线探针：曲目单是不是从 rapstar/index.html 的 TRACKS 读出来的。

用法：/opt/Alphie/.venv/bin/python -I _dev/works_check.py <仓库根> [--evidence <截图目录>]

本地起一个静态服务器（支持 Range，跟 GitHub Pages 一样），用 Playwright（Chromium）打开真实的 index.html#/works、跑站点自己的 JS；
外网请求一律拦下，Chromium 另外把所有域名解析到不存在。
HTMLMediaElement.play 外面包一层只做记录（哪个元素、src 是什么），声音照常放；无头浏览器放不出来时才替身 play / pause / paused
（输出里会写明），这时「加载了哪个 mp3」以 audio.src 为准，否则同时要求真的发出了那个 mp3 的网络请求。

  W1 作品页曲目单（.tracks）和大号歌名列表（.setlist）各 N 项，歌名、小字（artist）、顺序与 rapstar/index.html 的 TRACKS 逐项相等
     （脚本自己解析 TRACKS，不写死几首）；唱片按钮 data-play=0、名字是清单第一首；
     首屏不等清单：服务器把 rapstar/index.html 拖慢 1.5 秒，骨架（标题、三条 facts、按钮）先出来，曲目区域之后才填上。
  W2 每首的「歌词页」链接指向 rapstar/<url>；逐首点播放，加载的音频就是那张作品页 <audio src> 指的文件；
     其中小熊是 rapstar/xiaoxiong-sayyes.mp3，Baby 是 rapstar/baby-cover11.mp3（和页面名对不上，猜不出来）。
  W3 反向检查 A：仓库拷到临时目录，副本 TRACKS 末尾追加一首假歌（另建一张带 <audio src> 的最小页面），作品页变成 N+1 项，
     最后一项是这首假歌，点它放的是假歌页面里写的 mp3。
  W4 反向检查 B：副本里删掉 TRACKS 那一行 / 改成空数组 / 改成坏 JSON → 曲目区域出现「曲目没读出来」和进入 Rapstar 的链接，
     没有任何曲目、没有退回旧曲目，页面没有未捕获异常（pageerror）；切英文是 Couldn't load the track list；
     某一首的作品页去掉 <audio src> → 只有这一首的播放按钮禁用，其余照常能播。
  W5 离开 #/works 再回来 3 次：曲目仍是 N 项，清单和各作品页都只请求过一次；点播放只有一个 audio 在响，
     每次点击只触发一次 play()（不叠加绑定），再点同一首就停。
  W6 1280×800 桌面和 390×844 手机竖屏各截作品页（曲目区域一张 + 整页一张），另截一张读取失败的样子，存进证据目录。
任何一项不过就非零退出，并打印是哪一项。
"""
from __future__ import annotations

import argparse
import functools
import html.parser
import http.server
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import sync_playwright

TASK_EVIDENCE = '/root/.alphie/coding_tasks/ct_18c26f52/evidence'
TRACKS_RE = re.compile(r'^(\s*const\s+TRACKS\s*=\s*)(\[.*\])(\s*;?\s*)$', re.M)
FAKE = {'id': 'w3-fake', 'name': 'W3 假歌 · 反向检查', 'artist': 'works_check probe', 'url': 'w3-fake.html'}
FAKE_MP3 = 'w3-fake-audio.mp3'
NAMED = {'xiaoxiong-sayyes': 'rapstar/xiaoxiong-sayyes.mp3', 'baby-cover': 'rapstar/baby-cover11.mp3'}

# 在页面脚本之前装上：记录每次 play() 的元素和 src；stub 为真时替身 play / pause / paused（无头浏览器放不出声时才用）
MEDIA_SPY = """((stub) => {
  const P = HTMLMediaElement.prototype, play = P.play;
  const fake = new WeakMap();
  window.__media = []; window.__plays = [];
  P.play = function () {
    if (!window.__media.includes(this)) window.__media.push(this);
    window.__plays.push(this.src);
    if (!stub) return play.call(this);
    fake.set(this, false); this.dispatchEvent(new Event('play')); return Promise.resolve();
  };
  if (stub) {
    P.pause = function () { fake.set(this, true); this.dispatchEvent(new Event('pause')); };
    Object.defineProperty(P, 'paused', { configurable: true, get() { return fake.has(this) ? fake.get(this) : true; } });
  }
  window.__sounding = () => window.__media.filter(m => !m.paused).length;
})(%s);"""

STATE_JS = """() => {
  const ol = document.querySelector('.tracks');
  const sl = document.querySelector('.setlist');
  const disc = document.querySelector('.disc');
  return {
    busy: !ol || ol.hasAttribute('aria-busy'),
    tracks: Array.from(document.querySelectorAll('.tracks .track[data-track]')).map(li => {
      const t = li.querySelector('.track-t'), b = li.querySelector('.track-play'), l = li.querySelector('.track-l');
      return { name: t.firstChild ? t.firstChild.textContent : '', artist: t.querySelector('small') ? t.querySelector('small').textContent : null,
               play: b ? b.getAttribute('data-play') : null, disabled: b ? b.disabled : null, href: l ? l.href : null };
    }),
    setlist: Array.from(document.querySelectorAll('.setlist .big-track')).map(b => ({
      name: b.querySelector('.bt-t').textContent, artist: b.querySelector('.bt-s').textContent, disabled: b.disabled })),
    setlistHidden: !!sl && sl.hidden,
    disc: disc ? { play: disc.getAttribute('data-play'), label: disc.getAttribute('aria-label'), disabled: disc.disabled } : null,
    tracksText: ol ? ol.innerText : '',
    setlistText: sl ? sl.innerText : '',
    enterLinks: ol ? Array.from(ol.querySelectorAll('a')).map(a => [a.getAttribute('href'), a.textContent]) : [],
    now: (document.querySelector('[data-now]') || {}).textContent,
    pressed: Array.from(document.querySelectorAll('.track-play[aria-pressed="true"]')).map(b => b.getAttribute('data-play')),
  };
}"""

failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print('FAIL', msg, flush=True)


def ok(msg: str) -> None:
    print('ok  ', msg, flush=True)


def check(cond, msg: str) -> bool:
    (ok if cond else fail)(msg)
    return bool(cond)


def read_tracks(root: Path) -> list[dict]:
    m = TRACKS_RE.search((root / 'rapstar' / 'index.html').read_text(encoding='utf-8'))
    if not m:
        raise SystemExit('rapstar/index.html 里找不到 const TRACKS = [...] 这一行')
    return json.loads(m.group(2))


def write_tracks_line(root: Path, new_line: str | None) -> None:
    """把副本 rapstar/index.html 里 TRACKS 那一行换成 new_line（None = 整行删掉）。"""
    f = root / 'rapstar' / 'index.html'
    src = f.read_text(encoding='utf-8')
    out, n = TRACKS_RE.subn(lambda m: '' if new_line is None else m.group(1) + new_line + m.group(3), src, count=1)
    assert n == 1, 'TRACKS line not found in copy'
    f.write_text(out, encoding='utf-8')


class AudioSrc(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.src = None

    def handle_starttag(self, tag, attrs):
        if tag == 'audio' and self.src is None:
            self.src = dict(attrs).get('src')


def page_audio(root: Path, url: str) -> str | None:
    """rapstar/<url> 里 <audio src> 相对那张页面解析后的站内路径（例如 rapstar/baby-cover11.mp3）。"""
    p = AudioSrc()
    p.feed((root / 'rapstar' / url).read_text(encoding='utf-8'))
    if not p.src:
        return None
    return urlparse(urljoin('http://x/rapstar/' + url, p.src.strip())).path.lstrip('/')


class Server:
    """支持 Range 的静态服务器；delay 里登记的路径按秒数拖慢（看首屏是不是在等清单）。"""

    def __init__(self, root: Path):
        self.delay: dict[str, float] = {}
        delay = self.delay

        class Handler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *x):
                pass

            def send_head(self):
                d = delay.get(urlparse(self.path).path)
                if d:
                    time.sleep(d)
                # SimpleHTTPRequestHandler 不认 Range；没有 206，Chromium 放 mp3 会出问题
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

        self.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=str(root)))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.origin = f'http://127.0.0.1:{self.srv.server_address[1]}'

    def close(self):
        self.srv.shutdown()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('root')
    ap.add_argument('--evidence', default=os.environ.get('WORKS_CHECK_EVIDENCE') or '')
    a = ap.parse_args()
    root = Path(a.root).resolve()
    shots = Path(a.evidence) if a.evidence else (Path(TASK_EVIDENCE) if os.path.isdir(TASK_EVIDENCE) else root / 'evidence' / 'ct_18c26f52')
    shots.mkdir(parents=True, exist_ok=True)
    print('screenshots ->', shots)

    tracks = read_tracks(root)
    n = len(tracks)
    names = [t['name'] for t in tracks]
    print(f'rapstar/index.html TRACKS：{n} 首 {names}')
    if not n:
        fail('W1 rapstar/index.html 的 TRACKS 是空的，没法对照')
        return 1
    index_before = (root / 'rapstar' / 'index.html').read_bytes()

    main_srv = Server(root)
    errors: list[str] = []
    stub = False

    with sync_playwright() as p:
        br = p.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--autoplay-policy=no-user-gesture-required'])

        def new_ctx(origin, w=1280, h=800, mobile=False):
            ctx = br.new_context(viewport={'width': w, 'height': h}, is_mobile=mobile, has_touch=mobile,
                                 device_scale_factor=2 if mobile else 1)
            ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            ctx.add_init_script(MEDIA_SPY % ('true' if stub else 'false'))
            return ctx

        def open_works(ctx, origin, tag):
            pg = ctx.new_page()
            reqs: list[str] = []
            pg.on('pageerror', lambda e: errors.append(f'{tag}: {e}'))
            pg.on('request', lambda r: reqs.append(r.url))
            pg.goto(f'{origin}/index.html#/works')
            return pg, reqs

        def wait_tracks(pg, what, timeout=8000):
            try:
                pg.wait_for_function("() => { const ol = document.querySelector('.tracks'); return ol && !ol.hasAttribute('aria-busy'); }", timeout=timeout)
                return True
            except Exception:
                fail(f'{what} 等了 {timeout // 1000} 秒，曲目区域还在「读取中」')
                return False

        def state(pg):
            return pg.evaluate(STATE_JS)

        def click_play(pg, i, origin, reqs):
            """点曲目单第 i 首的播放，返回 (audio.src 的站内路径, 这次点击触发的 play() 次数, 网络上请求过的 mp3 站内路径)。"""
            before = pg.evaluate('() => window.__plays.length')
            seen = len(reqs)
            try:
                pg.click(f'.tracks .track-play[data-play="{i}"]', timeout=3000)
                pg.wait_for_function(f'() => window.__plays.length > {before}', timeout=3000)
            except Exception:
                return None, 0, []
            pg.wait_for_timeout(600)
            plays = pg.evaluate('() => window.__plays')[before:]
            mp3 = [urlparse(u).path.lstrip('/') for u in reqs[seen:] if urlparse(u).path.endswith('.mp3')]
            return urlparse(plays[-1]).path.lstrip('/'), len(plays), mp3

        # ---------- 先探一下：无头浏览器能不能真放出来 ----------
        ctx = new_ctx(main_srv.origin)
        pg, reqs = open_works(ctx, main_srv.origin, 'probe')
        if wait_tracks(pg, 'probe'):
            pg.click('.tracks .track-play[data-play="0"]')
            try:
                pg.wait_for_function("() => window.__sounding() === 1 && document.querySelector('.track-play[data-play=\"0\"]').getAttribute('aria-pressed') === 'true'", timeout=4000)
                pg.wait_for_timeout(800)
                stub = pg.evaluate("() => window.__sounding() !== 1")
            except Exception:
                stub = True
        ctx.close()
        print('音频：' + ('无头浏览器放不出来，替身 play / pause / paused；mp3 以 audio.src 为准' if stub else '真实播放（audio 元素真的在放），mp3 同时以网络请求为准'))

        # ================= W1 =================
        print('\n===== W1 曲目与清单逐项相等 =====')
        main_srv.delay['/rapstar/index.html'] = 1.5
        ctx = new_ctx(main_srv.origin)
        pg, reqs = open_works(ctx, main_srv.origin, 'W1')
        pg.wait_for_timeout(500)
        early = pg.evaluate("""() => ({ title: (document.querySelector('.stage .mega') || {}).textContent,
            facts: document.querySelectorAll('.fact-list li').length,
            btns: document.querySelectorAll('.stage-act a.btn').length,
            busy: !!document.querySelector('.tracks[aria-busy]'),
            tracks: document.querySelectorAll('.tracks .track').length })""")
        check(early['title'] == 'Rapstar' and early['facts'] == 3 and early['btns'] == 2 and early['busy'] and early['tracks'] == 0,
              f'W1 首屏不等清单：清单还在路上（拖慢 1.5 秒）时骨架已出来（{early}）')
        main_srv.delay.clear()
        if wait_tracks(pg, 'W1'):
            st = state(pg)
            check([t['name'] for t in st['tracks']] == names, f'W1 曲目单 {len(st["tracks"])} 项，歌名与顺序 = TRACKS（{[t["name"] for t in st["tracks"]]}）')
            check([t['name'] for t in st['setlist']] == names, f'W1 大号歌名列表 {len(st["setlist"])} 项，歌名与顺序 = TRACKS（{[t["name"] for t in st["setlist"]]}）')
            want_artist = [t.get('artist', '') for t in tracks]
            check([t['artist'] for t in st['tracks']] == want_artist and [t['artist'] for t in st['setlist']] == want_artist,
                  f'W1 两处小字都是 artist（{[t["artist"] for t in st["tracks"]]}）')
            check([t['play'] for t in st['tracks']] == [str(i) for i in range(n)], 'W1 曲目单 data-play 依次是 0..N-1')
            d = st['disc'] or {}
            check(d.get('play') == '0' and (d.get('label') or '').endswith(' ' + names[0]) and not d.get('disabled'),
                  f'W1 唱片按钮 data-play=0，对应清单第一首（{d}）')
        ctx.close()

        # ================= W2 =================
        print('\n===== W2 歌词页链接与音频地址 =====')
        ctx = new_ctx(main_srv.origin)
        pg, reqs = open_works(ctx, main_srv.origin, 'W2')
        if wait_tracks(pg, 'W2'):
            st = state(pg)
            for i, t in enumerate(tracks):
                href = st['tracks'][i]['href'] if i < len(st['tracks']) else None
                check(href == f'{main_srv.origin}/rapstar/{t["url"]}', f'W2 [{t["name"]}] 歌词页链接 → {href}（要 rapstar/{t["url"]}）')
            for i, t in enumerate(tracks):
                want = page_audio(root, t['url'])
                if t['id'] in NAMED:
                    check(want == NAMED[t['id']], f'W2 [{t["name"]}] 作品页 <audio src> 解析为 {want}（合同写明应是 {NAMED[t["id"]]}）')
                src, calls, mp3 = click_play(pg, i, main_srv.origin, reqs)
                check(src == want and calls == 1, f'W2 [{t["name"]}] 点播放：audio.src = {src}，play() {calls} 次（要 {want}，1 次）')
                if not stub:
                    check(mp3 and all(m == want for m in mp3), f'W2 [{t["name"]}] 网络上真的请求了 {mp3}（要 {want}）')
                now = state(pg)
                check(now['pressed'] == [str(i)] and t['name'] in (now['now'] or ''), f'W2 [{t["name"]}] 正在播放提示：{now["now"]!r}，按下的按钮 {now["pressed"]}')
            missing = [k for k in NAMED if k not in {t['id'] for t in tracks}]
            check(not missing, f'W2 小熊、Baby 都在清单里{"，缺：" + str(missing) if missing else ""}')
        ctx.close()

        # ================= W5 =================
        print('\n===== W5 来回切换 =====')
        ctx = new_ctx(main_srv.origin)
        pg, reqs = open_works(ctx, main_srv.origin, 'W5')
        if wait_tracks(pg, 'W5'):
            for k in range(3):
                pg.evaluate("() => { location.hash = '#/articles'; }")
                pg.wait_for_function("() => document.documentElement.getAttribute('data-route') === 'articles'")
                pg.wait_for_timeout(300)
                pg.evaluate("() => { location.hash = '#/works'; }")
                pg.wait_for_function("() => document.documentElement.getAttribute('data-route') === 'works'")
                wait_tracks(pg, f'W5 第 {k + 1} 次回来')
                pg.wait_for_timeout(300)
                st = state(pg)
                check([t['name'] for t in st['tracks']] == names and len(st['setlist']) == n,
                      f'W5 第 {k + 1} 次回来：曲目单 {len(st["tracks"])} 项、歌名列表 {len(st["setlist"])} 项')
            paths = [urlparse(u).path for u in reqs]
            idx = paths.count('/rapstar/index.html')
            pages = {t['url']: paths.count('/rapstar/' + t['url']) for t in tracks}
            check(idx == 1 and all(v == 1 for v in pages.values()), f'W5 来回 3 次：rapstar/index.html 请求 {idx} 次、各作品页 {pages}（都应是 1）')
            j = 1 if n > 1 else 0
            src, calls, _ = click_play(pg, j, main_srv.origin, reqs)
            pg.wait_for_timeout(300)
            r = pg.evaluate('() => [window.__sounding(), window.__media.length]')
            st = state(pg)
            check(calls == 1 and r[0] == 1 and st['pressed'] == [str(j)], f'W5 点第 {j + 1} 首：play() {calls} 次，正在响的 audio {r[0]} 个（共 {r[1]} 个），按下的按钮 {st["pressed"]}')
            if n > 1:
                src, calls, _ = click_play(pg, 0, main_srv.origin, reqs)
                pg.wait_for_timeout(300)
                r = pg.evaluate('() => [window.__sounding(), window.__media.length]')
                check(calls == 1 and r == [1, 1], f'W5 换到第 1 首：play() {calls} 次，正在响的 audio {r[0]} 个，用过的 audio 元素 {r[1]} 个')
                before = pg.evaluate('() => window.__plays.length')
                pg.click('.tracks .track-play[data-play="0"]')
                pg.wait_for_timeout(400)
                r = pg.evaluate(f'() => [window.__sounding(), window.__plays.length - {before}]')
                st = state(pg)
                check(r == [0, 0] and st['pressed'] == [], f'W5 再点同一首就停：正在响 {r[0]} 个、多出的 play() {r[1]} 次、按下的按钮 {st["pressed"]}')
        ctx.close()

        # ================= W6 =================
        print('\n===== W6 截图 =====')
        for name, (w, h, mobile) in {'desktop-1280x800': (1280, 800, False), 'mobile-390x844': (390, 844, True)}.items():
            ctx = new_ctx(main_srv.origin, w, h, mobile)
            pg, reqs = open_works(ctx, main_srv.origin, f'W6 {name}')
            if wait_tracks(pg, f'W6 {name}'):
                sh = pg.evaluate('() => document.scrollingElement.scrollHeight')
                for y in range(0, sh, h // 2):  # 滚一遍，让 .rv 渐显都触发
                    pg.evaluate(f'() => window.scrollTo(0, {y})')
                    pg.wait_for_timeout(120)
                pg.evaluate('() => window.scrollTo(0, 0)')
                pg.wait_for_timeout(900)
                full = shots / f'works-{name}-full.png'
                pg.screenshot(path=str(full), full_page=True)
                pg.eval_on_selector('.tracks', "e => e.scrollIntoView({block: 'center'})")
                pg.wait_for_timeout(500)
                part = shots / f'works-{name}.png'
                pg.screenshot(path=str(part))
                st = state(pg)
                vis = pg.evaluate("""() => Array.from(document.querySelectorAll('.tracks .track')).filter(li => {
                    const r = li.getBoundingClientRect(); return r.width > 0 && r.top >= 0 && r.bottom <= innerHeight; }).length""")
                check(full.is_file() and part.is_file() and len(st['tracks']) == n and vis == n,
                      f'W6 {name}：截图 {part.name} / {full.name}，曲目单 {len(st["tracks"])} 项、截图视口里完整可见 {vis} 项')
            ctx.close()
        main_srv.close()

        # ================= W3 / W4：临时副本 =================
        tmp = Path(tempfile.mkdtemp(prefix='works_check_'))
        copy = tmp / 'repo'
        shutil.copytree(root, copy, ignore=shutil.ignore_patterns('.git', 'media', 'evidence', 'node_modules'))
        cp_index = copy / 'rapstar' / 'index.html'
        orig_line = TRACKS_RE.search(cp_index.read_text(encoding='utf-8')).group(2)
        srv = Server(copy)
        try:
            print('\n===== W3 副本里加一首假歌 =====')
            write_tracks_line(copy, json.dumps(tracks + [FAKE], ensure_ascii=False))
            (copy / 'rapstar' / FAKE['url']).write_text(
                f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>{FAKE["name"]}</title></head>'
                f'<body><h1>{FAKE["name"]}</h1><audio id="audio" src="{FAKE_MP3}" preload="metadata"></audio></body></html>\n', encoding='utf-8')
            shutil.copyfile(root / NAMED['xiaoxiong-sayyes'], copy / 'rapstar' / FAKE_MP3)
            check([t['name'] for t in read_tracks(copy)] == names + [FAKE['name']], f'W3 副本的 TRACKS 已改成 {n + 1} 首（原仓库没动）')
            ctx = new_ctx(srv.origin)
            pg, reqs = open_works(ctx, srv.origin, 'W3')
            if wait_tracks(pg, 'W3'):
                st = state(pg)
                got = [t['name'] for t in st['tracks']]
                check(got == names + [FAKE['name']] and [t['name'] for t in st['setlist']] == got,
                      f'W3 作品页变成 {len(got)} 项，最后一项是假歌（{got}）')
                last = st['tracks'][-1] if st['tracks'] else {}
                check(last.get('href') == f'{srv.origin}/rapstar/{FAKE["url"]}' and last.get('disabled') is False,
                      f'W3 假歌的歌词页链接 {last.get("href")}，播放按钮可点')
                src, calls, mp3 = click_play(pg, n, srv.origin, reqs)
                check(src == 'rapstar/' + FAKE_MP3 and calls == 1 and (stub or (mp3 and set(mp3) == {'rapstar/' + FAKE_MP3})),
                      f'W3 点假歌：audio.src = {src}、网络请求 {mp3}（要 rapstar/{FAKE_MP3}）')
            ctx.close()

            print('\n===== W4 副本里读不到清单 =====')
            broken = {
                '删掉 TRACKS 那一行': None,
                'TRACKS 是空数组': '[]',
                'TRACKS 不是合法 JSON': orig_line[:-7],
            }
            for k, (label, line) in enumerate(broken.items()):
                cp_index.write_text(index_before.decode('utf-8'), encoding='utf-8')
                write_tracks_line(copy, line)
                txt = cp_index.read_text(encoding='utf-8')
                if line is None:
                    check('TRACKS = [' not in txt and 'const TRACKS' not in txt, f'W4 [{label}] 副本里那一行真的没了')
                ctx = new_ctx(srv.origin, 390, 844, True)
                before_err = len(errors)
                pg, reqs = open_works(ctx, srv.origin, f'W4 {label}')
                st = None
                if wait_tracks(pg, f'W4 [{label}]'):
                    pg.wait_for_timeout(300)
                    st = state(pg)
                    leaked = [x for x in names + ['Payphone', 'Baby'] if x in st['tracksText'] or x in st['setlistText']]
                    check('曲目没读出来' in st['tracksText'] and not st['tracks'] and not st['setlist'] and not leaked,
                          f'W4 [{label}] 曲目区域：{st["tracksText"]!r}，曲目 {len(st["tracks"])} 项，没有出现旧曲目{"（出现了 " + str(leaked) + "）" if leaked else ""}')
                    check(any(h in ('#/works/rapstar', 'rapstar/', './rapstar/') for h, _ in st['enterLinks']),
                          f'W4 [{label}] 旁边有进入 Rapstar 的链接（{st["enterLinks"]}）')
                    check(st['disc'] and st['disc']['disabled'], f'W4 [{label}] 唱片按钮禁用（没东西可放）')
                    if k == 0:
                        pg.eval_on_selector('.tracks', "e => e.scrollIntoView({block: 'center'})")
                        pg.wait_for_timeout(400)
                        pg.screenshot(path=str(shots / 'works-error-mobile-390x844.png'))
                        pg.click('[data-lang-toggle]')
                        wait_tracks(pg, f'W4 [{label}] 切英文')
                        pg.wait_for_timeout(300)
                        en = state(pg)['tracksText']
                        check("Couldn't load the track list" in en, f'W4 [{label}] 英文：{en!r}')
                new_err = errors[before_err:]
                check(not new_err, f'W4 [{label}] 没有未捕获异常{"：" + str(new_err[:3]) if new_err else ""}')
                if k == 0 and st and st['enterLinks']:
                    # 副本里的 Rapstar 首页自己也少了 TRACKS，进 iframe 后它自己的脚本会报错：那是故意弄坏的页面，不算作品页的
                    pg.click('.tracks a[href="#/works/rapstar"]')
                    pg.wait_for_timeout(300)
                    fr = pg.evaluate("() => [location.hash, (document.querySelector('.frame iframe') || {}).src || '']")
                    check(fr[0] == '#/works/rapstar' and fr[1].endswith('/rapstar/'), f'W4 [{label}] 点那个链接进到站内 Rapstar（{fr}）')
                ctx.close()
                del errors[before_err + len(new_err):]

            print('\n===== W4 某一首读不到音频 =====')
            cp_index.write_text(index_before.decode('utf-8'), encoding='utf-8')
            vic = 1 if n > 1 else 0
            vic_page = copy / 'rapstar' / tracks[vic]['url']
            vic_page.write_text(re.sub(r'(<audio\b[^>]*?)\s+src\s*=\s*"[^"]*"', r'\1', vic_page.read_text(encoding='utf-8'), count=1), encoding='utf-8')
            check(page_audio(copy, tracks[vic]['url']) is None, f'W4 副本里 {tracks[vic]["url"]} 的 <audio src> 已去掉')
            ctx = new_ctx(srv.origin)
            before_err = len(errors)
            pg, reqs = open_works(ctx, srv.origin, 'W4 no-audio')
            if wait_tracks(pg, 'W4 no-audio'):
                st = state(pg)
                dis = [t['disabled'] for t in st['tracks']]
                sdis = [t['disabled'] for t in st['setlist']]
                want = [i == vic for i in range(n)]
                check([t['name'] for t in st['tracks']] == names and dis == want and sdis == want,
                      f'W4 只有《{tracks[vic]["name"]}》的播放按钮禁用（曲目单 {dis}，歌名列表 {sdis}）')
                other = 0 if vic != 0 else None
                if other is not None:
                    src, calls, _ = click_play(pg, other, srv.origin, reqs)
                    check(src == page_audio(copy, tracks[other]['url']) and calls == 1, f'W4 其余照常：点《{tracks[other]["name"]}》放的是 {src}')
            new_err = errors[before_err:]
            check(not new_err, f'W4 某首读不到音频时没有未捕获异常{"：" + str(new_err[:3]) if new_err else ""}')
            ctx.close()
        finally:
            srv.close()
            shutil.rmtree(tmp, ignore_errors=True)
        br.close()

    check((root / 'rapstar' / 'index.html').read_bytes() == index_before, '原仓库 rapstar/index.html 一个字节都没动（反向检查只改副本）')
    check(not errors, f'整轮没有未捕获异常{"：" + str(errors[:3]) if errors else ""}')
    if stub:
        print('\n注意：无头浏览器放不出声音，play / pause / paused 是替身；mp3 以 audio.src 为准')
    print(f'\n{len(failures)} failure(s)')
    for f in failures:
        print('  ✗', f)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
