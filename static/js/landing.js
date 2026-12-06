// Landing page: the spinning titanium phone, the changing topic word, counting numbers,
// "try a question", scroll reveals, name + start. All words come from LANDING in content.py.
(() => {
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---- The phone's status bar shows the real time ----
  const clock = document.getElementById('phoneClock');
  const tick = () => {
    const now = new Date();
    clock.textContent = `${now.getHours() % 12 || 12}:${String(now.getMinutes()).padStart(2, '0')}`;
  };
  if (clock) { tick(); setInterval(tick, 15000); }

  // ---- The phone: slow auto-spin, drag to spin with inertia ----
  const stage = document.getElementById('stage');
  const phone = document.getElementById('phone');
  const sheens = phone.querySelectorAll('.sheen');
  const AUTO_SPEED = 14;            // degrees per second
  let angle = -24, velocity = AUTO_SPEED, dragging = false, lastX = 0, lastT = 0, prev = performance.now();

  function render(now) {
    const dt = Math.min((now - prev) / 1000, .05);
    prev = now;
    if (!dragging) {
      velocity += (AUTO_SPEED - velocity) * Math.min(dt * 1.5, 1);   // ease back to auto speed
      angle += velocity * dt;
    }
    const tilt = -6 + Math.sin(now / 2400) * 3;
    phone.style.transform = `rotateX(${tilt.toFixed(2)}deg) rotateY(${angle.toFixed(2)}deg)`;
    // light slides across the glass and along the brushed metal as it turns
    const shift = (((angle % 180) + 180) % 180) / 180 * 120 - 60;
    sheens.forEach(s => s.style.setProperty('--sheen', shift.toFixed(1) + '%'));
    phone.style.setProperty('--metal', ((((angle % 360) + 360) % 360) / 360 * 100).toFixed(1) + '%');
    if (!reduceMotion) requestAnimationFrame(render);
  }
  requestAnimationFrame(render);

  stage.addEventListener('pointerdown', e => {
    dragging = true; lastX = e.clientX; lastT = e.timeStamp;
    stage.classList.add('dragging');
    stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', e => {
    if (!dragging) return;
    const dx = e.clientX - lastX, dt = Math.max(e.timeStamp - lastT, 1) / 1000;
    angle += dx * .5;
    velocity = Math.max(-600, Math.min(600, (dx * .5) / dt));
    lastX = e.clientX; lastT = e.timeStamp;
    if (reduceMotion) requestAnimationFrame(render);
  });
  const release = () => { dragging = false; stage.classList.remove('dragging'); };
  stage.addEventListener('pointerup', release);
  stage.addEventListener('pointercancel', release);

  // ---- Reveal sections as they scroll into view ----
  const io = new IntersectionObserver(entries => entries.forEach(entry => {
    if (entry.isIntersecting) { entry.target.classList.add('in'); io.unobserve(entry.target); }
  }), { threshold: .2 });
  document.querySelectorAll('.reveal').forEach(el => io.observe(el));

  const L = window.NOVA.landing;
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>');     // `code` in questions

  // ---- Headline: the topic word keeps changing ----
  const rotator = document.getElementById('rotator');
  const words = window.NOVA.tryTopics || [];
  if (rotator && words.length > 1 && !reduceMotion) {
    let index = 0;
    const fit = word => { rotator.style.width = word.getBoundingClientRect().width + 'px'; };
    fit(rotator.querySelector('.word'));
    setInterval(() => {
      if (document.hidden) return;
      const old = rotator.querySelector('.word:not(.out)');
      index = (index + 1) % words.length;
      const word = document.createElement('span');
      word.className = 'word';
      word.textContent = words[index];
      rotator.append(word);
      fit(word);
      old.classList.add('out');
      setTimeout(() => old.remove(), 600);
    }, 2600);
    addEventListener('resize', () => fit(rotator.querySelector('.word:not(.out)')));
  }

  // ---- Proof: the real numbers count up when they come into view ----
  const proof = document.querySelector('.proof');
  if (proof && !reduceMotion) {
    const nums = [...proof.querySelectorAll('[data-count]')];
    nums.forEach(n => { n.textContent = '0'; });
    new IntersectionObserver((entries, obs) => {
      if (!entries[0].isIntersecting) return;
      obs.disconnect();
      const start = performance.now();
      const step = now => {
        const t = Math.min((now - start) / 1400, 1), ease = 1 - Math.pow(1 - t, 3);
        nums.forEach(n => { n.textContent = Math.round(+n.dataset.count * ease); });
        if (t < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }, { threshold: .4 }).observe(proof);
  }

  // ---- Try a question: a real one from content.py, checked on the server ----
  const T = L.try;
  const tryQ = document.getElementById('tryQ'), tryOptions = document.getElementById('tryOptions');
  const tryResult = document.getElementById('tryResult'), tryVerdict = document.getElementById('tryVerdict');
  const tryWhy = document.getElementById('tryWhy'), tryTopic = document.getElementById('tryTopic');
  const tryStreak = document.getElementById('tryStreak'), chips = document.getElementById('tryChips');
  let topic = words[0] || '', streak = 0, busy = false;

  async function loadQuestion() {
    busy = true;
    tryResult.hidden = true;
    tryOptions.innerHTML = '';
    tryQ.classList.add('loading');
    tryQ.textContent = T.loading;
    try {
      const r = await fetch('/api/try?topic=' + encodeURIComponent(topic), { credentials: 'same-origin' });
      if (!r.ok) throw new Error(r.status);
      const q = await r.json();
      tryTopic.textContent = q.topic;
      tryQ.innerHTML = fmt(q.question);
      tryQ.classList.remove('loading');
      tryOptions.innerHTML = q.options.map((o, i) =>
        `<button class="opt" type="button" data-choice="${'ABCD'[i]}" style="--i:${i}"><b>${'ABCD'[i]}</b><span>${fmt(o)}</span></button>`).join('');
    } catch {
      tryQ.textContent = T.error;
    }
    busy = false;
  }

  tryOptions.addEventListener('click', async e => {
    const picked = e.target.closest('.opt');
    if (!picked || busy) return;
    busy = true;
    const buttons = [...tryOptions.querySelectorAll('.opt')];
    buttons.forEach(b => { b.disabled = true; });
    try {
      const r = await fetch('/api/try', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ choice: picked.dataset.choice }),
      });
      const a = await r.json();
      if (!r.ok) throw new Error(a.error);
      buttons.forEach(b => b.classList.add(
        b.dataset.choice === a.answer ? 'right' : b === picked ? 'wrong' : 'faded'));
      streak = a.right ? streak + 1 : 0;
      tryStreak.hidden = streak < 2;
      tryStreak.textContent = T.streak.replace('{n}', streak);
      tryVerdict.className = 'verdict ' + (a.right ? 'right' : 'wrong');
      tryVerdict.textContent = a.right ? T.right : T.wrong.replace('{answer}', a.answer);
      tryWhy.innerHTML = fmt(a.why);
      tryResult.hidden = false;
    } catch {
      tryQ.textContent = T.error;
    }
    busy = false;
  });
  document.getElementById('tryNext').addEventListener('click', () => { if (!busy) loadQuestion(); });
  chips.addEventListener('click', e => {
    const chip = e.target.closest('.chip');
    if (!chip || busy) return;
    chips.querySelectorAll('.chip').forEach(c => {
      c.classList.toggle('on', c === chip);
      c.setAttribute('aria-pressed', c === chip);
    });
    topic = chip.dataset.topic;
    streak = 0;
    tryStreak.hidden = true;
    loadQuestion();
  });
  // load the first question only when the section gets close (no request for people who leave at once)
  new IntersectionObserver((entries, obs) => {
    if (entries[0].isIntersecting) { obs.disconnect(); loadQuestion(); }
  }, { rootMargin: '400px' }).observe(document.getElementById('try'));

  // ---- Feature cards: spotlight + border glow follow the cursor, gentle 3D tilt ----
  document.querySelectorAll('.tile').forEach(tile => {
    tile.addEventListener('pointermove', e => {
      const r = tile.getBoundingClientRect();
      const x = e.clientX - r.left, y = e.clientY - r.top;
      tile.style.setProperty('--mx', x + 'px');
      tile.style.setProperty('--my', y + 'px');
      if (reduceMotion || e.pointerType === 'touch') return;
      tile.style.setProperty('--ry', ((x / r.width - .5) * 6).toFixed(2) + 'deg');
      tile.style.setProperty('--rx', ((.5 - y / r.height) * 6).toFixed(2) + 'deg');
    });
    tile.addEventListener('pointerleave', () => {
      tile.style.setProperty('--rx', '0deg');
      tile.style.setProperty('--ry', '0deg');
    });
  });

  // ---- Name + smooth hand-off to the chat page ----
  const nameInput = document.getElementById('nameInput');
  try { nameInput.value = localStorage.getItem('nova-name') || ''; } catch {}

  function go(url) {
    document.body.classList.add('leaving');
    setTimeout(() => { location.href = url; }, reduceMotion ? 0 : 420);
  }
  document.getElementById('startForm').addEventListener('submit', e => {
    e.preventDefault();
    const name = nameInput.value.trim();
    try { name ? localStorage.setItem('nova-name', name) : localStorage.removeItem('nova-name'); } catch {}
    go('/chat');
  });
  document.querySelectorAll('a[href="/chat"]').forEach(a => a.addEventListener('click', e => {
    e.preventDefault(); go('/chat');
  }));
  // coming back with the browser's Back button shouldn't leave the page faded out
  addEventListener('pageshow', () => document.body.classList.remove('leaving'));
})();
