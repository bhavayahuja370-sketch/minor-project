// Shared by chat, arena and Code Field: the topic backdrop, the glass lens +
// header switch, and the full-screen click effects.
// Colours and code symbols per topic come from content.py (TOPICS[*].look).
(() => {
  const NOVA = window.NOVA || {};
  const looks = NOVA.looks || {};
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const root = document.documentElement;
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  // ---------------------------------------------------------------- backdrop
  const bd = document.querySelector('.backdrop');
  let glyphs = [];
  if (bd) {
    bd.innerHTML = '<div class="aurora"><i></i><i></i><i></i></div><div class="grid-dots"></div><div class="glyphs"></div><div class="grain"></div>';
    const box = bd.querySelector('.glyphs');
    let seed = 11;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;   // same layout every visit
    const count = innerWidth < 700 ? 9 : 16;          // few, small and faint: minimal, not busy
    for (let i = 0; i < count; i++) {
      const s = document.createElement('span');
      s.style.left = (4 + rnd() * 80).toFixed(1) + '%';  // stays clear of the topic rail on the right
      s.style.top = (6 + rnd() * 84).toFixed(1) + '%';
      s.style.fontSize = Math.round(11 + rnd() * 11) + 'px';
      s.style.setProperty('--d', (20 + rnd() * 24).toFixed(1) + 's');
      s.style.setProperty('--delay', (-rnd() * 20).toFixed(1) + 's');
      s.style.setProperty('--o', (0.05 + rnd() * 0.06).toFixed(2));
      s.style.setProperty('--r', '0deg');
      box.append(s);
      glyphs.push(s);
    }
  }

  window.novaBackdrop = topic => {
    const look = looks[topic] || looks['Any topic'];
    if (!look) return;
    root.style.setProperty('--art-1', look.colors[0]);
    root.style.setProperty('--art-2', look.colors[1]);
    glyphs.forEach((g, i) => {
      const text = look.glyphs[i % look.glyphs.length];
      if (g.textContent === text) return;
      if (reduce || !g.textContent) { g.textContent = text; return; }
      setTimeout(() => {
        g.classList.add('swap');
        setTimeout(() => { g.textContent = text; g.classList.remove('swap'); }, 320);
      }, i * 22);
    });
  };
  window.novaBackdrop('Any topic');

  // ---------------------------------------------------- glass lens + header
  // The lens sits under the selected item of a group; moving it, it stretches
  // across the gap, then settles. Used by the header switch and the tabs.
  window.novaLens = (group, animate = true) => {
    const lens = group?.querySelector('.lens'), on = group?.querySelector('.on');
    if (!lens || !on || !on.offsetWidth) return;
    const pos = on.offsetLeft, size = on.offsetWidth, last = lens._last;
    if (animate && last && last.pos !== pos && !reduce) {
      const start = Math.min(last.pos, pos), end = Math.max(last.pos + last.size, pos + size);
      lens.animate([
        { left: last.pos + 'px', width: last.size + 'px' },
        { left: start + 'px', width: end - start + 'px', offset: .45 },
        { left: pos + 'px', width: size + 'px' },
      ], { duration: 560, easing: 'cubic-bezier(.3, 1.35, .5, 1)' });
    }
    lens.style.left = pos + 'px';
    lens.style.width = size + 'px';
    lens._last = { pos, size };
  };
  const navSwitch = document.querySelector('.nav-switch');
  if (navSwitch) {
    const place = () => window.novaLens(navSwitch, false);
    requestAnimationFrame(place);
    addEventListener('resize', place);
    document.fonts?.ready.then(place);
    navSwitch.querySelectorAll('a').forEach(a => a.addEventListener('click', e => {
      if (a.classList.contains('on') || e.metaKey || e.ctrlKey || a.getAttribute('href') === '/code') return;
      e.preventDefault();
      navSwitch.querySelectorAll('a').forEach(x => x.classList.toggle('on', x === a));
      window.novaLens(navSwitch);
      setTimeout(() => { location.href = a.href; }, 280);
    }));
  }

  // ------------------------------------------------------- full-screen FX
  const center = el => {
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
  };
  const layer = cls => {
    const d = document.createElement('div');
    d.className = 'fx ' + cls;
    d.setAttribute('aria-hidden', 'true');
    document.body.append(d);
    return d;
  };
  const TROPHY = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4Z"/><path d="M17 5h3v2a3 3 0 0 1-3 3M7 5H4v2a3 3 0 0 0 3 3"/></svg>';

  window.novaFx = {
    // New chat: a glass ripple washes over the screen.
    async ripple(fromEl, midway) {
      if (reduce) return midway?.();
      const { x, y } = center(fromEl);
      const fx = layer('fx-ripple');
      fx.style.setProperty('--x', x + 'px');
      fx.style.setProperty('--y', y + 'px');
      await sleep(320);
      midway?.();
      await sleep(480);
      fx.remove();
    },

    // Flashcards: a deck flies out of the button and fans across the screen.
    async deck(fromEl, then) {
      if (reduce) return then?.();
      const { x, y } = center(fromEl);
      const fx = layer('fx-deck');
      const cx = innerWidth / 2, cy = innerHeight / 2;
      const cards = [-24, -12, 0, 12, 24].map((rot, i) => {
        const c = document.createElement('i');
        c.style.left = x + 'px';
        c.style.top = y + 'px';
        fx.append(c);
        c.animate([
          { transform: 'translate(-50%, -50%) scale(.2) rotate(0deg)', opacity: 0 },
          { transform: `translate(calc(-50% + ${cx - x + (i - 2) * 46}px), calc(-50% + ${cy - y + Math.abs(i - 2) * 10}px)) scale(1) rotate(${rot}deg)`, opacity: 1 },
        ], { duration: 520, delay: i * 50, easing: 'cubic-bezier(.22, 1.3, .36, 1)', fill: 'forwards' });
        return c;
      });
      await sleep(820);
      cards.forEach(c => c.animate([{ opacity: 1 }, { opacity: 0, transform: `translate(calc(-50% + ${cx - x}px), calc(-50% + ${cy - y}px)) scale(.9)` }],
        { duration: 260, easing: 'ease-in', fill: 'forwards' }));
      then?.();
      fx.classList.add('out');
      await sleep(320);
      fx.remove();
    },

    // Arena: a playful colour portal with a bouncing trophy and confetti.
    async portal(fromEl, then) {
      try { sessionStorage.setItem('nova-arrive', 'arena'); } catch { }
      if (reduce) return then?.();
      const { x, y } = center(fromEl);
      const fx = layer('fx-portal');
      fx.style.setProperty('--x', x + 'px');
      fx.style.setProperty('--y', y + 'px');
      fx.innerHTML = `<div class="fx-trophy">${TROPHY}</div><b class="fx-word">Arena</b>`;
      const colors = ['#ffd60a', '#ff9f0a', '#ff375f', '#bf5af2', '#0a84ff', '#30d158'];
      for (let i = 0; i < 26; i++) {
        const c = document.createElement('i');
        const angle = (i / 26) * Math.PI * 2 + Math.random() * .3, dist = 160 + Math.random() * 260;
        c.style.background = colors[i % colors.length];
        c.style.setProperty('--tx', Math.cos(angle) * dist + 'px');
        c.style.setProperty('--ty', Math.sin(angle) * dist + 'px');
        c.style.setProperty('--rot', Math.round(Math.random() * 720 - 360) + 'deg');
        c.style.animationDelay = 300 + Math.random() * 150 + 'ms';
        if (i % 3 === 0) c.classList.add('star');
        fx.append(c);
      }
      await sleep(1050);
      then?.();
    },

    // Code Field: the screen fills from the click, < / > snap together and a
    // few lines of code type themselves out.
    async code(fromEl, then) {
      try { sessionStorage.setItem('nova-arrive', 'code'); } catch { }
      if (reduce) return then?.();
      const { x, y } = center(fromEl);
      const fx = layer('fx-code');
      fx.style.setProperty('--x', x + 'px');
      fx.style.setProperty('--y', y + 'px');
      fx.innerHTML = '<div class="fx-brackets"><b class="l">&lt;</b><b class="s">/</b><b class="r">&gt;</b></div>' +
        '<pre class="fx-lines"></pre><b class="fx-word"></b>';
      fx.querySelector('.fx-word').textContent = NOVA.codeName || '';
      const pre = fx.querySelector('.fx-lines');
      const lines = NOVA.codeIntro || [];
      await sleep(380);
      for (const l of lines) {                       // type each line, a few characters at a time
        const row = document.createElement('span');
        pre.append(row);
        for (let i = 0; i <= l.length; i += 3) { row.textContent = l.slice(0, i); await sleep(14); }
        row.textContent = l;
        pre.append('\n');
      }
      await sleep(260);
      then?.();
    },
  };

  // Opening Code Field from any link plays the code animation first.
  document.addEventListener('click', e => {
    const a = e.target.closest('a[href="/code"]');
    if (!a || location.pathname === '/code' || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    if (navSwitch && navSwitch.contains(a)) {
      navSwitch.querySelectorAll('a').forEach(x => x.classList.toggle('on', x === a));
      window.novaLens(navSwitch);
    }
    window.novaFx.code(a, () => { location.href = '/code'; });
  });

  // Arriving through an effect: the screen opens up again.
  try {
    const arrive = sessionStorage.getItem('nova-arrive');
    if (arrive === 'arena' && location.pathname === '/arena') {
      sessionStorage.removeItem('nova-arrive');
      if (!reduce) {
        const fx = layer('fx-portal fx-arrive');
        fx.innerHTML = `<div class="fx-trophy">${TROPHY}</div>`;
        setTimeout(() => fx.remove(), 900);
      }
    } else if (arrive === 'code' && location.pathname === '/code') {
      sessionStorage.removeItem('nova-arrive');
      if (!reduce) {
        const fx = layer('fx-code fx-code-open');
        fx.innerHTML = '<div class="fx-brackets"><b class="l">&lt;</b><b class="s">/</b><b class="r">&gt;</b></div>';
        setTimeout(() => fx.remove(), 900);
      }
    }
  } catch { }
})();
