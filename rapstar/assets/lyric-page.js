/* Rapstar 作品页：逐字歌词 + 极简播放条（三首歌共用）。
 *
 * 页面自己只写 head（OG / JSON-LD）和 <body data-slug data-title data-card data-lyrics>，其余都在这里：
 * - 歌词 JSON（data/<slug>.lyrics.json）：lines[].words[] = {text, start, dur, beat?}，时间是秒（音频文件时间轴），
 *   可带 section（段落名，画在这一段第一行上面）。有 beat 的字按拍分团（同一拍的字连在一起），没有就一个词一团。
 * - 每帧按 audio.currentTime 算每个字的状态：唱完 = lit、正在唱 = now（从左往右填，填到 已唱 ÷ 时长）、后面 = dim；
 *   当前行 = 最后一个「起点 ≤ 现在 + 0.25 秒」的行，放在歌词区正中（大字），上面唱过的行小字、下面的行中字。
 *   换行时整列从原来的位置滑到新位置（FLIP，只动 transform）。用户自己滚歌词时先不抢：
 *   播放中停手 3 秒后再滚回当前行；暂停时不滚回，直到再按播放 / 拖进度 / 点某一行。
 * - 点某一行：从这一行开始播放。
 * - 播放条：播放 / 暂停、可拖进度条（拖动中只预览，松手才跳；方向键 ±5 秒、PageUp/PageDown ±10 秒、Home/End）、时间。
 * - 锁屏 / 耳机（Media Session）：歌名、作者、专辑、本页卡片图；播放、暂停、快退、快进、跳到。
 * - 时长一律从音频本身读（loadedmetadata），页面和歌词里都不写死。
 */
