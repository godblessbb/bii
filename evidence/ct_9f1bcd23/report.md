# ct_9f1bcd23 · datode.com/rapstar 作品页改成「逐字歌词 + 极简播放条」

## 改了什么

- 三张作品页共用一个模板：`rapstar/assets/lyric-page.css` + `rapstar/assets/lyric-page.js`；每首只有自己的 head（Google tag、OG / twitter 卡片、JSON-LD、favicon）和一份歌词 `rapstar/data/<slug>.lyrics.json`。
  页面由 `evidence/ct_9f1bcd23/gen/make_pages.py` 生成（以后加歌：加一项、放好 mp3 / 卡片 / 歌词 JSON，再跑一遍）。
- 新页 `rapstar/xiaoxiong-sayyes.html`（关于小熊 × Say Yes），新卡片图 `rapstar/xiaoxiong-sayyes-card.png`（仿现有卡片，`gen/make_card.py`），音频 `rapstar/xiaoxiong-sayyes.mp3` = 替身 wav 转的 192 kbps mp3。
- `rapstar/baby-cover.html`、`rapstar/payphone-cover.html` 换成同一个模板；音频文件没换。
- 列表页 `rapstar/index.html`：加上新作品（放第一个），配色改成和作品页同一套（浅灰底、白卡片黑描边；系统深色模式换夜场底色），旧两首照旧能进。
- 验收脚本 `rapstar/_check/check_lyric_pages.py`；`_dev/rapstar_check.py`（旧播放页的探针）只在文件头注明已被新检查取代。

## 视觉：照 AnyBeats 录音页的歌词区

对照截图（同一个小熊工程导入 AnyBeats 最新构建，停在第 11 小节）：
`ref-anybeats-recording-desktop-1280x800.png` / `ref-anybeats-recording-portrait-390x844.png` vs `xiaoxiong-sayyes-desktop-1280x800.png` / `xiaoxiong-sayyes-portrait-390x844.png`（工作区外证据目录 `screenshots_mac/`）。

照搬的：页面底 #efefec、唱过的字 #111、没唱的字 #bdbdb7（夜场 #141414 / #fbfbf8 / #4a4a47），不用透明度；当前行在正中、46px 粗体（手机 30px），上面唱过的行 18px（手机 14px），下面 22px（手机 17px）；
正在唱的字用 background-clip 从左往右填色；同一拍的字连成拍团、拍团之间空开、只在拍团之间换行；换行时整列 320 ms `cubic-bezier(.2,.7,.2,1)` 滑过去；段首倒计时 5 4 3 2 1；
底部白底黑描边胶囊播放条。没搬的：BPM、输入设备、循环、效果、录音键、拍点、音高条、顶部环节切换。

和录音页不同的地方（作品页要的）：整首歌词都在一列里、可以自己上下翻（瀑布流），播放时自动把当前行滚到正中；点任何一行从那一行开始播放。

## 小熊：时间原样从 AnyBeats 工程换算

`xiaoxiong_sayyes.project.json`（拷贝在 `evidence/ct_9f1bcd23/align/`，验收会和原文件逐字节比对）：bpm 95、offsetMs 0、ticksPerBeat 48、4/4。
秒 = (全曲小节序号 × 192 + tick) ÷ 48 × 60 ÷ 95；时长同理用 len 换算。一小节一行（和 AnyBeats 录音页一样），段落名取工程 label：「Rap · 关于小熊」（第 3–18 小节）、「淡出 · 女声」（第 19 小节）；「预备 2 小节」没有词，不出行。第一个字「他」在 5.053 s（= 2 小节 × 4 拍 × 60/95）。
页面、歌词 JSON、共用脚本里都没有写时长：总时长、进度条都从 `audio.duration` 读，换成正式混音不用改任何文件。

## Baby / Payphone 歌词：来源

Genius / AZLyrics / Musixmatch 都拒绝了抓取（403），用的是下面这些能拿到原文的来源，逐句交叉核对；来源之间有出入的地方，按多数来源 + 翻唱实际唱的（干声 / 成品上 whisper 听到的）定：

**Baby（Ludacris 段）**
- https://lrclib.net/api/search?artist_name=Justin%20Bieber&track_name=Baby （14 个专辑条目，例如 My World 2.0 id 1151679 / 3745440）
- https://stlyrics.org/songs/j/justinbieber35573/baby1676424.html
- https://www.lyrics.my/artists/justin-bieber/lyrics/baby-feat-ludacris
- https://lyrics.kushik.com/justin-bieber-and-ludacris-baby

