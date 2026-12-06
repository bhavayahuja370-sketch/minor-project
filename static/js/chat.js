// Nova chat app. Settings and text come from window.NOVA (built from content.py).
(() => {
  const NOVA = window.NOVA;
  const $ = sel => document.querySelector(sel);
  const els = {
    thread: $('#thread'), messages: $('#messages'), welcome: $('#welcome'), greeting: $('#greeting'),
    form: $('#composer'), input: $('#input'), send: $('#send'), mic: $('#mic'),
    subject: $('#subject'), level: $('#level'), history: $('#history'),
    sidebar: $('#sidebar'), scrim: $('#scrim'), toast: $('#toast'),
  };
  let conversationId = null;
  let busy = false;

  // ---------------------------------------------------------------- utils
  const esc = s => s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const store = {
    get: k => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch { } },
  };
  let toastTimer;
  function toast(text) {
    els.toast.textContent = text;
    els.toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove('show'), 2200);
  }
  async function api(url, options = {}) {
    const res = await fetch(url, options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(data.error || 'Something went wrong. Please try again.'), { status: res.status });
    return data;
  }
  const icon = path => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${path}</svg>`;
  const ICONS = {
    copy: icon('<rect x="9" y="9" width="11" height="11" rx="2.5"/><path d="M5 15V6.5A2.5 2.5 0 0 1 7.5 4H15"/>'),
    speak: icon('<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/>'),
    stop: icon('<rect x="6" y="6" width="12" height="12" rx="2"/>'),
    trash: icon('<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>'),
  };

  // ------------------------------------------------------- tiny markdown
  function inline(text) {
    return text.split(/(`[^`]+`)/).map(part =>
      /^`[^`]+`$/.test(part)
        ? `<code>${esc(part.slice(1, -1))}</code>`
        : esc(part)
          .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
          .replace(/(^|[\s(])\*(?!\s)(.+?)\*(?=[\s).,!?:;]|$)/g, '$1<em>$2</em>')
    ).join('');
  }
  function markdown(text) {
    const lines = text.replace(/\r/g, '').split('\n');
    const bullet = /^\s*[-*•]\s+/, numbered = /^\s*\d+[.)]\s+/, heading = /^#{1,6}\s+/, fence = /^\s*```/;
    let html = '', i = 0;
    while (i < lines.length) {
      const line = lines[i];
      if (fence.test(line)) {
        const code = []; i++;
        while (i < lines.length && !fence.test(lines[i])) code.push(lines[i++]);
        i++; html += `<pre><code>${esc(code.join('\n'))}</code></pre>`;
      } else if (bullet.test(line) || numbered.test(line)) {
        const re = bullet.test(line) ? bullet : numbered, tag = re === bullet ? 'ul' : 'ol';
        let items = '';
        while (i < lines.length && re.test(lines[i])) items += `<li>${inline(lines[i++].replace(re, ''))}</li>`;
        html += `<${tag}>${items}</${tag}>`;
      } else if (heading.test(line)) {
        html += `<h3>${inline(line.replace(heading, ''))}</h3>`; i++;
      } else if (!line.trim()) {
        i++;
      } else {
        const para = [];
        while (i < lines.length && lines[i].trim() && ![fence, bullet, numbered, heading].some(r => r.test(lines[i]))) para.push(inline(lines[i++]));
        html += `<p>${para.join('<br>')}</p>`;
      }
    }
    return html;
  }

  // ------------------------------------------- fluid glass controls
  // A glass "lens" flows to the chosen option: it stretches across the gap, then settles.
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  function liquidControl(box, select, axis) {
    const items = [...box.querySelectorAll('button[data-value]')];
    const lens = box.querySelector('.lens');
    const [posProp, sizeProp] = axis === 'y' ? ['top', 'height'] : ['left', 'width'];
    const index = () => Math.max(0, items.findIndex(b => b.dataset.value === select.value));
    let last = null;
    function place(animate) {
      const i = index(), b = items[i];
      const pos = axis === 'y' ? b.offsetTop : b.offsetLeft, size = axis === 'y' ? b.offsetHeight : b.offsetWidth;
      if (animate && last && !reduceMotion && (last.pos !== pos)) {
        const start = Math.min(last.pos, pos), end = Math.max(last.pos + last.size, pos + size);
        lens.animate([
          { [posProp]: last.pos + 'px', [sizeProp]: last.size + 'px' },
          { [posProp]: start + 'px', [sizeProp]: end - start + 'px', offset: .45 },
          { [posProp]: pos + 'px', [sizeProp]: size + 'px' },
        ], { duration: 560, easing: 'cubic-bezier(.3, 1.35, .5, 1)' });
      }
      lens.style[posProp] = pos + 'px';
      lens.style[sizeProp] = size + 'px';
      last = { pos, size };
      items.forEach((b, j) => { b.classList.toggle('on', j === i); b.setAttribute('aria-checked', String(j === i)); });
    }
    function choose(i) {
      i = Math.max(0, Math.min(items.length - 1, i));
      if (items[i].dataset.value === select.value) return;
      select.value = items[i].dataset.value;
      select.dispatchEvent(new Event('change'));
    }
    items.forEach((b, i) => b.addEventListener('click', () => { if (!box.dataset.dragged) choose(i); }));
    select.addEventListener('change', () => place(true));
    box.addEventListener('keydown', e => {
      const back = axis === 'y' ? 'ArrowUp' : 'ArrowLeft', fwd = axis === 'y' ? 'ArrowDown' : 'ArrowRight';
      if (e.key === back || e.key === fwd) { e.preventDefault(); choose(index() + (e.key === fwd ? 1 : -1)); }
    });
    addEventListener('resize', () => place(false));
    requestAnimationFrame(() => place(false));
    return { choose, index, items };
  }

  liquidControl($('#levelSwitch'), els.level, 'x');
  const rail = liquidControl($('#topicRail'), els.subject, 'y');

  // The rail also slides: drag it up/down, or scroll over it.
  (() => {
    const box = $('#topicRail');
    let startY = null, moved = false;
    box.addEventListener('pointerdown', e => { startY = e.clientY; moved = false; });
    addEventListener('pointermove', e => {
      if (startY === null) return;
      const dy = e.clientY - startY;
      if (Math.abs(dy) >= 34) {
        moved = true;
        box.classList.add('dragging');
        rail.choose(rail.index() + Math.sign(dy));
        startY = e.clientY;
      }
    });
    addEventListener('pointerup', () => {
      if (moved) { box.dataset.dragged = '1'; setTimeout(() => { delete box.dataset.dragged; }, 50); }
      startY = null;
      box.classList.remove('dragging');
    });
    let wheelLock = 0;
    box.addEventListener('wheel', e => {
      e.preventDefault();
      const now = Date.now();
      if (now - wheelLock < 220 || Math.abs(e.deltaY) < 4) return;
      wheelLock = now;
      rail.choose(rail.index() + Math.sign(e.deltaY));
    }, { passive: false });
  })();

  // Topic change: background re-themes, and the topic name flashes beside the rail.
  els.subject.addEventListener('change', () => {
    window.novaBackdrop?.(els.subject.value);
    const b = rail.items[rail.index()];
    rail.items.forEach(x => x.classList.remove('flash'));
    b.classList.add('flash');
    clearTimeout(b._flash);
    b._flash = setTimeout(() => b.classList.remove('flash'), 1200);
  });
  window.novaBackdrop?.(els.subject.value);

  // ---------------------------------------------------------------- theme
  function setTheme(theme) {
    document.documentElement.dataset.theme = theme;
    store.set('nova-theme', theme);
  }
  $('#themeToggle').addEventListener('click', () =>
    setTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'));

  // ----------------------------------------------------- name & greeting
  function showName() {
    const name = store.get('nova-name') || '';
    const h = new Date().getHours();
    const part = h < 5 ? 'evening' : h < 12 ? 'morning' : h < 17 ? 'afternoon' : 'evening';
    els.greeting.textContent = `Good ${part}${name ? ', ' + name : ''}.`;
    $('#meName').textContent = name || 'Add your name';
    $('#avatar').textContent = name ? name[0].toUpperCase() : '?';
  }
  showName();
  const nameDialog = $('#nameDialog');
  $('#meButton').addEventListener('click', () => {
    $('#nameField').value = store.get('nova-name') || '';
    nameDialog.showModal();
  });
  $('#nameForm').addEventListener('submit', e => {
    e.preventDefault();
    store.set('nova-name', $('#nameField').value.trim());
    showName();
    nameDialog.close();
  });

  // ------------------------------------------------------------- messages
  const QUIZ_HINT = /\n*Tap an option or reply with A, B, C or D\.?\s*$/;

  function disableOldOptions() {
    els.messages.querySelectorAll('.option').forEach(b => { b.disabled = true; });
    els.messages.querySelectorAll('.followups').forEach(f => f.remove());
  }

  const STORED_PREFIX = (NOVA.attach?.stored || '').split('{names}')[0];

  function addMessage(role, text, { followups = [], interactive = true, files = [] } = {}) {
    els.welcome.hidden = true;
    const item = document.createElement('div');
    item.className = `msg ${role}`;
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    item.append(bubble);

    if (role === 'user') {
      // attachments sent with this message (pictures as thumbnails, other files as chips)
      if (files.length) {
        const box = document.createElement('div');
        box.className = 'files';
        files.forEach(f => {
          if (f.kind === 'image') {
            const img = document.createElement('img');
            img.src = f.url;
            img.alt = f.name;
            box.append(img);
          } else {
            const chip = document.createElement('span');
            chip.className = 'file-chip';
            chip.textContent = '📎 ' + f.name;
            box.append(chip);
          }
        });
        item.prepend(box);
      }
      // from saved history: the last line "📎 names" becomes a small file line
      const lines = text.split('\n');
      const stored = lines.length && STORED_PREFIX && lines[lines.length - 1].startsWith(STORED_PREFIX) ? lines.pop() : null;
      bubble.textContent = lines.join('\n').trim();
      if (stored && !files.length) {
        const line = document.createElement('span');
        line.className = 'file-line';
        line.textContent = stored;
        bubble.append(line);
      }
      if (!bubble.textContent.trim()) bubble.remove();
    } else {
      let body = text;
      const isQuiz = QUIZ_HINT.test(text);
      const options = [];
      if (isQuiz) {
        body = text.replace(QUIZ_HINT, '').split('\n').filter(line => {
          const m = line.match(/^([A-D])\.\s+(.*)$/);
          if (m) options.push(m);
          return !m;
        }).join('\n');
      }
      bubble.innerHTML = markdown(body);
      const verdict = text.match(/^\*\*(Correct!|Not quite\.)\*\* The answer is ([A-D])/);
      if (verdict) {
        bubble.classList.add(verdict[1] === 'Correct!' ? 'verdict-good' : 'verdict-bad');
        // colour the options of the quiz this answers: right one green, wrong pick red
        const quizBox = [...els.messages.querySelectorAll('.options')].pop();
        quizBox?.querySelectorAll('.option').forEach(b => {
          const letter = b.querySelector('b').textContent;
          if (letter === verdict[2]) b.classList.add('correct');
          else if (b.classList.contains('picked')) b.classList.add('wrong');
        });
      }

      if (options.length) {
        const box = document.createElement('div');
        box.className = 'options';
        for (const [, letter, label] of options) {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = 'option';
          btn.disabled = !interactive;
          btn.innerHTML = `<b>${letter}</b><span>${inline(label)}</span>`;
          btn.addEventListener('click', () => { btn.classList.add('picked'); send(letter); });
          box.append(btn);
        }
        bubble.append(box);
      }
      if (followups.length) {
        const row = document.createElement('div');
        row.className = 'followups';
        for (const f of followups) {
          const chip = document.createElement('button');
          chip.className = 'chip'; chip.type = 'button'; chip.textContent = f;
          chip.addEventListener('click', () => send(f));
          row.append(chip);
        }
        item.append(row);
      }
      const tools = document.createElement('div');
      tools.className = 'msg-tools';
      tools.innerHTML = `<button class="icon-btn" data-act="copy" aria-label="Copy answer" title="Copy">${ICONS.copy}</button>` +
        (speech.ok ? `<button class="icon-btn" data-act="speak" aria-label="Read aloud" title="Read aloud">${ICONS.speak}</button>` : '');
      tools.addEventListener('click', e => {
        const btn = e.target.closest('button');
        if (!btn) return;
        if (btn.dataset.act === 'copy') navigator.clipboard?.writeText(text).then(() => toast('Copied'), () => toast('Could not copy'));
        if (btn.dataset.act === 'speak') speech.toggle(text, btn);
      });
      item.append(tools);
    }
    els.messages.append(item);
    scrollDown();
    return item;
  }

  function scrollDown() {
    requestAnimationFrame(() => { els.thread.scrollTop = els.thread.scrollHeight; });
  }

  function showTyping() {
    const item = document.createElement('div');
    item.className = 'msg bot';
    item.innerHTML = '<div class="typing" aria-label="Nova is thinking"><i></i><i></i><i></i></div>';
    els.messages.append(item);
    scrollDown();
    return item;
  }

  function setBusy(value) {
    busy = value;
    els.send.disabled = value || (!els.input.value.trim() && !attached.length);
  }

  async function send(raw) {
    const text = (raw ?? els.input.value).trim();
    // attachments go with what you type in the box (not with suggestion / quiz buttons)
    const files = raw === undefined ? attached.slice() : [];
    if ((!text && !files.length) || busy) return;
    disableOldOptions();
    speech.stop();
    addMessage('user', text, { files });
    if (files.length) { attached.length = 0; renderTray(); }
    els.input.value = '';
    autosize();
    setBusy(true);
    const typing = showTyping();
    try {
      const data = await api('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text, subject: els.subject.value, level: els.level.value, conversation_id: conversationId,
          attachments: files.length ? files.map(f => f.payload) : undefined,
        }),
      });
      const isNew = conversationId !== data.conversation_id;
      conversationId = data.conversation_id;
      typing.remove();
      addMessage('bot', data.reply, { followups: data.followups || [] });
      if (isNew) loadHistory();
    } catch (error) {
      typing.remove();
      if (error.status === 404) conversationId = null;
      addMessage('bot', error.message, { interactive: false });
      if (files.length && !attached.length) { attached.push(...files); renderTray(); }   // nothing lost: try again
    } finally {
      setBusy(false);
      if (matchMedia('(pointer: fine)').matches) els.input.focus();
    }
  }

  function newChat() {
    if (busy) return;
    speech.stop();
    conversationId = null;
    els.messages.replaceChildren();
    els.welcome.hidden = false;
    // replay the welcome entrance
    els.welcome.querySelectorAll(':scope > *').forEach(el => { el.style.animation = 'none'; void el.offsetWidth; el.style.animation = ''; });
    markActive();
    closeSidebar();
    els.input.focus();
  }

  // --------------------------------------------------------------- composer
  function autosize() {
    els.input.style.height = 'auto';
    els.input.style.height = Math.min(els.input.scrollHeight, 160) + 'px';
    els.input.style.overflowY = els.input.scrollHeight > 160 ? 'auto' : 'hidden';
    els.send.disabled = busy || (!els.input.value.trim() && !attached.length);
  }

  // ------------------------------------------------------------ attachments
  // Paperclip, drag & drop, or paste a screenshot. Pictures and PDFs go to the
  // AI as they are (big photos are shrunk here first); code / text files are
  // read as text. All limits and text are ATTACH in content.py.
  const A = NOVA.attach;
  const MB = 1024 * 1024;
  const attached = [];                 // [{ name, kind: 'image'|'pdf'|'text', size, url?, lines?, payload }]
  const tray = $('#attachTray'), attachInput = $('#attachInput'), dropZone = $('#dropZone');
  const fillIn = (t, v) => t.replace(/\{(\w+)\}/g, (m, k) => v[k] ?? m);
  const extOf = name => (name.match(/\.[^.]+$/) || [''])[0].toLowerCase();
  const sizeText = n => n < MB ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / MB).toFixed(1)} MB`;
  const toBase64 = blob => new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(',')[1] || '');
    r.onerror = () => reject(r.error);
    r.readAsDataURL(blob);
  });

  // Phone photos are huge: shrink to at most 1600 px (GIFs stay as they are, they may move).
  async function shrink(file) {
    if (file.type === 'image/gif' || !window.createImageBitmap) return file;
    let bitmap;
    try { bitmap = await createImageBitmap(file); } catch { return file; }
    const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    if (scale === 1 && file.size < 1.5 * MB) return file;
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return new Promise(resolve => canvas.toBlob(b => resolve(b || file), 'image/jpeg', 0.86));
  }

  async function prepare(file) {
    const name = file.name || `screenshot-${new Date().toISOString().slice(11, 19).replace(/:/g, '')}.png`;
    const ext = extOf(name);
    if (A.image_types.includes(file.type)) {
      const blob = await shrink(file);
      if (blob.size > A.max_image_mb * MB) throw new Error(fillIn(A.too_big, { name, limit: `${A.max_image_mb} MB` }));
      return { name, kind: 'image', size: blob.size, url: URL.createObjectURL(blob),
        payload: { name, type: blob.type, data: await toBase64(blob) } };
    }
    if (file.type === 'application/pdf' || ext === '.pdf') {
      if (file.size > A.max_pdf_mb * MB) throw new Error(fillIn(A.too_big, { name, limit: `${A.max_pdf_mb} MB` }));
      return { name, kind: 'pdf', size: file.size, payload: { name, type: 'application/pdf', data: await toBase64(file) } };
    }
    if (A.text_extensions.includes(ext)) {
      if (file.size > A.max_text_kb * 1024) throw new Error(fillIn(A.too_big, { name, limit: `${A.max_text_kb} KB` }));
      const text = await file.text();
      return { name, kind: 'text', size: file.size, lines: text.split('\n').length, payload: { name, text } };
    }
    throw new Error(fillIn(A.unsupported, { name }));
  }

  async function addFiles(list) {
    for (const file of [...list]) {
      if (attached.length >= A.max_files) { toast(fillIn(A.too_many, { max: A.max_files })); break; }
      try { attached.push(await prepare(file)); } catch (e) { toast(e.message); }
    }
    renderTray();
    els.input.focus();
  }

  function renderTray() {
    tray.hidden = !attached.length;
    tray.replaceChildren(...attached.map((f, i) => {
      const li = document.createElement('li');
      li.className = 'att';
      const thumb = document.createElement('span');
      thumb.className = 'thumb' + (f.kind === 'pdf' ? ' pdf' : f.kind === 'text' ? ' code' : '');
      if (f.kind === 'image') {
        const img = document.createElement('img');
        img.src = f.url;
        img.alt = '';
        thumb.append(img);
      } else {
        thumb.textContent = f.kind === 'pdf' ? 'PDF' : extOf(f.name).slice(1, 5);
      }
      const meta = document.createElement('span');
      meta.className = 'meta';
      const b = document.createElement('b');
      b.textContent = f.name;
      const s = document.createElement('span');
      s.textContent = f.kind === 'text' ? fillIn(A.lines, { n: f.lines }) : sizeText(f.size);
      meta.append(b, s);
      const x = document.createElement('button');
      x.type = 'button';
      x.className = 'x';
      x.textContent = '×';
      x.setAttribute('aria-label', `${A.remove} ${f.name}`);
      x.addEventListener('click', () => {
        const [gone] = attached.splice(i, 1);
        if (gone?.url) URL.revokeObjectURL(gone.url);
        renderTray();
      });
      li.append(thumb, meta, x);
      return li;
    }));
    autosize();
  }

  $('#attachBtn').addEventListener('click', () => attachInput.click());
  attachInput.addEventListener('change', () => { addFiles(attachInput.files); attachInput.value = ''; });
  // paste a screenshot straight into the box
  els.input.addEventListener('paste', e => {
    const files = [...(e.clipboardData?.files || [])];
    if (!files.length) return;
    e.preventDefault();
    addFiles(files);
  });
  // drag files anywhere over the chat
  const main = $('.main');
  const hasFiles = e => [...(e.dataTransfer?.types || [])].includes('Files');
  let dragDepth = 0;
  main.addEventListener('dragenter', e => { if (!hasFiles(e)) return; e.preventDefault(); dragDepth++; dropZone.hidden = false; });
  main.addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
  main.addEventListener('dragleave', () => { dragDepth = Math.max(0, dragDepth - 1); if (!dragDepth) dropZone.hidden = true; });
  main.addEventListener('drop', e => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    dropZone.hidden = true;
    addFiles(e.dataTransfer.files);
  });
  // a file dropped outside the chat must not replace the page
  addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
  addEventListener('drop', e => { if (hasFiles(e)) e.preventDefault(); });
  els.input.addEventListener('input', autosize);
  els.input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
  });
  els.form.addEventListener('submit', e => { e.preventDefault(); send(); });
  document.querySelectorAll('[data-prompt]').forEach(b => b.addEventListener('click', () => send(b.dataset.prompt)));
  $('#newChat').addEventListener('click', e => {
    if (busy) return;
    window.novaFx ? window.novaFx.ripple(e.currentTarget, newChat) : newChat();   // full-screen glass ripple
  });
  $('#arenaLink').addEventListener('click', e => {
    if (!window.novaFx || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    const href = e.currentTarget.href;
    window.novaFx.portal(e.currentTarget, () => { location.href = href; });   // playful full-screen portal
  });

  // ---------------------------------------------------------------- history
  function markActive() {
    els.history.querySelectorAll('li').forEach(li => li.classList.toggle('active', li.dataset.id === conversationId));
  }

  async function loadHistory() {
    try {
      const { conversations } = await api('/api/conversations');
      els.history.replaceChildren();
      if (!conversations.length) {
        els.history.innerHTML = '<li class="empty">Your chats will appear here.</li>';
        return;
      }
      conversations.forEach((c, i) => {
        const li = document.createElement('li');
        li.dataset.id = c.id;
        li.style.animationDelay = Math.min(i * 30, 300) + 'ms';
        li.innerHTML = `<button class="open" type="button"><span class="title"></span></button>` +
          `<button class="icon-btn remove" type="button" aria-label="Delete chat" title="Delete">${ICONS.trash}</button>`;
        li.querySelector('.title').textContent = c.title;
        li.querySelector('.open').addEventListener('click', () => openConversation(c.id));
        li.querySelector('.remove').addEventListener('click', () => deleteConversation(c.id, li));
        els.history.append(li);
      });
      markActive();
    } catch {
      els.history.innerHTML = '<li class="empty">Couldn\'t load chats.</li>';
    }
  }

  async function openConversation(id) {
    if (busy) return;
    try {
      const data = await api(`/api/conversations/${encodeURIComponent(id)}`);
      speech.stop();
      conversationId = data.id;
      if ([...els.subject.options].some(o => o.value === data.subject)) els.subject.value = data.subject;
      if ([...els.level.options].some(o => o.value === data.level)) els.level.value = data.level;
      els.subject.dispatchEvent(new Event('change'));
      els.level.dispatchEvent(new Event('change'));
      els.messages.replaceChildren();
      data.messages.forEach((m, i) => addMessage(m.role === 'user' ? 'user' : 'bot', m.content,
        { interactive: i === data.messages.length - 1 }));
      markActive();
      closeSidebar();
    } catch (error) {
      toast(error.message);
      loadHistory();
    }
  }

  async function deleteConversation(id, li) {
    try {
      await api(`/api/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' });
      li.style.transition = 'opacity .25s, transform .25s';
      li.style.opacity = '0'; li.style.transform = 'translateX(-8px)';
      setTimeout(loadHistory, 250);
      if (id === conversationId) newChat();
    } catch (error) {
      toast(error.message);
    }
  }
  loadHistory();
  setInterval(() => { if (!document.hidden) loadHistory(); }, 60000);

  // --------------------------------------------------------- mobile sidebar
  function openSidebar() { els.sidebar.classList.add('open'); els.scrim.classList.add('show'); }
  function closeSidebar() { els.sidebar.classList.remove('open'); els.scrim.classList.remove('show'); }
  $('#openSidebar').addEventListener('click', openSidebar);
  $('#closeSidebar').addEventListener('click', closeSidebar);
  els.scrim.addEventListener('click', closeSidebar);
  addEventListener('keydown', e => { if (e.key === 'Escape') closeSidebar(); });

  // ----------------------------------------------------- read answers aloud
  const speech = {
    ok: 'speechSynthesis' in window,
    button: null,
    voice() {
      const voices = speechSynthesis.getVoices().filter(v => v.lang.startsWith('en'));
      return voices.find(v => /natural|google us english|samantha|aria|jenny/i.test(v.name)) || voices[0] || null;
    },
    toggle(text, button) {
      const same = this.button === button;
      this.stop();
      if (same) return;
      const clean = text.replace(/```[\s\S]*?```/g, ' (code example) ').replace(/[`*#•_]/g, '').replace(QUIZ_HINT, '');
      const utter = new SpeechSynthesisUtterance(clean);
      const voice = this.voice();
      if (voice) utter.voice = voice;
      utter.rate = 1.02;
      utter.onend = utter.onerror = () => this.stop();
      this.button = button;
      button.classList.add('on');
      button.innerHTML = ICONS.stop;
      button.setAttribute('aria-label', 'Stop reading');
      speechSynthesis.speak(utter);
    },
    stop() {
      if (!this.ok) return;
      speechSynthesis.cancel();
      if (this.button) {
        this.button.classList.remove('on');
        this.button.innerHTML = ICONS.speak;
        this.button.setAttribute('aria-label', 'Read aloud');
      }
      this.button = null;
    },
  };

  // ------------------------------------------------------------ voice input
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const canRecord = !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
  const voiceMode = NOVA.voice === 'server' && canRecord ? 'server' : Recognition ? 'browser' : null;
  let recorder = null, recognizer = null;

  function micState(state) {
    els.mic.classList.toggle('recording', state === 'recording');
    els.mic.disabled = state === 'working';
    els.mic.setAttribute('aria-label', state === 'recording' ? 'Stop recording' : 'Ask with your voice');
    if (state === 'recording') toast('Listening… just stop talking and Nova sends it');
    if (state !== 'recording') els.mic.style.removeProperty('--vol');
  }

  // Auto-send: watch the mic volume. After you have spoken, a short pause stops the
  // recording (which sends it). Silence from the start cancels without sending.
  const SILENCE_MS = 1400, NO_SPEECH_MS = 7000, MAX_MS = 60000;
  function watchSilence(stream, onDone) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return () => {};
    const ctx = new Ctx();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 1024;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const started = Date.now();
    let noise = 0.01, spoke = false, lastLoud = started;
    const timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((sum, s) => sum + s * s, 0) / samples.length);
      const now = Date.now();
      if (now - started < 400) noise = Math.min(0.03, Math.max(noise, rms * 1.5)); // learn the room noise first
      const loud = rms > Math.max(0.02, noise * 2.5);
      if (loud) { spoke = true; lastLoud = now; }
      els.mic.style.setProperty('--vol', Math.min(1, rms * 12).toFixed(2));
      if (spoke && now - lastLoud > SILENCE_MS) onDone(true);
      else if (!spoke && now - started > NO_SPEECH_MS) onDone(false);
      else if (now - started > MAX_MS) onDone(true);
    }, 100);
    return () => { clearInterval(timer); ctx.close().catch(() => {}); };
  }

  async function startServerVoice() {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast('Please allow microphone access');
      return;
    }
    const chunks = [];
    const type = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : '';
    let keep = true;
    recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const stopWatching = watchSilence(stream, spoke => {
      keep = spoke;
      if (recorder?.state === 'recording') recorder.stop();
    });
    recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
    recorder.onstop = async () => {
      stopWatching();
      stream.getTracks().forEach(t => t.stop());
      recorder = null;
      if (!keep) {
        micState('ready');
        toast('Didn\'t hear anything — tap the mic and try again');
        return;
      }
      micState('working');
      try {
        const body = new FormData();
        body.append('audio', new Blob(chunks, { type: type || 'audio/webm' }), 'voice.webm');
        const { transcript } = await api('/api/transcribe', { method: 'POST', body });
        send(transcript);
      } catch (error) {
        toast(error.message);
      } finally {
        micState('ready');
      }
    };
    recorder.start();
    micState('recording');
  }

  function startBrowserVoice() {
    recognizer = new Recognition();
    recognizer.lang = 'en-IN';
    recognizer.interimResults = true;
    let finalText = '';
    recognizer.onresult = e => {
      finalText = [...e.results].map(r => r[0].transcript).join('');
      els.input.value = finalText;
      autosize();
    };
    recognizer.onerror = e => toast(e.error === 'not-allowed' ? 'Please allow microphone access' : 'Didn\'t catch that — try again');
    recognizer.onend = () => {
      recognizer = null;
      micState('ready');
      if (finalText.trim()) send(finalText);
    };
    recognizer.start();
    micState('recording');
  }

  if (!voiceMode) {
    els.mic.hidden = true;
  } else {
    els.mic.addEventListener('click', () => {
      if (busy) return;
      if (recorder) return recorder.stop();
      if (recognizer) return recognizer.stop();
      voiceMode === 'server' ? startServerVoice() : startBrowserVoice();
    });
  }

  // -------------------------------------------------------------- flashcards
  const flash = {
    dialog: $('#flashDialog'), form: $('#flashForm'), topic: $('#flashTopic'), status: $('#flashStatus'),
    deck: $('#deck'), card: $('#card'), front: $('#cardFront'), back: $('#cardBack'), count: $('#cardCount'),
    cards: [], index: 0,
  };
  function showCard(direction = 0) {
    const c = flash.cards[flash.index];
    flash.card.classList.remove('flipped');
    flash.front.innerHTML = inline(c.front);
    flash.back.innerHTML = inline(c.back);
    flash.count.textContent = `${flash.index + 1} / ${flash.cards.length}`;
    if (direction) {
      flash.card.style.setProperty('--from', direction > 0 ? '24px' : '-24px');
      flash.card.classList.remove('swap'); void flash.card.offsetWidth; flash.card.classList.add('swap');
    }
  }
  function moveCard(step) {
    if (!flash.cards.length) return;
    flash.index = (flash.index + step + flash.cards.length) % flash.cards.length;
    showCard(step);
  }
  $('#openFlashcards').addEventListener('click', e => {
    closeSidebar();
    if (!flash.topic.value && els.subject.selectedIndex > 0) flash.topic.value = els.subject.value;
    const open = () => flash.dialog.showModal();
    window.novaFx ? window.novaFx.deck(e.currentTarget, open) : open();   // full-screen deck animation
  });
  flash.dialog.querySelector('[data-close]').addEventListener('click', () => flash.dialog.close());
  flash.dialog.addEventListener('click', e => { if (e.target === flash.dialog) flash.dialog.close(); });
  nameDialog.addEventListener('click', e => { if (e.target === nameDialog) nameDialog.close(); });
  flash.card.addEventListener('click', () => flash.card.classList.toggle('flipped'));
  $('#prevCard').addEventListener('click', () => moveCard(-1));
  $('#nextCard').addEventListener('click', () => moveCard(1));
  flash.dialog.addEventListener('keydown', e => {
    if (e.target === flash.topic) return;
    if (e.key === 'ArrowRight') moveCard(1);
    if (e.key === 'ArrowLeft') moveCard(-1);
  });
  flash.form.addEventListener('submit', async e => {
    e.preventDefault();
    const button = flash.form.querySelector('button');
    button.disabled = true;
    flash.status.classList.remove('error');
    flash.status.textContent = 'Creating your deck…';
    try {
      const data = await api('/api/flashcards', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ topic: flash.topic.value, level: els.level.value }),
      });
      flash.cards = data.cards;
      flash.index = 0;
      flash.deck.hidden = false;
      showCard(1);
      flash.status.textContent = `${data.cards.length} cards on ${data.topic}. Tap a card to flip it.`;
      flash.card.focus();
    } catch (error) {
      flash.status.classList.add('error');
      flash.status.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
