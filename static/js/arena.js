// Nova Arena. Rules live on the server (arena.py / game.py); this file only shows them.
(() => {
  const NOVA = window.NOVA;
  const $ = sel => document.querySelector(sel);
  const MODE_NAMES = Object.fromEntries(NOVA.modes.map(m => [m.id, m.name]));
  MODE_NAMES.trial = NOVA.egg.name;
  const views = ['authView', 'homeView', 'playView', 'summaryView'];

  // ---------------------------------------------------------------- helpers
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const inline = text => String(text ?? '').split(/(`[^`]+`)/).map(p =>
    /^`[^`]+`$/.test(p) ? `<code>${esc(p.slice(1, -1))}</code>` : esc(p).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')).join('');
  const fmtTime = s => { s = Math.round(s || 0); return s >= 60 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${s}s`; };
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  let toastQueue = Promise.resolve();
  function toast(text, ms = 2400) {
    toastQueue = toastQueue.then(async () => {
      const el = $('#toast');
      el.textContent = text;
      el.classList.add('show');
      await sleep(ms);
      el.classList.remove('show');
      await sleep(300);
    });
  }

  async function api(url, body, method) {
    const options = body === undefined && !method ? {} : {
      method: method || 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}),
    };
    const res = await fetch(url, options);
    const data = await res.json().catch(() => ({}));
    if (res.status === 401) { showAuth(); throw new Error(data.error || 'Please sign in.'); }
    if (!res.ok) throw new Error(data.error || 'Something went wrong. Please try again.');
    return data;
  }

  function show(id) {
    views.forEach(v => { $('#' + v).hidden = v !== id; });
    const el = $('#' + id);
    el.style.animation = 'none'; void el.offsetWidth; el.style.animation = '';
    scrollTo({ top: 0, behavior: 'instant' });
  }

  $('#themeToggle').addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('nova-theme', next); } catch { }
  });
  document.querySelectorAll('dialog').forEach(d => {
    d.addEventListener('click', e => { if (e.target === d || e.target.closest('[data-close]')) d.close(); });
  });

  // ------------------------------------------------------------------ auth
  let authMode = 'register';
  function showAuth() {
    stopTimers();
    clearModeLook();
    $('#userPill').hidden = true;
    try { if (!$('#authUser').value) $('#authUser').value = (localStorage.getItem('nova-name') || '').replace(/[^A-Za-z0-9_]/g, ''); } catch { }
    show('authView');
  }
  document.querySelectorAll('[data-auth]').forEach(b => b.addEventListener('click', () => {
    authMode = b.dataset.auth;
    document.querySelectorAll('[data-auth]').forEach(x => x.classList.toggle('on', x === b));
    $('#authSubmit').textContent = authMode === 'register' ? 'Create account' : 'Sign in';
    $('#authPass').autocomplete = authMode === 'register' ? 'new-password' : 'current-password';
    $('#authPass').placeholder = authMode === 'register' ? 'Password (6+ characters)' : 'Password';
    $('#authError').textContent = '';
  }));
  $('#authForm').addEventListener('submit', async e => {
    e.preventDefault();
    $('#authError').textContent = '';
    $('#authSubmit').disabled = true;
    try {
      await api(`/api/auth/${authMode}`, { username: $('#authUser').value.trim(), password: $('#authPass').value });
      $('#authPass').value = '';
      await loadHome();
    } catch (error) {
      $('#authError').textContent = error.message;
    } finally {
      $('#authSubmit').disabled = false;
    }
  });
  $('#userPill').addEventListener('click', async () => {
    await api('/api/auth/logout', {});
    toast('Signed out');
    showAuth();
  });

  // ------------------------------------------------------------------ home
  let me = null;

  async function loadHome(tab) {
    stopTimers();
    clearModeLook();
    const data = await api('/api/me');
    if (!data.user) return showAuth();
    me = data;
    window.novaGuardian?.(data.guardian);
    renderProfile();
    renderTags();
    renderMastery();
    renderBadges();
    if (tab) selectTab(tab);
    show('homeView');
    loadBoard();
    api('/api/leaderboard?period=week').then(b => { $('#statPlace').textContent = b.me ? '#' + b.me.place : '—'; }).catch(() => { });
    if (trialWanted) { trialWanted = false; window.novaStartTrial(); }
  }

  function renderProfile() {
    const { user } = me, r = user.rank;
    const initial = user.username[0].toUpperCase();
    $('#meName').textContent = user.username;
    $('#meAvatar').textContent = $('#pillAvatar').textContent = initial;
    $('#pillName').textContent = user.username;
    $('#userPill').hidden = false;
    $('#meRank').textContent = r.name;
    requestAnimationFrame(() => { $('#xpFill').style.width = r.progress + '%'; });
    $('#xpText').textContent = r.next ? `${r.xp} XP · ${r.next_xp - r.xp} XP to ${r.next}` : `${r.xp} XP · Top rank`;
    $('#statStreak').textContent = user.day_streak;
    $('#statStreak').classList.toggle('lit', user.day_streak > 0);
    $('#statCombo').textContent = user.best_combo;
    const nudge = $('#nudge');
    nudge.hidden = !me.nudge;
    if (me.nudge) {
      $('#nudgeText').textContent = me.nudge.text;
      nudge.onclick = () => startLearning('practice', me.nudge.topic);
    }
  }

  function setTag(mode, text, kind) {
    const el = $('#tag-' + mode);
    el.textContent = text || '';
    el.className = 'mode-tag' + (kind ? ' ' + kind : '');
  }
  function renderTags() {
    const m = me.mistakes, d = me.daily;
    setTag('review', m.due ? `${m.due} due` : m.total ? `${m.total} waiting` : '', m.due ? 'alert' : 'info');
    setTag('daily', d.done ? `Done · ${d.score} pts` : d.started ? 'In progress' : 'New', d.done ? 'good' : 'info');
    setTag('duel', me.duels_waiting ? `${me.duels_waiting} to play` : '', 'alert');
  }

  function renderMastery() {
    const box = $('#mastery');
    box.replaceChildren();
    me.mastery.forEach((m, i) => {
      const row = document.createElement('button');
      row.className = 'm-row';
      row.style.animation = `rise .5s var(--ease) ${i * 40}ms both`;
      const pct = m.percent ?? 0;
      const color = m.percent === null ? 'var(--line)' : pct >= NOVA.arena.mastery_goal ? 'var(--success)' : pct >= 50 ? 'var(--fire)' : 'var(--danger)';
      row.innerHTML = `<b>${esc(m.topic)}</b><span class="m-bar"><span style="background:${color}"></span></span>` +
        `<span class="m-pct">${m.percent === null ? '—' : pct + '%'}</span><span class="m-tag">${m.mastered ? 'Mastered' : ''}</span>`;
      row.title = `${m.answered} answered — practise ${m.topic}`;
      row.addEventListener('click', () => startLearning('practice', m.topic));
      box.append(row);
      requestAnimationFrame(() => { row.querySelector('.m-bar span').style.width = pct + '%'; });
    });
  }

  function renderBadges() {
    $('#badges').innerHTML = me.badges.map((b, i) =>
      `<div class="badge${b.earned ? ' earned' : ''}" style="animation-delay:${i * 30}ms">` +
      `<span class="badge-icon">${esc(b.glyph)}</span><b>${esc(b.name)}</b><span>${esc(b.text)}</span></div>`).join('');
  }

  function selectTab(tab) {
    document.querySelectorAll('[data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
    ['play', 'board', 'badges'].forEach(t => { $('#tab-' + t).hidden = t !== tab; });
  }
  document.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => selectTab(b.dataset.tab)));

  // ----------------------------------------------------------- leaderboard
  let period = 'week';
  document.querySelectorAll('[data-period]').forEach(b => b.addEventListener('click', () => {
    period = b.dataset.period;
    document.querySelectorAll('[data-period]').forEach(x => x.classList.toggle('on', x === b));
    $('#boardTopic').disabled = period === 'daily';
    loadBoard();
  }));
  $('#boardTopic').addEventListener('change', loadBoard);

  function boardRow(r, unit, i = 0) {
    return `<li class="${r.me ? 'me' : ''}" style="animation-delay:${Math.min(i * 30, 400)}ms">` +
      `<span class="place${r.place <= 3 ? ' p' + r.place : ''}">${r.place}</span>` +
      `<span class="who"><span class="avatar">${esc(r.username[0].toUpperCase())}</span>${esc(r.username)}` +
      `${r.detail ? ` <small>${esc(r.detail)}</small>` : ''}</span>` +
      `<span class="value">${r.value.toLocaleString()} ${unit}</span></li>`;
  }
  async function loadBoard() {
    const topic = period === 'daily' ? '' : $('#boardTopic').value;
    const board = $('#board');
    try {
      const data = await api(`/api/leaderboard?period=${period}&topic=${encodeURIComponent(topic)}`);
      if (!data.rows.length) {
        board.innerHTML = `<li class="empty">No scores yet${period === 'daily' ? ' today' : ''}. Be the first.</li>`;
        return;
      }
      let html = data.rows.map((r, i) => boardRow(r, data.unit, i)).join('');
      if (data.me && !data.rows.some(r => r.me)) html += `<li class="gap">⋯</li>` + boardRow(data.me, data.unit);
      board.innerHTML = html;
    } catch (error) {
      board.innerHTML = `<li class="empty">${esc(error.message)}</li>`;
    }
  }

  // ----------------------------------------------------------------- modes
  let pendingMode = null;
  document.querySelectorAll('.mode[data-mode]').forEach(card => card.addEventListener('click', async () => {
    const mode = card.dataset.mode;
    try {
      if (mode === 'practice' || mode === 'recall') {
        pendingMode = mode;
        $('#topicTitle').textContent = `${MODE_NAMES[mode]}: choose a topic`;
        $('#topicDialog').showModal();
      } else if (mode === 'review') {
        startLearning('review');
      } else if (mode === 'daily') {
        const { run_id } = await api('/api/arena/daily', {});
        startRun(run_id, 'daily');
      } else if (mode === 'exam') {
        showExamCover();
      } else if (mode === 'duel') {
        openDuels();
      }
    } catch (error) { toast(error.message); }
  }));
  $('#topicGrid').addEventListener('click', e => {
    const chip = e.target.closest('[data-topic]');
    if (!chip) return;
    $('#topicDialog').close();
    startLearning(pendingMode, chip.dataset.topic);
  });

  // ----------------------------------------------------------- live points
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  function bump(el) {
    el.classList.remove('bump'); void el.offsetWidth; el.classList.add('bump');
  }
  // Count a number up (or down) to its new value.
  function countTo(el, to, format = n => n.toLocaleString()) {
    const from = Number(el.dataset.value || 0);
    el.dataset.value = to;
    if (reduceMotion || document.hidden || from === to) { el.textContent = format(to); return; }
    const start = performance.now(), dur = 650;
    const tick = now => {
      const t = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - t, 3);
      el.textContent = format(Math.round(from + (to - from) * eased));
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  // A chip flies from where you answered to the score it adds to, then the score pops.
  function flyPoints(text, fromEl, toEl, cls = '') {
    if (!fromEl || !toEl) return Promise.resolve();
    if (reduceMotion || document.hidden) { bump(toEl); return Promise.resolve(); }
    const a = fromEl.getBoundingClientRect(), b = toEl.getBoundingClientRect();
    const chip = document.createElement('span');
    chip.className = 'fly-chip ' + cls;
    chip.textContent = text;
    document.body.append(chip);
    const x0 = a.left + a.width / 2, y0 = a.top + a.height / 2, x1 = b.left + b.width / 2, y1 = b.top + b.height / 2;
    const at = (x, y, s) => `translate(${x}px, ${y}px) translate(-50%, -50%) scale(${s})`;
    return chip.animate([
      { transform: at(x0, y0, .5), opacity: 0 },
      { transform: at(x0, y0 - 34, 1.15), opacity: 1, offset: .3 },
      { transform: at(x1, y1, .6), opacity: .9 },
    ], { duration: 950, easing: 'cubic-bezier(.22, 1, .36, 1)' }).finished.then(() => { chip.remove(); bump(toEl); });
  }
  function spark(el) {
    if (reduceMotion || !el) return;
    const r = el.getBoundingClientRect(), s = document.createElement('span');
    s.className = 'spark';
    s.style.left = r.left + r.width / 2 + 'px';
    s.style.top = r.top + r.height / 2 + 'px';
    document.body.append(s);
    setTimeout(() => s.remove(), 600);
  }
  function clashSwords(el, lean) {
    el.classList.remove('clash', 'lean-me', 'lean-them'); void el.getBoundingClientRect();
    if (lean) el.classList.add(lean); else { el.classList.add('clash'); setTimeout(() => spark(el), 280); }
  }

  // Duel background: falling code, drawn on a canvas only while a duel is on screen.
  const rain = { raf: null, drops: [] };
  const TOKENS = ['def', 'SELECT', '<div>', '{ }', '=>', 'let', 'JOIN', 'class', '()', '#', '//', 'const', 'print()', '</>', 'if', 'for', 'null', '[ ]', 'WHERE', '0x1F', 'return', '&&'];
  function startRain() {
    const canvas = $('#codeRain');
    if (reduceMotion || rain.raf) return;
    const ctx = canvas.getContext('2d');
    const resize = () => {
      canvas.width = innerWidth * devicePixelRatio; canvas.height = innerHeight * devicePixelRatio;
      ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
      const cols = Math.ceil(innerWidth / 70);
      rain.drops = Array.from({ length: cols }, (_, i) => ({
        x: i * 70 + Math.random() * 30, y: Math.random() * -innerHeight, speed: .6 + Math.random() * 1.4,
        token: TOKENS[Math.floor(Math.random() * TOKENS.length)], left: i < cols / 2,
      }));
    };
    resize();
    rain.resize = resize;
    addEventListener('resize', resize);
    const draw = () => {
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      ctx.font = '600 13px "SF Mono", ui-monospace, Consolas, monospace';
      for (const d of rain.drops) {
        d.y += d.speed;
        if (d.y > innerHeight + 20) { d.y = -20; d.token = TOKENS[Math.floor(Math.random() * TOKENS.length)]; }
        const fade = Math.min(1, Math.max(0, 1 - d.y / innerHeight));
        ctx.fillStyle = d.left ? `rgba(77, 163, 255, ${.08 + .22 * fade})` : `rgba(255, 92, 122, ${.08 + .22 * fade})`;
        ctx.fillText(d.token, d.x, d.y);
      }
      rain.raf = requestAnimationFrame(draw);
    };
    draw();
  }
  function stopRain() {
    cancelAnimationFrame(rain.raf);
    rain.raf = null;
    if (rain.resize) removeEventListener('resize', rain.resize);
  }

  function setModeLook(mode) {
    $('#playView').dataset.mode = mode;
    $('#summaryView').dataset.mode = mode;
    document.body.classList.toggle('duel-mode', mode === 'duel');
    document.body.classList.toggle('exam-mode', mode === 'exam');
    document.body.classList.toggle('trial-mode', mode === 'trial');
    mode === 'duel' ? startRain() : stopRain();
  }
  function clearModeLook() {
    document.body.classList.remove('duel-mode', 'exam-mode', 'trial-mode');
    stopRain();
  }

  // Secret: Trial of the Guardian (started by the easter egg in egg.js)
  let trialWanted = new URLSearchParams(location.search).has('trial');
  if (trialWanted) history.replaceState(null, '', location.pathname);
  window.novaStartTrial = async () => {
    if (!me) { trialWanted = true; toast('Sign in to face the Guardian.'); return showAuth(); }
    try {
      const { run_id } = await api('/api/arena/trial', {});
      startRun(run_id, 'trial');
    } catch (error) { toast(error.message, 3200); }
  };

  // ------------------------------------------------------------------ play
  let play = null;

  function newPlay(fields) {
    stopTimers();
    play = { xp: 0, right: 0, answered: 0, question: null, done: false, ...fields };
    setModeLook(play.mode);
    $('#playView').dataset.stage = 'play';
    $('#playXp').dataset.value = 0;
    $('#playXp').textContent = '0 XP';
    $('#comboBadge').hidden = true;
    $('#rival').hidden = true;
    $('#answerSheet').replaceChildren();
    ['#dbMeScore', '#dbThemScore', '#dailyPoints'].forEach(s => { $(s).dataset.value = 0; $(s).textContent = '0'; });
    $('#dailyRank').textContent = '—';
    if (me) {
      $('#dbMeName').textContent = me.user.username;
      $('#dbMeAv').textContent = me.user.username[0].toUpperCase();
      $('#paperCandidate').textContent = `Candidate: ${me.user.username} · Mixed paper`;
    }
    const now = new Date();
    $('#calMonth').textContent = now.toLocaleString('en', { month: 'short' }).toUpperCase();
    $('#calDay').textContent = now.getDate();
    show('playView');
  }
  function startLearning(mode, topic = '') {
    newPlay({ mode, topic, runId: null });
    nextQuestion();
  }
  async function startRun(runId, kind, duelId = null) {
    newPlay({ mode: kind, runId, duelId });
    if (kind === 'duel' && duelId) {
      await pollRival();               // learn the rival's name first
      await playVsIntro();
    }
    nextQuestion();
  }

  // Duel: VS intro with clashing swords before the first question.
  async function playVsIntro() {
    if (reduceMotion) return;
    const intro = $('#vsIntro');
    $('#vsMeName').textContent = $('#dbMeName').textContent;
    $('#vsMeAv').textContent = $('#dbMeAv').textContent;
    $('#vsThemName').textContent = $('#dbThemName').textContent || 'Rival';
    $('#vsThemAv').textContent = $('#dbThemAv').textContent || '?';
    intro.classList.remove('out');
    intro.hidden = false;
    setTimeout(() => spark(intro.querySelector('.swords')), 900);
    await sleep(1700);
    intro.classList.add('out');
    await sleep(400);
    intro.hidden = true;
  }

  // Exam: a cover page first; the clock starts only on "Begin".
  function showExamCover() {
    newPlay({ mode: 'exam', runId: null });
    $('#playView').dataset.stage = 'cover';
  }
  $('#coverCancel').addEventListener('click', () => loadHome());
  $('#coverBegin').addEventListener('click', async () => {
    try {
      const { run_id } = await api('/api/arena/exam', {});
      startRun(run_id, 'exam');
    } catch (error) { toast(error.message); }
  });

  async function nextQuestion() {
    if (!play) return;
    stopQuestionTimer();
    try {
      const data = await api('/api/arena/next', play.runId ? { run_id: play.runId } : { mode: play.mode, topic: play.topic });
      if (data.finished) return showSummary(data.summary);
      if (data.empty) {
        if (play.answered) return showSessionSummary(data.message);
        toast(data.message, 3200);
        return loadHome();
      }
      renderQuestion(data.question);
    } catch (error) {
      toast(error.message);
    }
  }

  function renderQuestion(q) {
    play.question = q;
    play.locked = false;
    const card = $('#qCard');
    card.classList.remove('enter'); void card.offsetWidth; card.classList.add('enter');
    $('#playMode').textContent = MODE_NAMES[q.mode] || 'Arena';
    $('#playProgress').textContent = q.run
      ? `Question ${q.run.pos + 1} of ${q.run.total}`
      : `${play.answered} answered · ${play.right} right` + (play.topic && play.topic !== 'weakest' ? ` · ${play.topic}` : '');
    $('#qTopic').textContent = q.topic;
    $('#qText').innerHTML = inline(q.question);
    card.classList.remove('peel');
    play.peel = false;
    // Mode extras: exam numbering + answer sheet, sticky-note progress, live daily/duel scores
    if (q.mode === 'exam' && q.run) {
      $('#qNumber').textContent = `Question ${q.run.pos + 1}  ·  1 mark  ·  ${q.topic}`;
      buildAnswerSheet(q.run);
    }
    if (q.mode === 'review') renderFixedDots(q.fixed);
    if (q.mode === 'trial' && q.run) {
      buildAnswerSheet(q.run);
      $('.trial-mask').classList.remove('angry');
    }
    if (q.mode === 'daily' && q.run) {
      countTo($('#dailyPoints'), q.run.score);
      if (!play.rankLoaded) { play.rankLoaded = true; updateDailyRank(q.run.score); }
    }
    if (q.mode === 'duel' && q.run) {
      countTo($('#dbMeScore'), q.run.correct);
      clashSwords($('#swords'));
    }
    $('#feedback').hidden = true;
    $('#fixForm').hidden = true;
    $('#fixTapLabel').hidden = true;
    $('#nextBtn').hidden = true;
    $('#playHint').hidden = !!q.typed;

    const box = $('#qOptions');
    box.replaceChildren();
    $('#qTyped').hidden = !q.typed;
    if (q.typed) {
      $('#qInput').value = '';
      $('#qInput').classList.remove('bad');
      $('#qInput').disabled = false;
      setTimeout(() => $('#qInput').focus(), 50);
    } else {
      q.options.forEach(([letter, text]) => {
        const b = document.createElement('button');
        b.className = 'option';
        b.dataset.letter = letter;
        b.innerHTML = `<b>${letter}</b><span>${inline(text)}</span>`;
        b.addEventListener('click', () => onOption(letter, b));
        box.append(b);
      });
    }

    if (q.fix) {                         // a wrong answer from before still needs fixing
      play.locked = true;
      showFeedback({ correct: false, answer: q.fix.answer, answer_text: q.fix.answer_text, why: q.fix.why, fix: q.fix }, true);
      return;
    }
    if (q.seconds_total) startQuestionTimer(q.seconds_left, q.seconds_total);
    else if (q.run?.seconds_left !== undefined && q.mode === 'exam') startExamTimer(q.run.seconds_left);
    else $('#timer').hidden = true;
  }

  function onOption(letter, button) {
    if (play.fixing) return submitFix({ choice: letter }, button);
    if (play.locked) return;
    button.classList.add('picked');
    submitAnswer({ choice: letter });
  }
  $('#qTyped').addEventListener('submit', e => {
    e.preventDefault();
    if (play.locked || !$('#qInput').value.trim()) return;
    submitAnswer({ text: $('#qInput').value });
  });

  async function submitAnswer(payload) {
    play.locked = true;
    stopQuestionTimer();
    $('#qInput').disabled = true;
    document.querySelectorAll('#qOptions .option').forEach(b => { b.disabled = true; });
    let res;
    try {
      res = await api('/api/arena/answer', { ask_id: play.question.ask_id, ...payload });
    } catch (error) {
      toast(error.message);
      return;
    }
    if (res.summary) return showSummary(res.summary);
    play.answered += 1;
    play.right += res.correct ? 1 : 0;
    play.xp += res.xp;
    play.finished = !!res.finished;
    const from = payload.choice ? document.querySelector(`#qOptions .option[data-letter="${payload.choice}"]`)
      : play.question.typed ? $('#qInput') : $('#qCard');
    liveScore(res, from);
    if (res.fixed) renderFixedDots(res.fixed, true);
    play.peel = !!res.cleared;
    const combo = $('#comboBadge');
    combo.hidden = res.combo < 2;
    if (res.combo >= 2) { combo.textContent = `Combo ×${res.combo}`; combo.style.animation = 'none'; void combo.offsetWidth; combo.style.animation = ''; }

    if (play.question.mode === 'exam') {          // no feedback in exams: just turn the page
      await sleep(700);
      return nextQuestion();
    }
    showFeedback(res);
    (res.new_badges || []).forEach(b => toast(`Badge unlocked: ${b.name}`, 2800));
    if (res.leveled_up) { $('#levelName').textContent = `You're now ${res.rank.name}.`; $('#levelDialog').showModal(); }
  }

  function showFeedback(res, resumed = false) {
    const fb = $('#feedback');
    fb.hidden = false;
    fb.style.animation = 'none'; void fb.offsetWidth; fb.style.animation = '';
    document.querySelectorAll('#qOptions .option').forEach(b => {
      b.disabled = true;
      if (b.dataset.letter === res.answer && !res.fix) b.classList.add('correct');
      else if (b.classList.contains('picked') && !res.correct) b.classList.add('wrong');
    });
    const verdict = $('#verdict');
    verdict.className = 'verdict ' + (res.correct ? 'good' : 'bad');
    verdict.textContent = resumed ? 'Fix this one before you move on.'
      : res.correct ? (res.cleared ? 'Correct — cleared from your Mistake Bank!' : 'Correct!')
        : res.timed_out ? 'Time’s up.' : 'Not quite.';
    const answerLine = res.correct || !res.answer_text ? '' : `Answer: <b>${inline(res.answer_text)}</b>. `;
    $('#why').innerHTML = res.why ? answerLine + inline(res.why) : '';

    if (res.fix) {
      play.fixing = true;
      if (res.fix.type === 'type') {
        $('#fixForm').hidden = false;
        $('#fixLabel').textContent = res.fix.text;
        $('#fixInput').value = '';
        setTimeout(() => $('#fixInput').focus(), 60);
      } else {
        $('#fixTapLabel').hidden = false;
        $('#fixTapLabel').textContent = res.fix.text;
        document.querySelectorAll('#qOptions .option').forEach(b => {
          b.disabled = b.classList.contains('wrong');
          b.classList.remove('correct');
        });
      }
      return;
    }
    play.fixing = false;
    $('#nextBtn').hidden = false;
    $('#nextBtn').textContent = play.finished ? 'See results' : 'Next';
    $('#nextBtn').focus({ preventScroll: true });
  }

  async function submitFix(payload, button) {
    const res = await api('/api/arena/fix', { ask_id: play.question.ask_id, ...payload }).catch(e => { toast(e.message); return null; });
    if (!res) return;
    if (!res.ok) {
      const el = button || $('#fixInput');
      el.classList.remove('wrong', 'bad'); void el.offsetWidth;
      el.classList.add(button ? 'wrong' : 'bad');
      if (button) button.disabled = true;
      return;
    }
    play.fixing = false;
    if (button) { button.classList.add('correct'); }
    document.querySelectorAll('#qOptions .option').forEach(b => { b.disabled = true; });
    $('#fixForm').hidden = true;
    $('#fixTapLabel').hidden = true;
    $('#verdict').className = 'verdict good';
    $('#verdict').textContent = 'Locked in. It will come back in your Mistake Bank.';
    $('#nextBtn').hidden = false;
    $('#nextBtn').textContent = 'Next';
    $('#nextBtn').focus({ preventScroll: true });
  }
  $('#fixForm').addEventListener('submit', e => {
    e.preventDefault();
    if ($('#fixInput').value.trim()) submitFix({ text: $('#fixInput').value });
  });
  $('#nextBtn').addEventListener('click', async () => {
    if (play?.peel) {                       // cleared from the Mistake Bank: the note peels off
      $('#qCard').classList.add('peel');
      await sleep(reduceMotion ? 0 : 800);
    }
    nextQuestion();
  });

  // Points go live after every answer, to whoever earned them.
  function liveScore(res, from) {
    const mode = play.question.mode;
    const xpFormat = n => `${n < 0 ? '−' : ''}${Math.abs(n)} XP`;
    if (mode === 'duel') {
      clashSwords($('#swords'), res.correct ? 'lean-me' : null);
      if (res.correct) flyPoints('+1', from, $('#dbMeScore'), 'blue').then(() => countTo($('#dbMeScore'), res.run.correct));
      countTo($('#playXp'), play.xp, xpFormat);
    } else if (mode === 'daily') {
      const gained = res.run.score - Number($('#dailyPoints').dataset.value || 0);
      const done = () => { countTo($('#dailyPoints'), res.run.score); updateDailyRank(res.run.score); };
      gained > 0 ? flyPoints(`+${gained}`, from, $('#dailyPoints'), 'gold').then(done) : done();
      countTo($('#playXp'), play.xp, xpFormat);
    } else if (mode === 'exam') {
      const dot = $('#answerSheet').children[res.run.pos - 1];
      flyPoints('●', from, dot, 'ink').then(() => dot?.classList.add('done'));
    } else if (mode === 'trial') {
      const seal = $('#answerSheet').children[res.run.pos - 1];
      if (res.correct) flyPoints('✦', from, seal, 'gold').then(() => seal?.classList.add('done'));
      else { seal?.classList.add('broken'); $('.trial-mask').classList.add('angry'); }
      countTo($('#playXp'), play.xp, xpFormat);
    } else {
      const text = `${res.xp > 0 ? '+' : res.xp < 0 ? '−' : '±'}${Math.abs(res.xp)} XP`;
      flyPoints(text, from, $('#playXp'), res.xp < 0 ? 'minus' : '').then(() => countTo($('#playXp'), play.xp, xpFormat));
    }
  }

  function renderFixedDots(fixed, animate = false) {
    if (!fixed) return;
    const dots = Array.from({ length: fixed.needed }, (_, i) =>
      `<i class="${i < fixed.done ? 'on' : ''}${animate && i === fixed.done - 1 ? ' just' : ''}"></i>`).join('');
    $('#fixedDots').innerHTML = `<span>Fixed ${fixed.done} of ${fixed.needed}</span>${dots}`;
  }

  function buildAnswerSheet(run) {
    const sheet = $('#answerSheet');
    if (sheet.children.length !== run.total) sheet.innerHTML = '<i></i>'.repeat(run.total);
    [...sheet.children].forEach((dot, i) => {
      dot.classList.toggle('done', i < run.pos);
      dot.classList.toggle('now', i === run.pos);
    });
  }

  async function updateDailyRank(score) {
    try {
      const board = await api('/api/leaderboard?period=daily');
      const ahead = board.rows.filter(r => !r.me && r.value > score).length;
      const el = $('#dailyRank');
      const text = `#${ahead + 1}`;
      if (el.textContent !== text) { el.textContent = text; bump(el); }
    } catch { }
  }

  $('#quitPlay').addEventListener('click', () => {
    if (!play) return loadHome();
    if (!play.runId && play.answered) return showSessionSummary();
    if (play.runId && play.mode !== 'exam') toast('Your progress is saved. The clock keeps running.');
    loadHome();
  });

  addEventListener('keydown', e => {
    if ($('#playView').hidden || e.target.matches('input, textarea')) return;
    const idx = '1234'.indexOf(e.key) >= 0 ? '1234'.indexOf(e.key) : 'abcd'.indexOf(e.key.toLowerCase());
    if (idx >= 0 && e.key.length === 1) document.querySelectorAll('#qOptions .option')[idx]?.click();
    if (e.key === 'Enter' && !$('#nextBtn').hidden) { e.preventDefault(); $('#nextBtn').click(); }
  });

  // ---------------------------------------------------------------- timers
  let questionTimer = null, examTimer = null, rivalTimer = null;

  // setInterval (not requestAnimationFrame) so the clock keeps running in background tabs.
  function runTimer(seconds, total, onTick, onEnd) {
    const end = Date.now() + seconds * 1000;
    const handle = { id: null };
    const step = () => {
      const left = Math.max(0, (end - Date.now()) / 1000);
      onTick(left, total);
      if (left <= 0) { clearInterval(handle.id); onEnd(); }
    };
    handle.id = setInterval(step, 100);
    step();
    return handle;
  }
  function paintTimer(left, total, label) {
    $('#timer').hidden = false;
    $('#timerFill').style.transform = `scaleX(${total ? left / total : 0})`;
    $('#timer').classList.toggle('low', left < Math.min(5, total * .25));
    $('#timerText').textContent = label;
  }
  function startQuestionTimer(left, total) {
    questionTimer = runTimer(left, total,
      (l, t) => {
        paintTimer(l, t, `${Math.ceil(l)}s`);
        if (play.mode === 'trial') $('.trial-mask').classList.toggle('angry', l < 4);   // the Guardian grows impatient
      },
      () => { if (!play.locked) submitAnswer(play.question.typed ? { text: '' } : { choice: null }); });
  }
  function startExamTimer(left) {
    if (examTimer) return;           // one clock for the whole exam
    const total = NOVA.arena.exam_questions * NOVA.arena.exam_seconds_per_question;
    const clock = $('#paperClock');
    examTimer = runTimer(left, total,
      l => {
        const s = Math.ceil(l);
        clock.textContent = `Time left ${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
        clock.classList.toggle('low', s < 60);
      },
      () => { examTimer = null; nextQuestion(); });
  }
  function stopQuestionTimer() {
    if (questionTimer) clearInterval(questionTimer.id);
    questionTimer = null;
  }
  function stopTimers() {
    stopQuestionTimer();
    if (examTimer) clearInterval(examTimer.id);
    examTimer = null;
    clearInterval(rivalTimer);
    rivalTimer = null;
    $('#timer').hidden = true;
  }

  // Duel: the rival's score is live. When it goes up, their points fly to their side.
  async function pollRival() {
    const update = async () => {
      if (!play?.duelId) return;
      try {
        const { duel } = await api(`/api/duels/${play.duelId}`);
        const them = duel.them;
        $('#dbThemName').textContent = them.name || `Code ${duel.code}`;
        $('#dbThemAv').textContent = them.name ? them.name[0].toUpperCase() : '?';
        if (play.themScore === undefined) {
          countTo($('#dbThemScore'), them.correct);
        } else if (them.correct > play.themScore) {
          clashSwords($('#swords'), 'lean-them');
          flyPoints(`+${them.correct - play.themScore}`, $('#dbThemAv'), $('#dbThemScore'), 'red')
            .then(() => countTo($('#dbThemScore'), them.correct));
        }
        play.themScore = them.correct;
        $('#rival').hidden = false;
        $('#rival').textContent = !them.name ? `Waiting for a friend with code ${duel.code}`
          : !them.joined ? `${them.name} hasn't started yet`
            : them.done ? `${them.name} has finished`
              : `${them.name} is on question ${them.pos + 1} of ${duel.total}`;
      } catch { }
    };
    await update();
    rivalTimer = setInterval(update, 2000);
  }

  // --------------------------------------------------------------- results
  function headline(to, format) {
    const el = document.querySelector('#result .headline-num');
    if (!el) return;
    el.dataset.value = 0;
    el.textContent = format(0);
    setTimeout(() => countTo(el, to, format), 250);
  }

  function showSessionSummary(message) {
    stopTimers();
    $('#result').innerHTML = `<p class="eyebrow">${esc(MODE_NAMES[play.mode])}</p>` +
      `<span class="headline-num"></span>` +
      `<p>${play.answered} answered · ${play.right} right</p>` + (message ? `<p>${esc(message)}</p>` : '');
    headline(play.xp, n => `${n >= 0 ? '+' : '−'}${Math.abs(n)} XP`);
    $('#report').innerHTML = '';
    $('#playAgain').hidden = play.mode === 'review' && !!message;
    $('#playAgain').onclick = () => startLearning(play.mode, play.topic);
    show('summaryView');
  }

  function showSummary(s) {
    stopTimers();
    const again = $('#playAgain');
    again.hidden = false;
    $('#report').innerHTML = '';
    setModeLook(s.kind);
    if (s.kind === 'daily') {
      $('#result').innerHTML = `<p class="eyebrow">Daily Challenge · ${new Date().toLocaleDateString('en', { day: 'numeric', month: 'long' })}</p>` +
        `<span class="headline-num"></span><p>points</p>` +
        `<p>${s.correct} / ${s.total} correct · ${fmtTime(s.seconds)}</p><p id="dailyPlace"></p>`;
      headline(s.score, n => n.toLocaleString());
      again.hidden = true;
      api('/api/leaderboard?period=daily').then(b => {
        if (b.me) $('#dailyPlace').textContent = `You're #${b.me.place} of ${b.rows.length} today.`;
      }).catch(() => { });
    } else if (s.kind === 'exam') {
      $('#result').innerHTML = `<p class="paper-kicker">${esc(NOVA.appName)} Examination · Result</p>` +
        `<p class="paper-candidate">Candidate: ${esc(me?.user.username || '')} · Mixed paper</p>` +
        `<span class="stamp">${esc(s.grade)}</span>` +
        `<p class="marks"><span class="headline-num"></span> / ${s.total} marks · ${s.percent}%</p>` +
        `<p>Time taken: ${fmtTime(s.seconds)}</p>`;
      headline(s.correct, n => String(n));
      again.textContent = 'New exam';
      again.onclick = () => showExamCover();
      renderExamReport(s);
    } else if (s.kind === 'trial') {
      const passed = s.correct === s.total;
      if (passed) window.novaGuardian?.(true);
      const maskSvg = $('.trial-mask').outerHTML.replace('trial-mask watch', 'trial-mask intro');
      $('#result').innerHTML = maskSvg + `<p class="eyebrow">${esc(NOVA.egg.name)}</p>` +
        `<span class="headline-num"></span><p>${esc(passed ? NOVA.egg.pass : NOVA.egg.fail)}</p>`;
      headline(s.correct, n => `${n} / ${s.total}`);
      again.hidden = true;
    } else if (s.kind === 'duel') {
      renderDuelResult(s.duel);
      again.textContent = 'New duel';
      again.onclick = () => { loadHome(); openDuels(); };
    }
    if (s.kind === 'daily') again.onclick = null;
    if (s.kind !== 'exam' && s.kind !== 'duel') again.textContent = 'Play again';
    show('summaryView');
  }

  function renderExamReport(s) {
    const bars = s.topics.map(t => {
      const color = t.percent >= 80 ? 'var(--success)' : t.percent >= 50 ? 'var(--fire)' : 'var(--danger)';
      return `<div class="m-row" style="cursor:default"><b>${esc(t.topic)}</b><span class="m-bar"><span style="width:${t.percent}%;background:${color}"></span></span>` +
        `<span class="m-pct">${t.correct}/${t.total}</span><span class="m-tag"></span></div>`;
    }).join('');
    const items = s.questions.map((q, i) => `<li class="${q.correct ? '' : 'no'}">` +
      `<div class="r-head"><span>${i + 1}. ${esc(q.topic)}</span><span>${q.seconds === null ? 'Not answered' : fmtTime(q.seconds)} · ${q.correct ? '✓' : '✗'}</span></div>` +
      `<p class="r-q">${inline(q.question)}</p>` +
      `<p class="r-a">${q.correct ? '' : `You: <b>${esc(q.given ?? '—')}</b> · `}Answer: <b>${esc(q.answer)}. ${inline(q.answer_text)}</b></p>` +
      (q.correct ? '' : `<p class="r-a">${inline(q.why)}</p>`) + `</li>`).join('');
    $('#report').innerHTML = `<h2 class="section-title">By topic</h2><div class="topic-bars">${bars}</div>` +
      `<h2 class="section-title">Every question</h2><ol class="report">${items}</ol>`;
  }

  let resultPoll = null;
  function renderDuelResult(duel) {
    const you = duel.you, them = duel.them;
    const title = { won: 'You won!', lost: 'You lost.', tied: 'It’s a tie.', waiting: 'Waiting for your rival', your_turn: 'Your turn' }[duel.status];
    const stake = duel.status === 'won' ? `+${duel.stake} XP taken from ${esc(them.name)}`
      : duel.status === 'lost' ? `${esc(them.name)} takes up to ${duel.stake} XP from you` : '';
    const won = duel.status === 'won', lost = duel.status === 'lost';
    const theirScore = them.done ? them.correct : `${them.correct}<span class="waiting-dots"></span>`;
    $('#result').innerHTML = `<svg class="swords${won ? ' lean-me' : lost ? ' lean-them' : ''}" viewBox="0 0 120 120"><use href="#sword" class="sword-l"/><use href="#sword" class="sword-r"/></svg>` +
      `<p class="eyebrow">Duel · ${esc(duel.topic)}</p><h1>${title}</h1>` +
      `<div class="versus"><div class="v-me${won ? ' winner' : ''}"><span class="avatar big">${esc(you.name[0].toUpperCase())}</span><b>${esc(you.name)}</b>` +
      `<strong>${you.correct}</strong><small>${fmtTime(you.seconds)}</small></div><em>vs</em>` +
      `<div class="v-them${lost ? ' winner' : ''}"><span class="avatar big">${esc((them.name || '?')[0].toUpperCase())}</span><b>${esc(them.name || 'Anyone')}</b>` +
      `<strong>${theirScore}</strong><small>${them.done ? fmtTime(them.seconds) : them.joined ? `on question ${them.pos + 1}` : 'not started'}</small></div></div>` +
      (stake ? `<p>${stake}</p>` : '') +
      (!them.name ? `<p class="code-box">Share this code with a friend<b>${esc(duel.code)}</b></p>` : '');
    // The stake flies from the loser to the winner, live.
    if ((won || lost) && !reduceMotion) {
      const [fromEl, toEl] = won ? ['.v-them .avatar', '.v-me .avatar'] : ['.v-me .avatar', '.v-them .avatar'];
      setTimeout(() => flyPoints(`${duel.stake} XP`, $(fromEl), $(toEl), 'gold'), 500);
    }
    clearInterval(resultPoll);
    if (duel.status === 'waiting') {
      resultPoll = setInterval(async () => {
        if ($('#summaryView').hidden) return clearInterval(resultPoll);
        try {
          const { duel: fresh } = await api(`/api/duels/${duel.id}`);
          if (fresh.status !== 'waiting' || fresh.them.pos !== them.pos || fresh.them.name !== them.name || fresh.them.correct !== them.correct) {
            renderDuelResult(fresh);
            if (fresh.status === 'won') toast(`You beat ${fresh.them.name}!`);
          }
        } catch { }
      }, 3000);
    }
  }
  $('#backHome').addEventListener('click', () => loadHome());

  // ---------------------------------------------------------------- duels
  async function openDuels() {
    $('#codeBox').hidden = true;
    $('#duelStatus').textContent = '';
    $('#duelStatus').classList.remove('error');
    $('#duelDialog').showModal();
    loadDuels();
  }
  async function loadDuels() {
    const list = $('#duelList');
    try {
      const { duels } = await api('/api/duels');
      if (!duels.length) { list.innerHTML = '<li><span>No duels yet. Challenge someone!</span></li>'; return; }
      list.innerHTML = duels.map(d => {
        const rival = d.them.name || `code ${d.code}`;
        const label = { won: '<span class="status-won">Won</span>', lost: '<span class="status-lost">Lost</span>', tied: 'Tied', waiting: 'Waiting…' }[d.status];
        const action = d.status === 'your_turn' ? `<button class="btn" data-play="${d.id}">Play</button>`
          : `<button class="btn btn-quiet" data-view="${d.id}">${label}</button>`;
        return `<li><span>vs ${esc(rival)}<small>${esc(d.topic)} · ${d.total} questions</small></span>${action}</li>`;
      }).join('');
    } catch (error) {
      list.innerHTML = `<li><span>${esc(error.message)}</span></li>`;
    }
  }
  $('#duelList').addEventListener('click', async e => {
    const playBtn = e.target.closest('[data-play]'), viewBtn = e.target.closest('[data-view]');
    try {
      if (playBtn) {
        const r = await api('/api/duels/join', { duel_id: Number(playBtn.dataset.play) });
        $('#duelDialog').close();
        startRun(r.run_id, 'duel', r.duel_id);
      } else if (viewBtn) {
        const { duel } = await api(`/api/duels/${viewBtn.dataset.view}`);
        $('#duelDialog').close();
        setModeLook('duel');
        renderDuelResult(duel);
        $('#report').innerHTML = '';
        $('#playAgain').hidden = false;
        $('#playAgain').textContent = 'New duel';
        $('#playAgain').onclick = () => { loadHome(); openDuels(); };
        show('summaryView');
      }
    } catch (error) { toast(error.message); }
  });
  $('#duelForm').addEventListener('submit', async e => {
    e.preventDefault();
    const opponent = $('#duelOpponent').value.trim();
    try {
      const r = await api('/api/duels', { opponent, topic: $('#duelTopic').value });
      $('#duelDialog').close();
      $('#duelOpponent').value = '';
      toast(opponent ? `Challenge sent to ${opponent}. Your round starts now.` : `Duel code ${r.code}. Your round starts now.`, 3000);
      startRun(r.run_id, 'duel', r.duel_id);
    } catch (error) {
      $('#duelStatus').textContent = error.message;
      $('#duelStatus').classList.add('error');
    }
  });
  $('#joinForm').addEventListener('submit', async e => {
    e.preventDefault();
    try {
      const r = await api('/api/duels/join', { code: $('#joinCode').value });
      $('#duelDialog').close();
      $('#joinCode').value = '';
      startRun(r.run_id, 'duel', r.duel_id);
    } catch (error) {
      $('#duelStatus').textContent = error.message;
      $('#duelStatus').classList.add('error');
    }
  });

  // ------------------------------------------------------------------ start
  loadHome().catch(() => showAuth());
})();