有出入的句：「And nobody came between us or could ever come above」—— lrclib 多数写「or one could」、一条写「nor could」、stlyrics / lyrics.my 写「no one could」、kushik 写「Or could」；whisper 在干声上听到的是「or could ever come above」，取「or could」。
「She made my heart pound / And skip a beat」—— stlyrics / lyrics.my 写「I skip a beat」，lrclib 14 条都是「And skip a beat」，取后者。「She knows」—— lrclib 多数「She know」、1 条和 stlyrics / lyrics.my「She knows」，取「She knows」。

**Payphone（Wiz Khalifa 段）**
- https://lrclib.net/api/search?artist_name=Maroon%205&track_name=Payphone （20 个专辑条目，例如 Overexposed (Deluxe Edition) id 4829459）
- https://en.tab4u.com/lyrics/songs/6247_Maroon_5_and_WIZ_KHALIFA_-_Payphone.html
- https://999thepoint.com/maroon-5-payphone-feat-wiz-khalifa-lyrics-and-video/

有出入的句：「now when you see me I'm stunning」（lrclib 多数「strutting」、1 条和 tab4u / 999thepoint「stunning」）取 stunning；「Phantom pulled up valet open doors」（lrclib 多数没有 up，tab4u / 999thepoint 有；whisper 在成品上听到「…blue love and lay…」= pulled up valet）取有 up；
「Don't need my name on my show」（tab4u 写 shirt，其余 show；whisper 听到「on my sh…」）取 show；「Why it wasn't you」（lrclib 多数「Why wasn't you」，tab4u / 999thepoint 和 whisper 都有 it）取有 it。
开头「Man, fuck that shit」：whisper 整段识别时漏了，单独切出 2.9–5.4 秒、用中性提示再认出「Man, fuck this shit」，四个音节在频谱上清楚（`align_payphone/zoom_02.8s_man.png`），按原文写「that」。原文怎么写就怎么写，没有打码。

## 时间怎么来的、和实际演唱差多少

流程（脚本都在 `evidence/ct_9f1bcd23/align/`）：faster_whisper small（`/opt/Alphie/.venv/bin/python`）逐词时间 → `align_words.py` 把权威歌词按词对上去（对不上的按字母数平分）→ `refine_onsets.py` 把词起点吸到 ±90 ms（Payphone ±60 ms）内的人声起音上 → 人工看频谱（`zoom_view.py` 出图）改了 Baby 5 个词、Payphone 11 个词的起点（`build_lyrics.py` 里 `MANUAL`，每处写了理由）→ 生成 `rapstar/data/*.lyrics.json`。
Baby 用的是干声：vocal.wav 按 lags.npy 的 62452 采样（1.301 s）平移到成品时间轴；成品 mp3 和 mix.wav 互相关 0 偏移（峰值 1.0000），所以时间轴就是网站上那个 mp3 的。

下表 = `report_offsets.py` 的输出：每行第一个词的起点 vs 离它最近的人声起音（Δ 正数 = 实际唱得比标的晚）。Baby 在干声上量；Payphone 没有干声、在成品上量（鼓也会出起音）。


### baby-cover（起音来源：干声 vocal.wav）

| 行 | 歌词 | 起点 s | 最近起音 Δ s | whisper 原始起点 s | 人工改动 s |
|---|---|---|---|---|---|
| 1 | Luda! | 0.82 | -0.000 | 0.78 | +0.05 |
| 2 | When I was 13, I had my first love | 1.59 | -0.000 | 1.60 | -0.00 |
| 3 | There was nobody that compared to my baby | 4.52 | +0.010 | 4.66 | -0.14 |
| 4 | And nobody came between us or could ever come above | 6.55 | +0.000 | 6.56 | -0.00 |
| 5 | She had me goin' crazy | 8.97 | -0.001 | 8.92 | +0.05 |
| 6 | Oh, I was starstruck | 10.75 | +0.000 | 10.78 | -0.03 |
| 7 | She woke me up daily | 12.54 | +0.000 | 12.58 | -0.04 |
| 8 | Don't need no Starbucks | 14.45 | -0.000 | 14.44 | +0.01 |
| 9 | She made my heart pound | 16.27 | -0.000 | 16.30 | -0.03 |
| 10 | And skip a beat when I see her in the street and | 17.40 | -0.020 | 17.60 | -0.20 |
| 11 | At school on the playground | 20.05 | -0.000 | 20.08 | -0.02 |
| 12 | But I really wanna see her on the weekend | 21.85 | +0.000 | 21.84 | +0.01 |
| 13 | She knows she got me dazin' | 23.21 | +0.000 | 23.24 | -0.03 |
| 14 | 'Cause she was so amazin' | 25.42 | +0.024 | 25.50 | -0.08 |
| 15 | And now my heart is breakin' | 27.41 | -0.000 | 27.42 | -0.00 |
| 16 | But I just keep on sayin' | 29.31 | +0.000 | 29.30 | +0.02 |

