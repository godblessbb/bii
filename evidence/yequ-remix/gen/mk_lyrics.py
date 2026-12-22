import json, sys
p = json.load(open(sys.argv[1])); out = sys.argv[2]
bpm, tpb = p['bpm'], p['ticksPerBeat']; assert p['offsetMs'] == 0 and tpb == 48
BPB = tpb * 4
# 按原歌词断句；手机竖屏放不下的句子在语义停顿处再拆一次（与小熊页同一规则）
SECS = [
 ('Rap 1 · 许嵩《玫瑰花的葬礼》', ['离开你一百个星期','我回到了这里','寻找我们','爱过的证据','没有人愿意提起','玫瑰花它的过去','今天这里的主题','我把它叫作回忆','我知道爱情这东西','它没什么道理','过去我和你在一起','是我太叛逆','现在只剩我自己','偷偷的想你']),
 ('Rap 2 · 周杰伦《夜曲》', ['啊','乌云开始遮蔽','夜色不干净','公园里','葬礼的回音','在漫天飞行','送你的白色玫瑰','在纯黑的环境凋零','乌鸦在树枝上','诡异的很安静','静静听','我黑色的大衣','想温暖你','日渐冰冷的回忆','走过的','走过的生命','啊','四周弥漫雾气','我在空旷的墓地','老去后还爱你']),
 ('副歌位 · 短发女孩（猴小哥）', ['她留短发淡的妆','身上茉莉花的香','她总喜欢嘴角上扬','她是我的白月光','她总是','盲目付出真心','在感情中受了伤','她流过太多眼泪','凝结在眼角冻了霜','她很厌倦世俗','所以她','最讨厌烟酒味','我最难过的是','看到她','为了别人流眼泪','她眼眶有了黑眼圈','今晚能不能早点睡','只要她能开心','其他事情','全都无所谓']),
]
words = []  # 全曲按时间
bar = 0
for s in p['sections']:
    for b in s['bars']:
        bar += 1
        for w in b.get('words', []):
            g = (bar - 1) * BPB + w['tick']
            words.append(dict(text=w['text'], g=g, len=w['len'], bar=bar, sec=s['label']))
words.sort(key=lambda w: w['g'])
assert all(w['text'] for w in words)
sec = lambda x: round(x / tpb * 60 / bpm, 4)
lines = []; i = 0
for label, sents in SECS:
    first = True
    for st in sents:
        ws = words[i:i + len(st)]; i += len(st)
        assert ''.join(w['text'] for w in ws) == st, (st, ''.join(w['text'] for w in ws))
        ln = {}
        if first: ln['section'] = label; first = False
        ln['words'] = [dict(text=w['text'], start=sec(w['g']), dur=sec(w['len']), beat=w['g'] // tpb) for w in ws]
        lines.append(ln)
assert i == len(words), (i, len(words))
# 段落名挂在哪一行：报告每段第一个字在工程里属于哪段
for label, sents in SECS:
    pass
d = dict(version=1, title='夜曲 × 玫瑰花的葬礼 × 短发女孩', lang='zh',
  timing=f"AnyBeats grid from {p['name']}: bpm {bpm}, offsetMs 0, ticksPerBeat {tpb}; word times are converted from the project grid (bar n starts at (n-1)*4 beats; sec = ((n-1)*192 + tick) / 48 * 60 / {bpm}); the exported mix starts at project time 0 (cross-correlation with the backing: 0 samples); lines follow the original lyrics' phrasing (the project has no sentence-end marks yet), a phrase that wraps on a 360–390px phone is split once more at its natural pause; the pickup 「她留短」 (bar 18) opens the hook line",
  lines=lines)
json.dump(d, open(out, 'w'), ensure_ascii=False, indent=1)
print(len(lines), 'lines', len(words), 'words', 'last end', lines[-1]['words'][-1]['start'] + lines[-1]['words'][-1]['dur'])
for l in lines: print(l.get('section',''), ''.join(w['text'] for w in l['words']), l['words'][0]['start'])
