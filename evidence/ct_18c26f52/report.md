# ct_18c26f52 · 作品页曲目改读 rapstar/index.html 的 TRACKS

- js/app.js：删掉写死的两首（RAPSTAR.tracks 改成运行时填充）。进 #/works 先渲染骨架，再异步 fetch `rapstar/index.html`（C()，cache: 'no-cache'），
  解析 `const TRACKS = [...]` 那一行 JSON，再并行读每首 `rapstar/<url>` 的 `<audio src>`（DOMParser，相对该页解析），填进曲目单 / 大号歌名列表 / 唱片按钮。
  读到后缓存，来回切换不再请求；请求进行中再进来复用同一个 Promise；读失败不缓存，下次进作品页重试一次。
  读不到清单：曲目区域显示「曲目没读出来」/ "Couldn't load the track list" + 「进入 Rapstar →」（#/works/rapstar），大号歌名列表那一节隐藏，唱片按钮禁用。
  某首读不到音频：只有那首的按钮 disabled。
  facts「歌词页」文案改成「每首一页，歌词逐字点亮、跟着播放自动滚动。」/ "One page per song, lyrics lighting up word by word and scrolling along as it plays."
- _dev/works_check.py：W1–W6 全绿（真实 Chromium 播放，mp3 以网络请求 + audio.src 双重判定）；用旧 app.js 跑会在 W1/W2 判红。
- 截图：works-desktop-1280x800(.png / -full.png)、works-mobile-390x844(.png / -full.png)、works-error-mobile-390x844.png，在任务证据目录。