行首与最近起音的偏差：中位数 0 ms，最大 24 ms，≤ 100 ms 的行 16/16

### payphone-cover（起音来源：成品 payphone-cover.mp3）

| 行 | 歌词 | 起点 s | 最近起音 Δ s | whisper 原始起点 s | 人工改动 s |
|---|---|---|---|---|---|
| 1 | Man, fuck that shit | 3.22 | +0.029 | 2.90 | +0.32 |
| 2 | I'll be out spending all this money | 4.56 | +0.035 | 4.50 | +0.06 |
| 3 | While you sitting 'round wondering | 5.88 | -0.000 | 5.88 | +0.00 |
| 4 | Why it wasn't you who came up from nothing | 7.02 | -0.080 | 7.02 | +0.00 |
| 5 | Made it from the bottom | 8.93 | -0.025 | 8.58 | +0.35 |
| 6 | Now when you see me I'm stunning | 9.78 | +0.000 | 9.82 | -0.04 |
| 7 | And all of my cars start with a push of a button | 11.12 | +0.025 | 10.74 | +0.38 |
| 8 | Telling me the chances I blew up | 13.30 | +0.029 | 12.96 | +0.34 |
| 9 | Or whatever you call it | 14.91 | +0.068 | 14.91 | +0.00 |
| 10 | Switched the number to my phone | 15.69 | +0.110 | 15.69 | +0.00 |
| 11 | So you never could call it | 16.80 | -0.000 | 16.80 | +0.00 |
| 12 | Don't need my name on my show | 17.70 | -0.000 | 17.70 | +0.00 |
| 13 | You can tell it I'm ballin' | 18.88 | -0.066 | 18.88 | +0.00 |
| 14 | Swish, what a shame could have got picked | 20.20 | +0.000 | 20.26 | -0.06 |
| 15 | Had a really good game but you missed your last shot | 22.26 | +0.079 | 22.26 | +0.00 |
| 16 | So you talk about who you see at the top | 24.40 | +0.125 | 24.40 | +0.00 |
| 17 | Or what you could have saw | 26.29 | -0.000 | 26.32 | -0.04 |
| 18 | But sad to say it's over for | 27.21 | +0.000 | 27.22 | -0.01 |
| 19 | Phantom pulled up valet open doors | 28.61 | -0.000 | 28.64 | -0.04 |
| 20 | Wiz like go away, got what you was looking for | 31.02 | +0.044 | 30.80 | +0.22 |
| 21 | Now it's me who they want | 33.18 | +0.064 | 33.18 | +0.00 |
| 22 | So you can go and take that little piece of shit with you | 34.14 | +0.109 | 34.14 | +0.00 |

行首与最近起音的偏差：中位数 29 ms，最大 125 ms，≤ 100 ms 的行 19/22

Payphone 偏差 > 100 ms 的三行（10「Switched」、16「So you talk」、22「So you can go」）看过频谱（`align_payphone/zoom_15.2s.png`、`zoom_23.9s.png`、`zoom_33.6s.png`）：
起点落在 S / Sw 的擦音上，起音检测只认后面的元音，所以差 0.1 秒左右；没改。行里中间的词是 whisper 的时间（±0.1 s 级），只拿来逐字点亮，没逐个人工校。
全曲的频谱 + 最终词边界图：工作区外证据目录 `final_baby/`、`final_payphone/`。

## 验收

`/opt/Alphie/.venv/bin/python rapstar/_check/check_lyric_pages.py`：dev 上 223 项全过（`check_dev.log`），Mac 原生（Playwright 1.64.1 / Chromium）同样 223 项全过（`screenshots_mac/check_mac.log`）。真音频在无头 Chromium 里能放，没用替身。
反证：去掉「当前行滚到正中」→ 17 项红；去掉锁屏信息 + Baby 歌词改错一个词 → 7 项红（`mutation1_no_autocenter.log`、`mutation2_no_mediasession_bad_lyric.log`）。

## 需要主会话做的事

1. 用户在 AnyBeats 里导出的「关于小熊 × Say Yes」正式混音，转成 mp3 后直接覆盖 `rapstar/xiaoxiong-sayyes.mp3`（文件名不变，别的文件不用动）。
2. 覆盖后打开 `rapstar/xiaoxiong-sayyes.html` 听前 10 秒：第一个字「他」应在第 3 小节起点 ≈ 5.05 秒亮起。如果导出的混音前面多了一段（不是从第 1 小节第 1 拍开始），歌词会整体偏早，需要另开单子处理（不要靠改歌词 JSON 硬凑）。
3. 再 push 到 GitHub（发布）。
