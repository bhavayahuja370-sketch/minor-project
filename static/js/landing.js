// Landing page: spinning hologram phone, scroll reveals, name + start.
(() => {
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ---- Holographic phone: slow auto-spin, drag to spin with inertia ----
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
    // move the iridescent sheen with the rotation so the light "slides" across
    const shift = (((angle % 180) + 180) % 180) / 180 * 120 - 60;
    sheens.forEach(s => s.style.setProperty('--sheen', shift.toFixed(1) + '%'));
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
