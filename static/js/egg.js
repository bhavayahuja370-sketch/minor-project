// The Nova Guardian: mask animations and the hidden easter egg (shared by every page).
// Text comes from content.py EASTER_EGG via window.NOVA.egg.
(() => {
  const EGG = window.NOVA?.egg;
  if (!EGG) return;
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const root = document.documentElement;

  // ---- Gold mask once the trial is passed -------------------------------
  window.novaGuardian = on => {
    root.classList.toggle('guardian', !!on);
    try { on ? localStorage.setItem('nova-guardian', '1') : localStorage.removeItem('nova-guardian'); } catch { }
  };
  try { if (localStorage.getItem('nova-guardian') === '1') root.classList.add('guardian'); } catch { }

  // ---- The mask watches your cursor (.watch masks) -----------------------
  const watchers = [...document.querySelectorAll('.logo-mark.watch')];
  if (watchers.length && !reduceMotion) {
    addEventListener('pointermove', e => {
      for (const m of watchers) {
        const r = m.getBoundingClientRect();
        if (!r.width) continue;
        const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, pull = Math.min(1, d / 400);
        m.querySelector('.nm-eyes').style.transform = `translate(${(dx / d * 1.8 * pull).toFixed(2)}px, ${(dy / d * 1.2 * pull).toFixed(2)}px)`;
      }
    }, { passive: true });
  }

  // ---- Layer 1: click a big mask 5 times quickly -> it wakes and whispers --
  let clicks = [], awakened = false;
  function whisper(mask, text) {
    const r = mask.getBoundingClientRect();
    const w = document.createElement('div');
    w.className = 'egg-whisper';
    w.textContent = text;
    w.style.left = r.left + r.width / 2 + 'px';
    w.style.top = r.bottom + 10 + 'px';
    document.body.append(w);
    setTimeout(() => w.classList.add('out'), 4200);
    setTimeout(() => w.remove(), 4800);
  }
  document.querySelectorAll('.logo-mark.big, .logo-mark.hero-mask').forEach(mask => {
    mask.addEventListener('click', () => {
      const now = Date.now();
      clicks = clicks.filter(t => now - t < 1600).concat(now);
      mask.classList.remove('scan'); void mask.getBoundingClientRect(); mask.classList.add('scan');
      if (clicks.length >= 5) {
        clicks = [];
        awakened = true;
        mask.classList.remove('awake'); void mask.getBoundingClientRect(); mask.classList.add('awake');
        whisper(mask, EGG.awaken_hint);
      }
    });
    // Phones have no arrow keys: after waking it, hold the mask for 2 seconds.
    let hold;
    mask.addEventListener('pointerdown', () => { hold = setTimeout(() => { if (awakened) awaken(); }, 2000); });
    ['pointerup', 'pointerleave', 'pointercancel'].forEach(ev => mask.addEventListener(ev, () => clearTimeout(hold)));
  });

  // ---- Layer 2: the secret code anywhere -> the Guardian awakens ---------
  const CODE = ['arrowup', 'arrowup', 'arrowdown', 'arrowdown', 'arrowleft', 'arrowright', 'arrowleft', 'arrowright', 'b', 'a'];
  let step = 0;
  addEventListener('keydown', e => {
    if (e.target.closest?.('input, textarea, select, [contenteditable]')) return;
    const key = e.key.toLowerCase();
    step = key === CODE[step] ? step + 1 : key === CODE[0] ? 1 : 0;
    if (step === CODE.length) { step = 0; awaken(); }
  });

  // ---- The awakening scene ------------------------------------------------
  let open = false;
  async function awaken() {
    if (open) return;
    open = true;
    const source = document.querySelector('svg.logo-mark');
    const overlay = document.createElement('div');
    overlay.className = 'egg-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-label', EGG.name);
    const mask = source.cloneNode(true);
    mask.setAttribute('class', 'logo-mark egg-mask intro');
    overlay.append(mask);
    overlay.insertAdjacentHTML('beforeend',
      `<p class="egg-title"></p><div class="egg-lines"></div><div class="egg-actions">` +
      `<button class="btn btn-quiet" data-egg="no"></button><button class="btn egg-go" data-egg="yes"></button></div>`);
    overlay.querySelector('.egg-title').textContent = EGG.name;
    overlay.querySelector('[data-egg=no]').textContent = EGG.decline;
    overlay.querySelector('[data-egg=yes]').textContent = EGG.accept;
    document.body.append(overlay);
    requestAnimationFrame(() => overlay.classList.add('in'));

    const close = () => {
      overlay.classList.remove('in');
      setTimeout(() => { overlay.remove(); open = false; }, 450);
      removeEventListener('keydown', onKey);
    };
    const onKey = e => { if (e.key === 'Escape') close(); };
    addEventListener('keydown', onKey);
    overlay.querySelector('[data-egg=no]').addEventListener('click', close);
    overlay.querySelector('[data-egg=yes]').addEventListener('click', () => {
      close();
      if (window.novaStartTrial) window.novaStartTrial();
      else location.href = '/arena?trial=1';
    });

    // type the lines one by one
    await sleep(reduceMotion ? 0 : 1500);
    const box = overlay.querySelector('.egg-lines');
    for (const line of EGG.awaken_lines) {
      const p = document.createElement('p');
      box.append(p);
      if (reduceMotion) { p.textContent = line; continue; }
      for (const ch of line) { p.textContent += ch; await sleep(28); }
      await sleep(350);
    }
    overlay.classList.add('ready');
    overlay.querySelector('.egg-go').focus();
  }
})();
