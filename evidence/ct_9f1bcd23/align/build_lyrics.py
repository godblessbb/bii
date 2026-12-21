"""生成 rapstar/data/<slug>.lyrics.json（作品页的逐字歌词）。

用法：python3 -I build_lyrics.py <仓库根>

- 小熊：原样从 AnyBeats 工程（xiaoxiong_sayyes.project.json，本目录有一份拷贝）换算：
  秒 = (全曲小节序号 × 192 + tick) ÷ ticksPerBeat × 60 ÷ bpm + offsetMs ÷ 1000，一小节一行（和 AnyBeats 录音页一样），
  每个字带 beat（全曲第几拍）供页面按拍分团；段落名取工程里的 label。
- Baby / Payphone：权威歌词（baby.lyrics.txt / payphone.lyrics.txt）对 faster_whisper 逐词时间（align_words.py），
  再吸到人声起音上（refine_onsets.py）→ *.aligned.json；这里再叠上人工看频谱图后的修正（MANUAL），
  并保证同一首里词的起点严格递增（相邻至少 50 ms）。
"""
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIN_GAP = 0.05

# 人工核对（看 evidence 目录 align_payphone/*.png 的频谱 + 起音点）后改的词起点：{(行号, 词号): 秒}，行号 / 词号从 0 起
MANUAL = {
    'payphone-cover': {
        # 「Man, fuck that shit」：whisper 整段没认出来（只在单独切出 2.9–5.4 秒时认出），四个音节的起音在 3.22 / 3.48 / 3.76 / 4.03
        (0, 0): 3.22, (0, 1): 3.48, (0, 2): 3.76, (0, 3): 4.03,
        # 「I'll」：4.50 处还是静音，人声 4.56 起
        (1, 0): 4.56,
        # 「Made」：whisper 给的 8.58 落在上一句「nothing」的尾巴上，下一个人声起音在 8.93
        (4, 0): 8.93,
        # 「And」：10.74 还在「stunning」里，「stunning」之后的起音在 11.12
        (6, 0): 11.12,
        # 「Telling」：12.96 是「button」的尾音，12.95–13.25 静音，13.30 起唱
        (7, 0): 13.30,
        # 「Wiz like go」：30.4–31.0 静音，31.02 起唱
        (19, 0): 31.02, (19, 1): 31.18, (19, 2): 31.33,
    },
    'baby-cover': {
        # 「love」：4.12–4.33 是这个字（4.34 已经是字后的静音）；「There」：静音之后 4.52 起唱（看 evidence 目录 align_baby/zoom_*.png）
        (1, 8): 4.12, (2, 0): 4.52,
        # 「pound」：16.95–17.28 这一长音才是它（whisper 给的 17.26 在尾巴上）；「And」：17.30–17.38 静音后 17.40 起唱
        (8, 4): 16.95, (9, 0): 17.40,
        # 「'Cause」：25.40 就起唱了（25.42 的起音），whisper 的 25.50 晚了一点
        (13, 0): 25.42,
    },
}

SONGS = {
    'baby-cover': {
        'title': 'Baby Cover',
        'section': 'Rap · Ludacris verse',
        'lyrics_sources': [
            'https://lrclib.net/api/search?artist_name=Justin%20Bieber&track_name=Baby (14 album entries, e.g. My World 2.0 id 1151679)',
            'https://stlyrics.org/songs/j/justinbieber35573/baby1676424.html',
            'https://www.lyrics.my/artists/justin-bieber/lyrics/baby-feat-ludacris',
            'https://lyrics.kushik.com/justin-bieber-and-ludacris-baby',
        ],
        'timing': 'faster_whisper (small) word timestamps on the dry vocal (vocal.wav, shifted by lags.npy to the mix), snapped to vocal onsets, checked by hand against spectrograms',
    },
    'payphone-cover': {
        'title': 'Payphone (Wiz Khalifa Verse Cover)',
        'section': 'Rap · Wiz Khalifa verse',
        'lyrics_sources': [
            'https://lrclib.net/api/search?artist_name=Maroon%205&track_name=Payphone (20 album entries, e.g. Overexposed (Deluxe Edition) id 4829459)',
            'https://en.tab4u.com/lyrics/songs/6247_Maroon_5_and_WIZ_KHALIFA_-_Payphone.html',
            'https://999thepoint.com/maroon-5-payphone-feat-wiz-khalifa-lyrics-and-video/',
        ],
        'timing': 'faster_whisper (small) word timestamps on the released mp3, snapped to onsets, line starts corrected by hand against spectrograms',
    },
}


