"""生成 rapstar/<slug>.html（三首作品页共用一个模板：head 里的 OG / JSON-LD 各写各的，正文全一样，歌词在 data/<slug>.lyrics.json）。

用法：python3 -I make_pages.py <仓库根>
以后加新歌：在 SONGS 里加一项、放好 <slug>.mp3 / <slug>-card.png / data/<slug>.lyrics.json，再跑一遍。
"""
import html, json, sys
from pathlib import Path

SITE = 'https://datode.com/rapstar/'
SONGS = [
    dict(slug='yequ-remix', title='夜曲 × 玫瑰花的葬礼 × 短发女孩', audio='yequ-remix.mp3', date='2026-12-23', lyrics_lang='zh',
         desc='夜曲 × 玫瑰花的葬礼 × 短发女孩 的 remix rap。04bot · Personal Mix.',
         sub='04bot · Personal Mix · Remix',
         # 长标题只在「×」前折行，不在词中间折（手机竖屏）
         h1='<span style="white-space:nowrap">夜曲 × 玫瑰花的葬礼</span> <span style="white-space:nowrap">× 短发女孩</span>'),
    dict(slug='xiaoxiong-sayyes', title='关于小熊 × Say Yes', audio='xiaoxiong-sayyes.mp3', date='2026-12-21', lyrics_lang='zh',
         desc='关于小熊 × Say Yes 的 remix rap。04bot · Personal Mix.',
         sub='04bot · Personal Mix · Remix'),
    dict(slug='payphone-cover', title='Payphone (Wiz Khalifa Verse Cover)', audio='payphone-cover.mp3', date='2026-05-16', lyrics_lang='en',
         desc="A personal cover of Wiz Khalifa's verse from Maroon 5's Payphone. 04bot · Personal Mix.",
         sub='04bot · Personal Mix · 翻唱 Maroon 5《Payphone》Wiz Khalifa 段'),
    dict(slug='baby-cover', title='Baby Cover', audio='baby-cover11.mp3', date='2025-05-07', lyrics_lang='en',
         desc='A personal cover. 04bot · Personal Mix.',
         sub='04bot · Personal Mix · 翻唱 Justin Bieber《Baby》Ludacris 段'),
]

PAGE = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <!-- Google tag (gtag.js) -->
    <script async src="https://www.googletagmanager.com/gtag/js?id=G-7DEXQT23DE"></script>
    <script>
      window.dataLayer = window.dataLayer || [];
      function gtag(){{dataLayer.push(arguments);}}
      gtag('js', new Date());
      gtag('config', 'G-7DEXQT23DE');
    </script>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#efefec" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#141414" media="(prefers-color-scheme: dark)">
<title>{title}</title>
<meta name="description" content="{desc}">

<!-- Open Graph (WeChat / Facebook / iMessage / LinkedIn) -->
<meta property="og:type" content="music.song">
<meta property="og:site_name" content="Rapstar · 04bot">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{site}{slug}.html">
<meta property="og:image" content="{site}{slug}-card.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{title}">
<meta property="og:audio" content="{site}{audio}">
<meta property="og:audio:type" content="audio/mpeg">

<!-- Twitter Card -->
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<meta name="twitter:image" content="{site}{slug}-card.png">

<link rel="icon" type="image/png" sizes="32x32" href="/rapstar/favicon-32.png">
<link rel="icon" type="image/png" sizes="192x192" href="/rapstar/favicon-192.png">
<link rel="apple-touch-icon" sizes="180x180" href="/rapstar/apple-touch-icon.png">

<!-- Schema.org MusicRecording -->
<script type="application/ld+json">
{ld}
</script>
<link rel="stylesheet" href="assets/lyric-page.css">
</head>
<body data-slug="{slug}" data-title="{title}" data-card="{slug}-card.png" data-lyrics="data/{slug}.lyrics.json">
  <header class="top">
    <a href="/rapstar/" class="back-link round" aria-label="返回曲目列表">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="15 18 9 12 15 6"/>
      </svg>
    </a>
    <div class="title">
      <h1>{h1}</h1>
      <p>{sub}</p>
    </div>
  </header>

  <main class="stage" id="stage" data-lang="{lyrics_lang}" aria-label="歌词">
    <div class="scroller" id="scroller">
      <div class="pad"></div>
      <div class="col" id="lyrics" lang="{lyrics_html_lang}"></div>
      <div class="pad"></div>
    </div>
    <div class="countdown" id="countdown" aria-hidden="true" hidden></div>
  </main>

  <div class="dock-wrap">
    <div class="dock" role="group" aria-label="播放">
      <button class="play" id="playBtn" type="button" aria-label="播放">
        <svg viewBox="0 0 24 24" fill="currentColor"><path id="playIcon" d="M8 5v14l11-7z"/></svg>
      </button>
      <div class="song">
        <div class="song-h"><b>{title}</b><span>04bot</span></div>
        <div class="prog">
          <span id="currentTime">0:00</span>
          <div class="progress-bar" id="progressBar" role="slider" tabindex="0" aria-label="播放进度"
               aria-valuemin="0" aria-valuemax="0" aria-valuenow="0" aria-valuetext="0:00 / 0:00">
            <div class="progress-track"><div class="progress-fill" id="progressFill"></div></div>
          </div>
          <span id="totalTime">0:00</span>
        </div>
      </div>
    </div>
  </div>

  <audio id="audio" src="{audio}" preload="metadata"></audio>
<script src="assets/lyric-page.js"></script>
</body>
</html>
'''


def main():
    root = Path(sys.argv[1]).resolve()
    for s in SONGS:
        ld = {
            '@context': 'https://schema.org',
            '@type': 'MusicRecording',
            'name': s['title'],
            'byArtist': {'@type': 'Person', 'name': '04bot'},
            'inAlbum': {'@type': 'MusicAlbum', 'name': 'Personal Mix'},
            'image': f"{SITE}{s['slug']}-card.png",
            'url': f"{SITE}{s['slug']}.html",
            'audio': f"{SITE}{s['audio']}",
            'datePublished': s['date'],
        }
        e = {k: html.escape(v, quote=True) for k, v in s.items() if k != 'h1'}
        e['h1'] = s.get('h1') or e['title']
        out = PAGE.format(site=SITE, ld=json.dumps(ld, ensure_ascii=False, indent=2),
                          lyrics_html_lang='zh-CN' if s['lyrics_lang'] == 'zh' else 'en', **e)
        (root / 'rapstar' / f"{s['slug']}.html").write_text(out, encoding='utf-8')
        print('rapstar/' + s['slug'] + '.html', len(out))


if __name__ == '__main__':
    main()