(function () {
  'use strict';
  var body = document.body;
  var SONG_SLUG = body.getAttribute('data-slug');
  var SONG_TITLE = body.getAttribute('data-title');
  var SONG_CARD = body.getAttribute('data-card');
  var LYRICS_URL = body.getAttribute('data-lyrics');
  var ARTIST = body.getAttribute('data-artist') || '04bot';
  var ALBUM = body.getAttribute('data-album') || 'Personal Mix';

  var $ = function (id) { return document.getElementById(id); };
  var audio = $('audio');
  var playBtn = $('playBtn');
  var playIcon = $('playIcon');
  var progressBar = $('progressBar');
  var progressFill = $('progressFill');
  var currentTimeEl = $('currentTime');
  var totalTimeEl = $('totalTime');
  var stage = $('stage');
  var scroller = $('scroller');
  var col = $('lyrics');
  var countdownEl = $('countdown');

  var PLAY_PATH = 'M8 5v14l11-7z';
  var PAUSE_PATH = 'M6 4h4v16H6zm8 0h4v16h-4z';
  var LEAD = 0.25;          // 当前行提前这么多秒换过去，字开始亮时这一行已经在正中
  var HOLD_MS = 3000;       // 用户自己滚了歌词，播放中停手这么久再滚回当前行
  var SLIDE_MS = 320;       // 换行时整列滑动的时长（和 AnyBeats 一样）
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---- GA：首次播放 / 继续 / 暂停 / 25-50-75% / 播完 / 拖进度 / 点歌词行 ----
  function gaEvent(name, params) {
    try {
      if (typeof gtag === 'function') {
        var p = { song_slug: SONG_SLUG, song_title: SONG_TITLE, event_category: 'rapstar' };
        for (var k in params || {}) p[k] = params[k];
        gtag('event', name, p);
      }
    } catch (e) { /* 统计出错不能影响播放 */ }
  }
  var firstPlayFired = false;
  var progressMarks = { q1: false, q2: false, q3: false };

  function fmtTime(sec) {
    if (!isFinite(sec) || sec < 0) return '0:00';
    var m = Math.floor(sec / 60);
    var s = Math.floor(sec % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  // =====================================================================
  // 歌词
  // =====================================================================
  var lines = [];   // {el, start, words, kind}
  var words = [];   // {el, start, dur, state, fill}
  var cues = [];    // 段首倒计时 {first, n}
  var curIdx = -1;
  var userScrolled = false;
  var lastUserScroll = 0;
  var progTop = -1;  // 最近一次程序设的 scrollTop（scroll 事件里据此分辨是不是用户在滚）

  function render(data) {
    col.textContent = '';
    var prevEnd = 0;
    (data.lines || []).forEach(function (ln, li) {
      var ws = (ln.words || []).filter(function (w) { return w && w.text; });
      if (!ws.length) return;
      if (ln.section) {
        var sec = document.createElement('div');
        sec.className = 'sec';
        sec.textContent = ln.section;
        col.appendChild(sec);
        var gap = ws[0].start - prevEnd;
        var n = Math.min(5, Math.floor(gap + 1e-9));
        if (n >= 1) cues.push({ first: ws[0].start, n: n });
      }
      var el = document.createElement('div');
      el.className = 'line next';
      el.setAttribute('role', 'button');
      el.setAttribute('tabindex', '0');
      el.setAttribute('data-line', String(lines.length + 1));
      var line = { el: el, start: ws[0].start, words: [], kind: 'next' };
      var group = null;
      var groupBeat = null;
      ws.forEach(function (w) {
        var hasBeat = typeof w.beat === 'number';
        if (!group || !hasBeat || w.beat !== groupBeat) {
          group = document.createElement('span');
          group.className = 'bg';
          el.appendChild(group);
          groupBeat = hasBeat ? w.beat : null;
        }
        var ch = document.createElement('span');
        ch.className = 'ch';
        ch.setAttribute('data-state', 'dim');
        ch.textContent = w.text;
        group.appendChild(ch);
        var rec = { el: ch, start: +w.start, dur: Math.max(0.01, +w.dur || 0.01), state: 'dim', fill: '' };
        line.words.push(rec);
        words.push(rec);
        prevEnd = Math.max(prevEnd, rec.start + rec.dur);
      });
      el.setAttribute('aria-label', '从这一句开始播放：' + el.textContent);
      var idx = lines.length;
      el.addEventListener('click', function () { jumpToLine(idx); });
      el.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); jumpToLine(idx); }
      });
      col.appendChild(el);
      lines.push(line);
    });
    if (!lines.length) showEmpty('这首还没有歌词');
  }

  function showEmpty(msg) {
    col.textContent = '';
    var d = document.createElement('div');
    d.className = 'empty';
    d.textContent = msg;
    col.appendChild(d);
  }

  function lineAt(t) {
    var i = 0;
    for (var k = 0; k < lines.length; k++) {
      if (lines[k].start <= t + LEAD) i = k; else break;
    }
    return i;
  }

  // 每个字按时间点亮；只在状态 / 填充比例变了时碰 DOM
  function paint(t) {
    for (var i = 0; i < words.length; i++) {
      var w = words[i];
      var st = w.start + w.dur <= t ? 'lit' : (w.start <= t ? 'now' : 'dim');
      if (st !== w.state) {
        w.state = st;
        w.el.setAttribute('data-state', st);
        if (st !== 'now') { w.el.style.removeProperty('--fill'); w.fill = ''; }
      }
      if (st === 'now') {
        var f = (Math.max(0, Math.min(1, (t - w.start) / w.dur)) * 100).toFixed(1) + '%';
        if (f !== w.fill) { w.fill = f; w.el.style.setProperty('--fill', f); }
      }
    }
    if (lines.length) {
      var ci = lineAt(t);
      if (ci !== curIdx) setCurrent(ci, false);
    }
    paintCountdown(t);
  }

  function paintCountdown(t) {
    var n = 0;
    if (!audio.paused) {
      for (var i = 0; i < cues.length; i++) {
        var c = cues[i];
        if (t >= c.first - c.n && t < c.first) { n = Math.ceil(c.first - t - 1e-6); break; }
      }
    }
    if (n > 0) {
      if (countdownEl.textContent !== String(n)) countdownEl.textContent = String(n);
      countdownEl.hidden = false;
    } else if (!countdownEl.hidden) {
      countdownEl.hidden = true;
    }
  }

  function setCurrent(ci, instant) {
    curIdx = ci;
    var el = lines[ci].el;
    var follow = !userScrolled;
    var before = follow ? el.getBoundingClientRect().top : 0;
    for (var k = 0; k < lines.length; k++) {
      var kind = k < ci ? 'past' : (k === ci ? 'cur' : 'next');
      if (lines[k].kind !== kind) {
        lines[k].kind = kind;
        lines[k].el.className = 'line ' + kind;
        if (kind === 'cur') lines[k].el.setAttribute('aria-current', 'true');
        else lines[k].el.removeAttribute('aria-current');
      }
    }
    stage.setAttribute('data-cur-line', String(ci + 1));
    if (follow) centerCurrent(instant ? null : before);
  }

  // 当前行滚到正中；给了 before（换行前它在屏上的位置）就从那里滑过来
  function centerCurrent(before) {
    if (curIdx < 0) return;
    var el = lines[curIdx].el;
    if (col.getAnimations) col.getAnimations().forEach(function (a) { a.cancel(); });
    var sr = scroller.getBoundingClientRect();
    var er = el.getBoundingClientRect();
    var target = scroller.scrollTop + (er.top - sr.top) - (sr.height - er.height) / 2;
    target = Math.max(0, Math.min(scroller.scrollHeight - scroller.clientHeight, Math.round(target)));
    scroller.scrollTop = target;
    progTop = scroller.scrollTop;
    if (before == null || reduceMotion || !col.animate) return;
    var dy = before - el.getBoundingClientRect().top;
    if (Math.abs(dy) < 1 || Math.abs(dy) > sr.height * 1.5) return;
    col.animate([{ transform: 'translateY(' + dy + 'px)' }, { transform: 'none' }],
      { duration: SLIDE_MS, easing: 'cubic-bezier(.2,.7,.2,1)' });
  }

  function refollow(smooth) {
    userScrolled = false;
    if (curIdx >= 0) centerCurrent(smooth ? lines[curIdx].el.getBoundingClientRect().top : null);
  }

  scroller.addEventListener('scroll', function () {
    if (Math.abs(scroller.scrollTop - progTop) > 1) {
      userScrolled = true;
      lastUserScroll = performance.now();
    }
  }, { passive: true });

  if (window.ResizeObserver) {
    new ResizeObserver(function () { if (!userScrolled) centerCurrent(null); }).observe(scroller);
  } else {
    window.addEventListener('resize', function () { if (!userScrolled) centerCurrent(null); });
  }

  // 播放中每帧刷新
  var raf = 0;
  function frame() {
    raf = 0;
    if (userScrolled && performance.now() - lastUserScroll > HOLD_MS) refollow(true);
    if (!dragging) paint(audio.currentTime || 0);
    if (!audio.paused) raf = requestAnimationFrame(frame);
  }
  function kick() { if (!raf) raf = requestAnimationFrame(frame); }

  function jumpToLine(idx) {
    var t = Math.max(0, lines[idx].start - 0.15);
    gaEvent('song_line_jump', { line: idx + 1, position_sec: Math.floor(t) });
    seekTo(t);
    refollow(true);
    if (audio.paused) togglePlay();
  }

  // =====================================================================
  // 播放条
  // =====================================================================
  function setPlayingUi(on) {
    playIcon.setAttribute('d', on ? PAUSE_PATH : PLAY_PATH);
    playBtn.setAttribute('aria-label', on ? '暂停' : '播放');
  }

  function togglePlay() {
    if (audio.paused) {
      var p = audio.play();
      var done = function () {
        setPlayingUi(true);
        if (!firstPlayFired) {
          firstPlayFired = true;
          gaEvent('song_play', { action: 'first_play' });
        } else {
          gaEvent('song_resume');
        }
      };
      if (p && p.then) p.then(done, function (e) { console.warn('Play failed:', e); });
      else done();
      refollow(true);
    } else {
      audio.pause();
      setPlayingUi(false);
      gaEvent('song_pause', {
        position_sec: Math.floor(audio.currentTime || 0),
        position_pct: audio.duration ? Math.floor((audio.currentTime / audio.duration) * 100) : 0
      });
    }
  }
  playBtn.addEventListener('click', togglePlay);

  var dragging = false;
  var dragPct = 0;

  function showPosition(sec) {
    var dur = audio.duration;
    if (!dur || !isFinite(dur)) return;
    progressFill.style.width = (Math.max(0, Math.min(1, sec / dur)) * 100) + '%';
    currentTimeEl.textContent = fmtTime(sec);
    progressBar.setAttribute('aria-valuenow', String(Math.floor(sec)));
    progressBar.setAttribute('aria-valuetext', fmtTime(sec) + ' / ' + fmtTime(dur));
  }
  function seekTo(sec) {
    var dur = audio.duration;
    sec = Math.max(0, isFinite(dur) && dur ? Math.min(dur, sec) : sec);
    try { audio.currentTime = sec; } catch (e) { return; }
    if (!dragging) showPosition(sec);
    userScrolled = false;
    paint(sec);
    refollow(false);
  }

  // ---- Media Session（锁屏 / 耳机 / 通知栏） ----
  var mediaSession = 'mediaSession' in navigator ? navigator.mediaSession : null;
  function updatePositionState() {
    if (!mediaSession || !mediaSession.setPositionState) return;
    var dur = audio.duration;
    if (!isFinite(dur) || !dur) return;
    try {
      mediaSession.setPositionState({
        duration: dur,
        playbackRate: audio.playbackRate || 1,
        position: Math.max(0, Math.min(dur, audio.currentTime))
      });
    } catch (e) {}
  }
  if (mediaSession) {
    try {
      mediaSession.metadata = new MediaMetadata({
        title: SONG_TITLE,
        artist: ARTIST,
        album: ALBUM,
        artwork: [{ src: new URL(SONG_CARD, location.href).href, sizes: '1200x630', type: 'image/png' }]
      });
    } catch (e) {}
    var actions = {
      play: function () { if (audio.paused) togglePlay(); },
      pause: function () { if (!audio.paused) togglePlay(); },
      seekbackward: function (d) { seekTo(audio.currentTime - ((d && d.seekOffset) || 10)); },
      seekforward: function (d) { seekTo(audio.currentTime + ((d && d.seekOffset) || 10)); },
      seekto: function (d) {
        if (!d || !isFinite(d.seekTime)) return;
        seekTo(d.seekTime);
        updatePositionState();
      }
    };
    Object.keys(actions).forEach(function (name) {
      try { mediaSession.setActionHandler(name, actions[name]); } catch (e) {}
    });
    audio.addEventListener('play', function () { mediaSession.playbackState = 'playing'; });
    audio.addEventListener('pause', function () { mediaSession.playbackState = 'paused'; });
    ['loadedmetadata', 'play', 'pause', 'seeked', 'ratechange'].forEach(function (ev) {
      audio.addEventListener(ev, updatePositionState);
    });
  }

  // ---- 音频事件 ----
  audio.addEventListener('loadedmetadata', function () {
    totalTimeEl.textContent = fmtTime(audio.duration);
    progressBar.setAttribute('aria-valuemax', String(Math.floor(audio.duration)));
    showPosition(audio.currentTime);
  });
  audio.addEventListener('play', kick);
  audio.addEventListener('pause', function () { paintCountdown(audio.currentTime || 0); });
  audio.addEventListener('seeked', function () { if (!dragging) paint(audio.currentTime); });
  audio.addEventListener('timeupdate', function () {
    if (!audio.duration) return;
    var pct = (audio.currentTime / audio.duration) * 100;
    if (!dragging) showPosition(audio.currentTime);
    if (audio.paused && !dragging) paint(audio.currentTime);
    if (!progressMarks.q1 && pct >= 25) { progressMarks.q1 = true; gaEvent('song_progress', { milestone: 25 }); }
    if (!progressMarks.q2 && pct >= 50) { progressMarks.q2 = true; gaEvent('song_progress', { milestone: 50 }); }
    if (!progressMarks.q3 && pct >= 75) { progressMarks.q3 = true; gaEvent('song_progress', { milestone: 75 }); }
  });
  audio.addEventListener('ended', function () {
    setPlayingUi(false);
    try { audio.currentTime = 0; } catch (e) {}
    progressFill.style.width = '0%';
    currentTimeEl.textContent = '0:00';
    gaEvent('song_complete');
    firstPlayFired = false;
    progressMarks = { q1: false, q2: false, q3: false };
    userScrolled = false;
    paint(0);
    refollow(true);
  });
  audio.addEventListener('waiting', function () { playBtn.classList.add('loading'); });
  ['canplay', 'playing', 'pause', 'ended'].forEach(function (ev) {
    audio.addEventListener(ev, function () { playBtn.classList.remove('loading'); });
  });

  // ---- 进度条：点 / 拖（Pointer Events：鼠标、手指、笔）。拖动中只预览进度、时间和歌词，松手才跳 ----
  function pctFromX(clientX) {
    var r = progressBar.getBoundingClientRect();
    return r.width ? Math.max(0, Math.min(1, (clientX - r.left) / r.width)) : 0;
  }
  function preview(pct) {
    dragPct = pct;
    showPosition(pct * audio.duration);
    paint(pct * audio.duration);
  }
  function endDrag(commit) {
    if (!dragging) return;
    dragging = false;
    progressBar.classList.remove('dragging');
    if (commit) {
      seekTo(dragPct * audio.duration);
      gaEvent('song_seek', { position_pct: Math.floor(dragPct * 100) });
    } else {
      showPosition(audio.currentTime);
      paint(audio.currentTime);
    }
  }
  progressBar.addEventListener('pointerdown', function (e) {
    if (e.button !== 0 || !audio.duration) return;
    e.preventDefault();
    dragging = true;
    progressBar.classList.add('dragging');
    try { progressBar.setPointerCapture(e.pointerId); } catch (err) {}
    userScrolled = false;
    preview(pctFromX(e.clientX));
  });
  progressBar.addEventListener('pointermove', function (e) {
    if (dragging) preview(pctFromX(e.clientX));
  });
  progressBar.addEventListener('pointerup', function () { endDrag(true); });
  progressBar.addEventListener('pointercancel', function () { endDrag(false); });
  progressBar.addEventListener('lostpointercapture', function () { endDrag(true); });
  progressBar.addEventListener('keydown', function (e) {
    var step = { ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5, PageDown: -10, PageUp: 10 }[e.key];
    if (step !== undefined) seekTo(audio.currentTime + step);
    else if (e.key === 'Home') seekTo(0);
    else if (e.key === 'End') seekTo(audio.duration);
    else return;
    e.preventDefault();
  });

  // =====================================================================
  // 读歌词
  // =====================================================================
  fetch(LYRICS_URL, { cache: 'no-cache' })
    .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
    .then(function (data) {
      render(data);
      stage.setAttribute('data-ready', '1');
      if (lines.length) {
        paint(audio.currentTime || 0);
        centerCurrent(null);
      }
    })
    .catch(function (e) {
      console.warn('Lyrics failed:', e);
      showEmpty('歌词没加载出来，音乐照样能放');
      stage.setAttribute('data-ready', '0');
    });
})();