def english(slug):
    meta = SONGS[slug]
    src = 'baby' if slug == 'baby-cover' else 'payphone'
    aligned = json.load(open(HERE / f'{src}.aligned.json'))
    for (li, wi), t in MANUAL[slug].items():
        aligned[li]['words'][wi]['start'] = t
    words = [w for l in aligned for w in l['words']]
    for i in range(1, len(words)):
        if words[i]['start'] < words[i - 1]['start'] + MIN_GAP:
            words[i]['start'] = round(words[i - 1]['start'] + MIN_GAP, 3)
    for i, w in enumerate(words):
        nxt = words[i + 1]['start'] if i + 1 < len(words) else w['end']
        end = min(w['end'], nxt) if w['end'] - w['start'] >= 0.06 else nxt  # 起点被人工挪到原终点之后：唱到下一个词
        w['dur'] = round(max(0.06, end - w['start']), 3)
    lines = []
    for i, l in enumerate(aligned):
        line = {'words': [{'text': w['text'], 'start': round(w['start'], 3), 'dur': w['dur']} for w in l['words']]}
        if i == 0:
            line = {'section': meta['section'], **line}
        lines.append(line)
    return {
        'version': 1,
        'title': meta['title'],
        'lang': 'en',
        'lyrics_sources': meta['lyrics_sources'],
        'timing': meta['timing'],
        'lines': lines,
    }


def xiaoxiong():
    p = json.load(open(HERE / 'xiaoxiong_sayyes.project.json'))
    tpb, bpm, off = p['ticksPerBeat'], p['bpm'], p['offsetMs'] / 1000
    beats_per_bar = int(p['timeSignature'].split('/')[0])
    tpbar = tpb * beats_per_bar
    sec = lambda tick: off + tick / tpb * 60 / bpm
    lines, g = [], 0
    for s in p['sections']:
        first = True
        for b in s['bars']:
            ws = sorted((w for w in b['words'] if w.get('text')), key=lambda w: w['tick'])
            if ws:
                line = {'words': [{'text': w['text'], 'start': round(sec(g * tpbar + w['tick']), 4),
                                   'dur': round(sec(w['len']) - off, 4), 'beat': (g * tpbar + w['tick']) // tpb} for w in ws]}
                if first:
                    line = {'section': s['label'], **line}
                    first = False
                lines.append(line)
            g += 1
    return {
        'version': 1,
        'title': '关于小熊 × Say Yes',
        'lang': 'zh',
        'timing': f'AnyBeats grid from {p["name"]}: bpm {bpm}, offsetMs {p["offsetMs"]}, ticksPerBeat {tpb}, one line per bar (bar n starts at (n-1)*{beats_per_bar} beats)',
        'lines': lines,
    }


def main():
    root = Path(sys.argv[1]).resolve()
    out = root / 'rapstar' / 'data'
    out.mkdir(parents=True, exist_ok=True)
    for slug, data in [('xiaoxiong-sayyes', xiaoxiong()), ('baby-cover', english('baby-cover')), ('payphone-cover', english('payphone-cover'))]:
        f = out / f'{slug}.lyrics.json'
        f.write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f.relative_to(root), len(data['lines']), 'lines', sum(len(l['words']) for l in data['lines']), 'words')


if __name__ == '__main__':
    main()
