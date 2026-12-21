"""把权威歌词（每行一句）对到 faster_whisper 的逐词时间上。

用法：python -I align_words.py <歌词.txt> <whisper词.json> <输出.json> [--shift 秒]
whisper 词 json 是 [{"w","s","e","p"}...]（faster_whisper word_timestamps，未加 prompt 的那一遍）。
--shift：把 whisper 时间整体平移到成品时间轴（Baby 干声 → 成品 = −lags[1]/48000）。
做法：词规范化（小写、去标点、数字读法）后用 difflib 做序列对齐；对上的词直接用 whisper 的起止；
对不上的一段（替换 / 漏识别）按字母数把前后已知时间之间的空档平分。输出每行每词 {text,start,end,src}，src=asr/interp。
"""
import difflib, json, re, sys

NUM = {'13': 'thirteen'}

def norm(w):
    w = w.lower().replace('’', "'")
    w = NUM.get(re.sub(r'[^0-9]', '', w), w) if re.fullmatch(r'\W*\d+\W*', w) else w
    w = re.sub(r"[^a-z0-9']", '', w).strip("'")
    w = re.sub(r"in'?$", 'ing', w) if w.endswith("in'") or w.endswith('in') and w[:-2] + 'ing' != w else w
    return w

def main():
    txt, asr, out = sys.argv[1], sys.argv[2], sys.argv[3]
    shift = float(sys.argv[sys.argv.index('--shift') + 1]) if '--shift' in sys.argv else 0.0
    lines = [l.strip() for l in open(txt, encoding='utf-8') if l.strip() and not l.startswith('#')]
    ref = [(li, w) for li, l in enumerate(lines) for w in l.split()]
    hyp = []
    for h in json.load(open(asr)):
        for part in h['w'].split():
            hyp.append(dict(h, w=part, s=h['s'] + shift, e=h['e'] + shift))
    a = [norm(w) for _, w in ref]
    b = [norm(h['w']) for h in hyp]
    times = [None] * len(ref)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal' or (tag == 'replace' and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                h = hyp[j1 + k]
                times[i1 + k] = (h['s'], h['e'], 'asr' if tag == 'equal' else 'asr~' + h['w'])
        elif tag == 'replace' and j2 > j1:
            s, e = hyp[j1]['s'], hyp[j2 - 1]['e']
            n = sum(len(w) for _, w in ref[i1:i2]); acc = 0
            for k in range(i1, i2):
                L = len(ref[k][1])
                times[k] = (s + (e - s) * acc / n, s + (e - s) * (acc + L) / n, 'interp:' + ' '.join(h['w'] for h in hyp[j1:j2]))
                acc += L
    # 剩下没时间的（漏识别）：在前后已知词之间按字母数平分
    i = 0
    while i < len(ref):
        if times[i] is None:
            j = i
            while j < len(ref) and times[j] is None: j += 1
            s = times[i - 1][1] if i else (times[j][0] - 0.3 if j < len(ref) else 0)
            e = times[j][0] if j < len(ref) else s + 0.3 * (j - i)
            n = sum(len(ref[k][1]) for k in range(i, j)); acc = 0
            for k in range(i, j):
                L = len(ref[k][1]); times[k] = (s + (e - s) * acc / n, s + (e - s) * (acc + L) / n, 'gap'); acc += L
            i = j
        else:
            i += 1
    res = [{'line': l, 'words': []} for l in lines]
    for (li, w), (s, e, src) in zip(ref, times):
        res[li]['words'].append({'text': w, 'start': round(s, 3), 'end': round(e, 3), 'src': src})
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
    for r in res:
        print(f"{r['words'][0]['start']:6.2f}  {r['line']}")
        print('        ' + ' '.join(f"{x['text']}@{x['start']:.2f}{'' if x['src']=='asr' else '*'}" for x in r['words']))

main()
