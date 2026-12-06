// Code Field: write code and run it in the browser. Nothing runs on the server.
// Python and SQL run in a Web Worker (Pyodide / sql.js, loaded on first use);
// JavaScript runs in a fresh worker each time; HTML renders in a sandboxed iframe.
// Every run has a time limit, so an infinite loop can never freeze the page.
// All text comes from content.py (CODE_FIELD).
(() => {
  const NOVA = window.NOVA, CF = NOVA.code;
  const $ = s => document.querySelector(s);
  const root = document.documentElement;
  const LANGS = Object.fromEntries(CF.languages.map(l => [l.id, l]));
  const BACKDROP = { python: 'Python', javascript: 'JavaScript', html: 'HTML', sql: 'SQL' };
  const RUNTIME = {
    python: 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/',
    sql: 'https://cdn.jsdelivr.net/npm/sql.js@1.17.0/dist/',
  };
  const LOAD_LIMIT_MS = 90000;
  const fill = (text, values) => text.replace(/\{(\w+)\}/g, (m, k) => values[k] ?? m);
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { } },
  };
  const els = {
    code: $('#code'), gutter: $('#gutter'), output: $('#output'), preview: $('#preview'),
    stdin: $('#stdin'), stdinBox: $('#stdinBox'), schema: $('#schema'), status: $('#status'),
    run: $('#runBtn'), file: $('#fileName'), pos: $('#cursorPos'), outTitle: $('#outTitle'), langs: $('#langs'),
  };

  $('#themeToggle').addEventListener('click', () => {
    const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    store.set('nova-theme', next);
  });

  // ------------------------------------------------------------------ editor
  let lang = store.get('nova-code-lang');
  if (!LANGS[lang]) lang = CF.languages[0].id;
  const codeKey = id => 'nova-code-' + id;
  let lineCount = 0;
  let problemLines = new Set();          // lines the live check flagged (numbers turn red)

  function updateGutter(force = false) {
    const n = els.code.value.split('\n').length;
    if (n === lineCount && !force) return;
    const changed = n !== lineCount;
    lineCount = n;
    els.gutter.innerHTML = Array.from({ length: n }, (_, i) =>
      problemLines.has(i + 1) ? `<span class="bad">${i + 1}</span>` : String(i + 1)).join('\n') + '\n';
    if (changed && !force) onLinesMoved();
  }
  function updatePos() {
    const before = els.code.value.slice(0, els.code.selectionStart);
    els.pos.textContent = `Ln ${before.split('\n').length}, Col ${before.length - before.lastIndexOf('\n')}`;
  }
  let saveTimer;
  els.code.addEventListener('input', () => {
    updateGutter();
    updatePos();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => store.set(codeKey(lang), els.code.value), 300);
    onEdit();
  });
  els.code.addEventListener('scroll', () => { els.gutter.scrollTop = els.code.scrollTop; syncMarks(); });
  ['keyup', 'click', 'select'].forEach(ev => els.code.addEventListener(ev, updatePos));

  // execCommand keeps the browser's own undo (Ctrl+Z) working; setRangeText is the fallback.
  function insert(text) {
    const ok = text ? document.execCommand('insertText', false, text) : document.execCommand('delete');
    if (!ok) {
      els.code.setRangeText(text, els.code.selectionStart, els.code.selectionEnd, 'end');
      els.code.dispatchEvent(new Event('input'));
    }
  }

  els.code.addEventListener('keydown', e => {
    const t = els.code, unit = ' '.repeat(LANGS[lang].indent);
    const { selectionStart: s, selectionEnd: end, value } = t;
    const lineStart = value.lastIndexOf('\n', s - 1) + 1;

    if (e.key === 'Tab') {
      e.preventDefault();
      if (s === end && !e.shiftKey) return insert(unit);
      // indent / outdent every selected line
      const blockEnd = end > s && value[end - 1] === '\n' ? end - 1 : end;
      const lines = value.slice(lineStart, blockEnd).split('\n');
      const outdent = new RegExp('^ {1,' + unit.length + '}');
      const changed = lines.map(l => e.shiftKey ? l.replace(outdent, '') : unit + l).join('\n');
      t.setSelectionRange(lineStart, blockEnd);
      insert(changed);
      t.setSelectionRange(lineStart, lineStart + changed.length);
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      const line = value.slice(lineStart, s), trimmed = line.trimEnd();
      let indent = line.match(/^[ \t]*/)[0];
      const opens = /[{[(]$/.test(trimmed);
      if (opens || (lang === 'python' && trimmed.endsWith(':'))) indent += unit;
      if (opens && '}])'.includes(value[s] || ' ')) {     // {|}  →  closer on its own line
        insert('\n' + indent + '\n' + indent.slice(unit.length));
        const caret = s + 1 + indent.length;
        t.setSelectionRange(caret, caret);
        return;
      }
      return insert('\n' + indent);
    }
    if (e.key === 'Backspace' && s === end && s > lineStart) {
      const before = value.slice(lineStart, s);      // delete a whole indent step at once
      if (/^ +$/.test(before) && before.length % unit.length === 0) {
        e.preventDefault();
        t.setSelectionRange(s - unit.length, s);
        insert('');
      }
    }
  });

  // Ctrl / Cmd + Enter runs from anywhere on the page
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !e.target.closest('.ask-input')) { e.preventDefault(); run(); }
  });

  // --------------------------------------------------------------- language
  function setLang(id, saveOld = true) {
    if (saveOld) store.set(codeKey(lang), els.code.value);
    stopCurrent();
    lang = id;
    store.set('nova-code-lang', id);
    const L = LANGS[id];
    els.langs.querySelectorAll('[data-lang]').forEach(b => {
      const on = b.dataset.lang === id;
      b.classList.toggle('on', on);
      b.setAttribute('aria-selected', on);
    });
    window.novaLens?.(els.langs);
    window.novaBackdrop?.(BACKDROP[id]);
    els.code.value = store.get(codeKey(id)) ?? L.starter;
    els.code.style.tabSize = L.indent;
    els.code.scrollTop = 0;
    els.file.textContent = L.file;
    // live input asks right in the output; the Input box is only the fallback
    els.stdinBox.hidden = interactive || !(id === 'python' || id === 'javascript');
    els.schema.hidden = id !== 'sql';
    els.outTitle.textContent = id === 'html' ? CF.preview : CF.output;
    lineCount = 0;
    onLang();
    updateGutter();
    updatePos();
    status('');
    if (id === 'html') return run();
    showPreview(false);
    clearOutput();
    const server = NOVA.codeServer || {};
    if (SERVER.has(id) && !server.local) line(CF.not_local, 'info');
    else if (SERVER.has(id) && !(server.ready || {})[id]) line(CF.not_installed[id], 'info');
    else line(CF.empty, 'info');
  }
  els.langs.querySelectorAll('[data-lang]').forEach(b => b.addEventListener('click', () => {
    if (b.dataset.lang !== lang) setLang(b.dataset.lang);
  }));
  const placeLens = () => window.novaLens?.(els.langs, false);
  addEventListener('resize', placeLens);
  document.fonts?.ready.then(placeLens);

  $('#resetBtn').addEventListener('click', () => {
    if (!confirm(CF.reset_confirm)) return;
    els.code.value = LANGS[lang].starter;
    store.set(codeKey(lang), els.code.value);
    lineCount = 0;
    updateGutter();
    els.code.focus();
    if (lang === 'html') run();
  });
  $('#clearOut').addEventListener('click', () => {
    if (lang === 'html') els.preview.srcdoc = '';
    clearOutput();
    status('');
  });

  // ----------------------------------------------------------------- output
  const MAX_LINES = 2000;
  function clearOutput() { els.output.replaceChildren(); }
  function line(text, kind = '') {
    const p = document.createElement('p');
    p.className = 'line' + (kind ? ' ' + kind : '');
    p.textContent = text;
    els.output.append(p);
    els.output.scrollTop = els.output.scrollHeight;
  }
  function tables(results) {
    results.forEach(({ columns, values }) => {
      const t = document.createElement('table');
      t.className = 'result-table';
      const head = t.createTHead().insertRow();
      columns.forEach(c => { const th = document.createElement('th'); th.textContent = c; head.append(th); });
      const body = t.createTBody();
      values.slice(0, 500).forEach(row => {
        const tr = body.insertRow();
        row.forEach(v => {
          const td = tr.insertCell();
          td.textContent = v === null ? 'NULL' : v;
          if (typeof v === 'number') td.className = 'num';
        });
      });
      els.output.append(t);
    });
  }
  function status(text, kind = '') {
    els.status.textContent = text;
    els.status.className = 'status' + (kind ? ' ' + kind : '');
    onStatus(text, kind);
  }
  function showPreview(on) {
    els.preview.hidden = !on;
    els.output.hidden = on;
  }
  const took = ms => ms < 1000 ? `${Math.max(1, Math.round(ms))} ms` : `${(ms / 1000).toFixed(2)} s`;

  // ---------------------------------------------------------------- workers
  // Each worker is written as a normal function, then started from its source text.
  function jsWorkerMain() {
    const LIMIT = 2000;
    let count = 0, input = [];
    // Print values the way Node / the browser console does:  [ 1, 2 ]  { a: 'x' }
    const show = (v, depth) => {
      if (v === null || v === undefined || typeof v === 'number' || typeof v === 'boolean') return String(v);
      if (typeof v === 'bigint') return v + 'n';
      if (typeof v === 'function') return `[Function: ${v.name || 'anonymous'}]`;
      if (v instanceof Error) return `${v.name}: ${v.message}`;
      if (typeof v !== 'object') return String(v);
      if (depth > 2) return Array.isArray(v) ? '[Array]' : '[Object]';
      const inner = x => (typeof x === 'string' ? `'${x}'` : show(x, depth + 1));
      if (Array.isArray(v)) {
        const items = v.slice(0, 100).map(inner).concat(v.length > 100 ? [`… ${v.length - 100} more`] : []);
        return items.length ? `[ ${items.join(', ')} ]` : '[]';
      }
      const keys = Object.keys(v).slice(0, 50);
      const pairs = keys.map(k => `${/^[A-Za-z_$][\w$]*$/.test(k) ? k : `'${k}'`}: ${inner(v[k])}`);
      return pairs.length ? `{ ${pairs.join(', ')} }` : '{}';
    };
    const fmt = v => (typeof v === 'string' ? v : show(v, 0));
    const send = (kind, args) => {
      count += 1;
      if (count > LIMIT) { if (count === LIMIT + 1) postMessage({ type: 'limit' }); return; }
      postMessage({ type: 'out', kind, text: args.map(fmt).join(' ') });
    };
    console.log = console.info = console.debug = console.table = (...a) => send('', a);
    console.warn = (...a) => send('warn', a);
    console.error = (...a) => send('err', a);
    // Input: values typed in the Input box first, then ask the page live and wait.
    let chan = null;
    const readLine = ask => {
      if (input.length) { const v = input.shift(); postMessage({ type: 'echo', prompt: ask, text: v }); return v; }
      if (!chan) return null;
      postMessage({ type: 'input', prompt: ask });
      Atomics.wait(chan.ctrl, 0, 0);
      const eof = chan.ctrl[2] === 1, text = new TextDecoder().decode(chan.bytes.slice(0, chan.ctrl[1]));
      Atomics.store(chan.ctrl, 0, 0);
      return eof ? null : text;
    };
    self.prompt = (msg = '') => readLine(String(msg));
    self.alert = m => send('', [m]);
    const where = err => {
      const m = String(err && err.stack || '').match(/(?:<anonymous>|> eval):(\d+):\d+/);
      return m ? ` (line ${m[1]})` : '';
    };
    self.addEventListener('unhandledrejection', e => {
      e.preventDefault();
      postMessage({ type: 'out', kind: 'err', text: 'Uncaught (in promise) ' + fmt(e.reason) });
    });
    onmessage = e => {
      input = e.data.input.slice();
      const sab = e.data.channel;
      chan = sab ? { ctrl: new Int32Array(sab, 0, 3), bytes: new Uint8Array(sab, 12) } : null;
      try {
        (0, eval)(e.data.code);
        postMessage({ type: 'done' });
      } catch (err) {
        postMessage({ type: 'error', text: `${err.name}: ${err.message}${where(err)}` });
      }
    };
  }

  function pyWorkerMain() {
    const LIMIT = 2000;
    let py = null, count = 0, chan = null, queued = [];
    const send = (kind, text) => {
      count += 1;
      if (count > LIMIT) { if (count === LIMIT + 1) postMessage({ type: 'limit' }); return; }
      postMessage({ type: 'out', kind, text });
    };
    // input(): values typed in the Input box first, then ask the page live and wait.
    self.novaReadLine = ask => {
      if (queued.length) { const v = queued.shift(); postMessage({ type: 'echo', prompt: ask, text: v }); return v; }
      if (!chan) return null;
      postMessage({ type: 'input', prompt: ask });
      Atomics.wait(chan.ctrl, 0, 0);
      const eof = chan.ctrl[2] === 1, text = new TextDecoder().decode(chan.bytes.slice(0, chan.ctrl[1]));
      Atomics.store(chan.ctrl, 0, 0);
      return eof ? null : text;
    };
    const PRELUDE = [
      'import builtins, sys',
      'from js import novaReadLine',
      'def _nova_input(prompt=""):',
      '    sys.stdout.flush()',
      '    value = novaReadLine(str(prompt))',
      '    if value is None:',
      '        raise EOFError("EOF when reading a line")',
      '    return value',
      'builtins.input = _nova_input',
    ].join('\n');
    // Keep the student's own frames; hide Pyodide's internal ones.
    const clean = (trace, file) => {
      const out = [];
      let skipping = false;
      for (const l of trace.split('\n')) {
        if (/^\s+File "(?!<exec>)/.test(l)) { skipping = true; continue; }
        if (skipping && /^\s{4}/.test(l)) continue;
        skipping = false;
        out.push(l.replace('File "<exec>"', `File "${file}"`));
      }
      return out.join('\n').trim();
    };
    onmessage = async e => {
      const { code, input, base, file, channel } = e.data;
      try {
        if (!py) {
          postMessage({ type: 'loading' });
          const { loadPyodide } = await import(base + 'pyodide.mjs');   // Pyodide needs a module worker
          py = await loadPyodide({ indexURL: base });
          py.runPython(PRELUDE);
        }
      } catch (err) {
        postMessage({ type: 'offline', detail: String(err && err.message || err) });
        return;
      }
      count = 0;
      queued = input.slice();
      chan = channel ? { ctrl: new Int32Array(channel, 0, 3), bytes: new Uint8Array(channel, 12) } : null;
      py.setStdout({ batched: t => send('', t) });
      py.setStderr({ batched: t => send('err', t) });
      py.setStdin({ stdin: () => { const v = self.novaReadLine(''); return v === null ? undefined : v; }, isatty: false });
      postMessage({ type: 'start' });
      const scope = py.globals.get('dict')();      // fresh variables every run
      try {
        await py.loadPackagesFromImports(code);
        await py.runPythonAsync(code, { globals: scope });
        postMessage({ type: 'done' });
      } catch (err) {
        postMessage({ type: 'error', text: clean(String(err.message || err), file) });
      } finally {
        scope.destroy();
      }
    };
  }

  function sqlWorkerMain() {
    let SQL = null;
    onmessage = async e => {
      const { code, seed, base } = e.data;
      try {
        if (!SQL) {
          postMessage({ type: 'loading' });
          importScripts(base + 'sql-wasm.js');
          SQL = await self.initSqlJs({ locateFile: f => base + f });
        }
      } catch (err) {
        postMessage({ type: 'offline', detail: String(err && err.message || err) });
        return;
      }
      postMessage({ type: 'start' });
      const db = new SQL.Database();          // a fresh sample database every run
      try {
        db.run(seed);
        const results = db.exec(code);
        postMessage({ type: 'tables', results, changed: db.getRowsModified() });
        postMessage({ type: 'done' });
      } catch (err) {
        postMessage({ type: 'error', text: String(err.message || err) });
      } finally {
        db.close();
      }
    };
  }

  const MAINS = { javascript: jsWorkerMain, python: pyWorkerMain, sql: sqlWorkerMain };
  function makeWorker(id) {
    const url = URL.createObjectURL(new Blob([`(${MAINS[id]})()`], { type: 'text/javascript' }));
    const w = new Worker(url, id === 'python' ? { type: 'module' } : undefined);
    w.url = url;
    return w;
  }
  const kept = {};                  // Python and SQL stay loaded between runs
  function drop(worker, id) {
    worker.terminate();
    URL.revokeObjectURL(worker.url);
    if (kept[id] === worker) delete kept[id];
  }

  // ----------------------------------------------------------------- input
  // With cross-origin isolation (set by the server on /code) the page and the
  // worker share memory: the worker pauses on input() until the student answers.
  // Without it (old browsers, or opened over a LAN address) the Input box is used.
  const interactive = window.crossOriginIsolated === true && typeof SharedArrayBuffer === 'function';
  const IN_BYTES = 64 * 1024;
  function makeChannel() {
    if (!interactive) return null;
    const sab = new SharedArrayBuffer(12 + IN_BYTES);
    return { sab, ctrl: new Int32Array(sab, 0, 3), bytes: new Uint8Array(sab, 12) };
  }
  function answer(ch, text) {
    const data = new TextEncoder().encode(text ?? '').slice(0, IN_BYTES);
    ch.bytes.set(data);
    ch.ctrl[1] = data.length;
    ch.ctrl[2] = text === null ? 1 : 0;
    Atomics.store(ch.ctrl, 0, 1);
    Atomics.notify(ch.ctrl, 0);
  }
  // The question appears in the output with a box right after it, like a terminal.
  function ask(prompt, done) {
    const p = document.createElement('p');
    p.className = 'line ask';
    const label = document.createElement('span');
    label.textContent = prompt;
    const box = document.createElement('input');
    box.className = 'ask-input';
    box.placeholder = CF.answer_hint;
    box.spellcheck = false;
    box.autocomplete = 'off';
    box.setAttribute('aria-label', prompt || CF.input);
    p.append(label, box);
    els.output.append(p);
    els.output.scrollTop = els.output.scrollHeight;
    box.focus();
    box.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      const typed = document.createElement('span');
      typed.className = 'typed';
      typed.textContent = box.value;
      box.replaceWith(typed);
      done(typed.textContent);
    });
  }
  function echo(prompt, text) {
    const p = document.createElement('p');
    p.className = 'line ask';
    const label = document.createElement('span');
    label.textContent = prompt;
    const typed = document.createElement('span');
    typed.className = 'typed';
    typed.textContent = text;
    p.append(label, typed);
    els.output.append(p);
  }
  // Code pasted into the wrong tab gets a friendly pointer, not just a syntax error.
  const LOOKS = {
    java: /\bpublic\s+(static\s+)?(class|void)\b|System\.out\.print|\bimport\s+java\./,
    c: /#include\s*<|\bint\s+main\s*\(|\bprintf\s*\(|\bscanf\s*\(/,
  };
  function languageHint(id) {
    const match = Object.keys(LOOKS).find(other => other !== id && LANGS[other] && LOOKS[other].test(els.code.value));
    return match ? CF['looks_' + match] : null;
  }

  // ------------------------------------------------- Java & C (this computer)
  // They compile and run on the computer Nova runs on (runner.py). The page starts
  // a run, polls its output, and sends whatever you type to the program's input.
  const SERVER = new Set(['java', 'c']);
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const call = (url, body) => fetch(url, {
    method: body ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', 'X-Nova-Runner': '1' },
    body: body ? JSON.stringify(body) : undefined,
  }).then(async r => ({ ok: r.ok, data: await r.json().catch(() => ({})) }))
    .catch(() => ({ ok: false, data: { error: CF.failed } }));

  function runServer(id, L) {
    const job = current = { id, server: true, running: true, timer: 0, runId: null };
    const term = document.createElement('div');
    term.className = 'term';
    els.output.append(term);
    let box = null, since = 0, lastOut = performance.now(), lastChar = '\n', focusedFor = -1;
    const write = (kind, text) => {
      const s = document.createElement('span');
      if (kind) s.className = kind;
      s.textContent = text;
      term.insertBefore(s, box);
      els.output.scrollTop = els.output.scrollHeight;
    };
    const openBox = () => {
      if (box) return;
      box = document.createElement('input');
      box.className = 'ask-input term-input';
      box.placeholder = CF.answer_hint;
      box.spellcheck = false;
      box.autocomplete = 'off';
      box.setAttribute('aria-label', CF.input);
      term.append(box);
      box.addEventListener('keydown', async e => {
        if (e.key !== 'Enter' || e.ctrlKey || e.metaKey || !job.runId) return;
        e.preventDefault();
        const text = box.value;
        box.value = '';
        write('typed', text + '\n');
        lastChar = '\n';
        const r = await call(`/api/code/input/${job.runId}`, { text });
        if (!r.ok && current === job) write('err', (r.data.error || CF.failed) + '\n');
      });
    };
    const finish = (text, kind) => {
      job.running = false;
      box?.remove();
      box = null;
      els.run.classList.remove('busy');
      status(text, kind);
    };

    (async () => {
      status(CF.compiling);
      const started = await call('/api/code/start', { language: id, code: els.code.value });
      if (current !== job) {
        if (started.data.id) call(`/api/code/stop/${started.data.id}`, {});
        return;
      }
      if (!started.ok) {
        line(started.data.error || CF.failed, started.data.missing ? 'info' : 'err');
        return finish('', '');
      }
      job.runId = started.data.id;
      while (current === job) {
        const r = await call(`/api/code/poll/${job.runId}?since=${since}`);
        if (current !== job) return;
        if (!r.ok) { line(r.data.error || CF.failed, 'err'); return finish('', ''); }
        const v = r.data;
        since = v.next;
        if (v.chunks.length) {
          v.chunks.forEach(([kind, text]) => write(kind, text));
          lastOut = performance.now();
          lastChar = v.chunks[v.chunks.length - 1][1].slice(-1);
        }
        if (v.state === 'running') {
          status(CF.running);
          openBox();
          // a prompt without a newline ("Enter n: ") or a quiet program = it's waiting for you
          const waiting = lastChar !== '\n' || performance.now() - lastOut > 700;
          if (waiting && focusedFor !== since && document.activeElement !== box) {
            if (lastChar !== '\n' || document.activeElement !== els.code) box.focus();
            focusedFor = since;
          }
        }
        if (v.state === 'done') {
          box?.remove();
          box = null;
          if (v.ended === 'compile') {
            const hint = languageHint(id);
            if (hint) line(hint, 'info');
            return finish(CF.failed, 'bad');
          }
          if (v.ended === 'timeout') line(fill(CF.timeout, { seconds: L.seconds }), 'warn');
          if (v.ended === 'limit') line(CF.limit, 'warn');
          if (v.ended) return finish('', '');
          const reason = v.exit_code && CF.crash_reasons[String(v.exit_code)];
          if (reason) {
            line(fill(CF.crashed, { reason }), 'err');
            return finish(CF.failed, 'bad');
          }
          if (!term.textContent.trim()) line(CF.no_output, 'info');
          if (v.exit_code) line(fill(CF.exited, { code: v.exit_code }), 'info');
          return finish(fill(CF.done, { time: took(v.seconds * 1000) }), v.exit_code ? 'bad' : 'ok');
        }
        await sleep(v.state === 'compiling' ? 250 : 120);
      }
    })();
  }

  // ------------------------------------------------------------------- run
  let current = null;
  function stopCurrent() {
    if (!current) return;
    clearTimeout(current.timer);
    if (current.server) {
      if (current.runId && current.running) call(`/api/code/stop/${current.runId}`, {});
      current = null;
      els.run.classList.remove('busy');
      return;
    }
    // a worker still busy can only be stopped by ending it (Python reloads next time)
    if (current.running || current.id === 'javascript') drop(current.worker, current.id);
    current = null;
    els.run.classList.remove('busy');
  }

  function run() {
    const id = lang, L = LANGS[id];
    stopCurrent();
    if (id === 'html') {
      els.preview.srcdoc = els.code.value;
      showPreview(true);
      status('');
      return;
    }
    showPreview(false);
    clearOutput();
    status(CF.running);
    els.run.classList.add('busy');
    if (SERVER.has(id)) return runServer(id, L);

    const worker = id === 'javascript' ? makeWorker(id) : (kept[id] ||= makeWorker(id));
    const channel = makeChannel();
    const job = current = { id, worker, channel, running: true, timer: 0, started: 0, waited: 0 };
    const clock = (ms, onEnd) => { clearTimeout(job.timer); job.timer = setTimeout(onEnd, ms); };
    const timeout = text => () => {
      if (current !== job) return;
      drop(worker, id);
      line(text, 'warn');
      finish('', '');
      current = null;
    };
    const finish = (text, kind) => {
      job.running = false;
      els.run.classList.remove('busy');
      status(text, kind);
      clearTimeout(job.timer);
      // JavaScript may still print from timers: let it, then end the worker quietly.
      if (id === 'javascript') clock(L.seconds * 1000, () => { if (current === job) { drop(worker, id); current = null; } });
    };
    const begin = () => { job.started = performance.now(); clock(L.seconds * 1000, timeout(fill(CF.timeout, { seconds: L.seconds }))); };

    worker.onmessage = e => {
      if (current !== job) return;
      const m = e.data;
      if (m.type === 'loading') {
        line(fill(CF.loading, { language: L.name }), 'info');
        clock(LOAD_LIMIT_MS, timeout(fill(CF.offline, { language: L.name })));
      } else if (m.type === 'start') {
        clearOutput();
        begin();
      } else if (m.type === 'out') {
        line(m.text, m.kind);
      } else if (m.type === 'echo') {
        echo(m.prompt, m.text);
      } else if (m.type === 'input') {
        // the program is waiting for the student: stop the clock until they answer
        clearTimeout(job.timer);
        const asked = performance.now();
        status(CF.waiting);
        ask(m.prompt, text => {
          if (current !== job) return;
          job.waited += performance.now() - asked;
          status(CF.running);
          clock(L.seconds * 1000, timeout(fill(CF.timeout, { seconds: L.seconds })));
          answer(job.channel, text);
        });
      } else if (m.type === 'limit') {
        line(CF.limit, 'warn');
      } else if (m.type === 'tables') {
        tables(m.results);
        if (!m.results.length) line(fill(CF.rows_changed, { count: m.changed }), 'info');
      } else if (m.type === 'offline') {
        console.warn(`Code Field: ${L.name} did not load:`, m.detail);
        drop(worker, id);
        clearOutput();
        line(fill(CF.offline, { language: L.name }), 'err');
        finish('', '');
      } else if (m.type === 'error') {
        line(m.text, 'err');
        const hint = id !== 'sql' && languageHint(id);
        if (hint) line(hint, 'info');
        else if (!interactive && /EOFError/.test(m.text)) line(CF.needs_input, 'info');
        finish(CF.failed, 'bad');
      } else if (m.type === 'done') {
        if (!els.output.querySelector('.line:not(.info), table') && id !== 'sql') line(CF.no_output, 'info');
        finish(fill(CF.done, { time: took(performance.now() - job.started - job.waited) }), 'ok');
      }
    };
    worker.onerror = e => {
      e.preventDefault();
      if (current !== job) return;
      line(e.message || CF.failed, 'err');
      finish(CF.failed, 'bad');
    };

    if (id === 'javascript') begin();
    worker.postMessage({
      code: els.code.value,
      input: !interactive && els.stdin.value ? els.stdin.value.split('\n') : [],
      seed: CF.sql_seed, base: RUNTIME[id] || '', file: L.file,
      channel: channel ? channel.sab : null,
    });
  }
  els.run.addEventListener('click', run);

  // ============================================================ Nova buddy
  // The little Nova in the corner. It reacts to what you do (mood on
  // data-mood), talks in a speech bubble, answers questions about YOUR code
  // (/api/code/assist) and runs the live check while you type (/api/code/check).
  // All its text is CODE_BUDDY in content.py.
  const CB = NOVA.buddy;
  const B = {
    el: $('#buddy'), panel: $('#buddyPanel'), log: $('#buddyLog'), chips: $('#buddyChips'), form: $('#buddyForm'),
    input: $('#buddyInput'), send: $('#buddyForm .bp-send'), bubble: $('#buddyBubble'),
    pill: $('#checkPill'), pillText: $('#checkText'), marks: $('#marks'), issues: $('#issues'),
  };
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const chipById = id => CB.chips.find(c => c.id === id);
  const post = (url, body) => fetch(url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }).then(r => r.json());
  const cursorLine = () => els.code.value.slice(0, els.code.selectionStart).split('\n').length;
  const selectedText = () => els.code.value.slice(els.code.selectionStart, els.code.selectionEnd).trim();

  // ---- moods: a base mood (idle / typing / running / thinking / sleep) plus
  //      short flashes (happy / worried) that fade back to the base
  const mood = { base: 'idle', flash: null, timer: 0 };
  const paintMood = () => { B.el.dataset.mood = mood.flash || mood.base; };
  function setMood(base) { mood.base = base; paintMood(); }
  function flashMood(name, ms = 2600) {
    mood.flash = name;
    paintMood();
    clearTimeout(mood.timer);
    mood.timer = setTimeout(() => { mood.flash = null; paintMood(); }, ms);
  }
  let typingTimer = 0, sleepTimer = 0, asleep = false, lastWake = 0;
  function wake() {
    const now = Date.now();
    if (asleep) { asleep = false; setMood('idle'); say(CB.bubbles.awake); }
    if (now - lastWake < 1000) return;
    lastWake = now;
    clearTimeout(sleepTimer);
    sleepTimer = setTimeout(() => {                 // nothing happening for 90 s: Nova dozes off
      if (mood.base === 'idle' && B.panel.hidden) { asleep = true; setMood('sleep'); }
    }, 90000);
  }
  ['pointermove', 'keydown', 'pointerdown'].forEach(ev => addEventListener(ev, wake, { passive: true }));

  function onEdit() {
    wake();
    if (mood.base !== 'running' && mood.base !== 'thinking') {
      setMood('typing');
      clearTimeout(typingTimer);
      typingTimer = setTimeout(() => { if (mood.base === 'typing') setMood('idle'); }, 1200);
    }
    live.edited();
  }

  let lastRun = null;                               // { ok } of the last finished run
  function onStatus(text, kind) {
    if (!B.el) return;
    if (text === CF.running || text === CF.compiling) { if (mood.base !== 'thinking') setMood('running'); return; }
    if (text === CF.waiting) { setMood('idle'); return; }
    if (mood.base === 'running') setMood('idle');
    if (kind === 'ok') {
      lastRun = { ok: true };
      flashMood('happy');
      say(CB.bubbles.run_ok);
    } else if (kind === 'bad') {
      lastRun = { ok: false };
      flashMood('worried');
      say(CB.bubbles.run_error, chipById('error').question);
    }
    renderChips();
  }

  // ---- speech bubble (click it to ask the matching question)
  let bubbleTimer = 0, bubbleQuestion = null;
  function say(text, question = null) {
    if (!B.panel.hidden) return;
    B.bubble.textContent = text;
    bubbleQuestion = question;
    B.bubble.hidden = false;
    B.bubble.style.animation = 'none';
    void B.bubble.offsetWidth;                      // replay the pop-in
    B.bubble.style.animation = '';
    clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(() => { B.bubble.hidden = true; }, 5000);
  }
  B.bubble.addEventListener('click', () => {
    B.bubble.hidden = true;
    openPanel();
    if (bubbleQuestion) askNova(bubbleQuestion);
  });

  // ---- chat panel
  function openPanel() {
    B.panel.hidden = false;
    B.el.setAttribute('aria-expanded', 'true');
    B.bubble.hidden = true;
    if (!B.log.children.length) novaSays(CB.greeting);
    renderChips();
    B.input.focus();
    wake();
  }
  function closePanel() {
    B.panel.hidden = true;
    B.el.setAttribute('aria-expanded', 'false');
  }
  B.el.addEventListener('click', () => (B.panel.hidden ? openPanel() : closePanel()));
  $('#buddyClose').addEventListener('click', closePanel);
  document.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'i') { e.preventDefault(); B.panel.hidden ? openPanel() : closePanel(); }
    else if (e.key === 'Escape' && !B.panel.hidden) closePanel();
  });
  ['select', 'keyup', 'mouseup'].forEach(ev => els.code.addEventListener(ev, () => { if (!B.panel.hidden) renderChips(); }));

  function renderChips() {
    const list = [];
    if (problems.length) list.push({ ...chipById('problem'), alert: true, line: problems[0].line });
    if (lastRun && !lastRun.ok) list.push({ ...chipById('error'), alert: true });
    if (selectedText()) list.push(chipById('selection'));
    list.push(chipById('explain'), chipById('hint'));
    B.chips.replaceChildren(...list.map(c => {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = fill(c.label, { line: c.line });
      if (c.alert) b.className = 'alert';
      b.addEventListener('click', () => askNova(fill(c.question, { line: c.line }), c.id === 'selection'));
      return b;
    }));
  }

  // tiny, safe Markdown: paragraphs, bullet lists, `code`, **bold**, ```code blocks``` (with Copy)
  const inlineMd = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  function renderMd(text) {
    const box = document.createElement('div');
    const parts = String(text).split(/```[\w+-]*\n?([\s\S]*?)```/g);   // prose, code, prose, code…
    parts.forEach((part, i) => {
      if (i % 2) return box.append(codeBlock(part.replace(/\n$/, '')));
      part.trim().split(/\n{2,}/).filter(Boolean).forEach(chunk => {
        const lines = chunk.split('\n');
        let el;
        if (lines.every(l => /^\s*[-*]\s+/.test(l))) {
          el = document.createElement('ul');
          el.innerHTML = lines.map(l => `<li>${inlineMd(l.replace(/^\s*[-*]\s+/, ''))}</li>`).join('');
        } else {
          el = document.createElement('p');
          el.innerHTML = lines.map(inlineMd).join('<br>');
        }
        box.append(el);
      });
    });
    return box;
  }
  function codeBlock(code) {
    const wrap = document.createElement('div');
    wrap.className = 'bp-code';
    const pre = document.createElement('pre');
    const c = document.createElement('code');
    c.textContent = code;
    pre.append(c);
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'bp-copy';
    copy.textContent = CB.copy;
    copy.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(code); copy.textContent = CB.copied; } catch { }
      setTimeout(() => { copy.textContent = CB.copy; }, 1500);
    });
    wrap.append(pre, copy);
    return wrap;
  }
  function addMsg(cls, node) {
    const m = document.createElement('div');
    m.className = 'bp-msg ' + cls;
    m.append(node);
    B.log.append(m);
    B.log.scrollTop = B.log.scrollHeight;
    return m;
  }
  const novaSays = text => addMsg('nova', renderMd(text));
  const meSays = text => addMsg('me', document.createTextNode(text));

  const history = [];
  let asking = false;
  async function askNova(question, withSelection = false) {
    question = question.trim();
    if (asking || !question) return;
    asking = true;
    B.send.disabled = true;
    const selection = withSelection ? selectedText() : '';
    meSays(question);
    const dots = addMsg('nova typing', document.createTextNode(''));
    dots.innerHTML = '<i></i><i></i><i></i>';
    dots.setAttribute('aria-label', CB.thinking);
    setMood('thinking');
    let reply = CB.error_reply, ok = false;
    try {
      const data = await post('/api/code/assist', {
        language: lang, question, code: els.code.value, selection,
        output: els.output.hidden ? '' : els.output.innerText.slice(-3000),
        problems: problems.map(p => `Line ${p.line}: ${p.message}`), history,
      });
      reply = data.reply || data.error || CB.error_reply;
      ok = !data.offline && !data.error;
      if (ok) { history.push(['user', question], ['assistant', reply]); history.splice(0, Math.max(0, history.length - 8)); }
    } catch { }
    dots.remove();
    novaSays(reply);
    setMood('idle');
    if (ok) flashMood('happy', 1400);
    asking = false;
    B.send.disabled = false;
  }
  B.form.addEventListener('submit', e => {
    e.preventDefault();
    const q = B.input.value;
    B.input.value = '';
    B.input.style.height = '';
    askNova(q);
  });
  B.input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); B.form.requestSubmit(); }
  });
  B.input.addEventListener('input', () => {
    B.input.style.height = 'auto';
    B.input.style.height = Math.min(B.input.scrollHeight, 120) + 'px';
  });

  // ---- live check: AI looks for errors while you type ----------------------
  // Saves Gemini calls: waits until you pause, never re-checks the same code,
  // at most one call every few seconds, and only after you have edited.
  let problems = [], lastCount = 0;
  const announced = new Set();
  const live = {
    on: store.get('nova-live-check') !== 'off',
    timer: 0, lastAt: 0, lastCode: null, seq: 0, cache: new Map(),
    enabled() { return this.on && NOVA.aiReady; },
    edited() {
      clearTimeout(this.timer);
      if (!this.enabled()) return paintCheck();
      this.timer = setTimeout(() => this.run(), 1800);
    },
    async run() {
      const code = els.code.value, id = lang;
      if (!this.enabled() || code === this.lastCode) return;
      if (!code.trim()) { this.lastCode = code; return setProblems([], false); }
      const key = id + '\0' + code;
      if (this.cache.has(key)) { this.lastCode = code; return setProblems(this.cache.get(key)); }
      const wait = 5000 - (Date.now() - this.lastAt);
      if (wait > 0) { this.timer = setTimeout(() => this.run(), wait); return; }
      this.lastAt = Date.now();
      const seq = ++this.seq;
      paintCheck('checking');
      let data;
      try { data = await post('/api/code/check', { language: id, code, cursor_line: cursorLine() }); } catch { data = null; }
      if (seq !== this.seq || id !== lang) return;
      if (!data) return paintCheck();
      if (data.ai === false) { NOVA.aiReady = false; return paintCheck(); }
      if (data.busy) { paintCheck('busy'); this.timer = setTimeout(() => this.run(), 4000); return; }
      if (!Array.isArray(data.problems)) return paintCheck();
      this.cache.set(key, data.problems);
      this.lastCode = code;
      if (els.code.value === code || els.code.value.split('\n').length === code.split('\n').length) setProblems(data.problems);
      else this.edited();                                     // lines moved meanwhile: check again
    },
  };

  function setProblems(list, fromCheck = true) {
    problems = list;
    problemLines = new Set(list.map(p => p.line));
    updateGutter(true);
    drawMarks();
    renderIssues();
    paintCheck();
    if (!B.panel.hidden) renderChips();
    if (!fromCheck) return;
    const fresh = list.find(p => !announced.has(p.line + '|' + p.message));
    list.forEach(p => announced.add(p.line + '|' + p.message));
    if (fresh) {
      flashMood('worried', 2200);
      say(fill(CB.bubbles.problem, { line: fresh.line }), fill(chipById('problem').question, { line: fresh.line }));
    } else if (!list.length && lastCount) {
      flashMood('happy', 1800);
      say(CB.bubbles.fixed);
    }
    lastCount = list.length;
  }
  function onLinesMoved() { if (problems.length) setProblems([], false); }   // old marks would point at the wrong lines
  function onLang() {
    if (!B.el) return;
    clearTimeout(live.timer);
    live.lastCode = null;
    lastRun = null;
    lastCount = 0;
    setProblems([], false);
  }

  function lineMetrics() {
    const s = getComputedStyle(els.code);
    return { lh: parseFloat(s.lineHeight) || 22, pad: parseFloat(s.paddingTop) || 14 };
  }
  function drawMarks() {
    const { lh, pad } = lineMetrics();
    B.marks.replaceChildren(...problems.map(p => {
      const d = document.createElement('div');
      d.className = 'mark';
      d.style.top = pad + (p.line - 1) * lh + 'px';
      d.style.height = lh + 'px';
      return d;
    }));
    syncMarks();
  }
  function syncMarks() { if (B.marks) B.marks.style.transform = `translateY(${-els.code.scrollTop}px)`; }

  function lineRange(n) {
    const lines = els.code.value.split('\n');
    const start = lines.slice(0, n - 1).reduce((sum, l) => sum + l.length + 1, 0);
    return { start, end: start + (lines[n - 1] || '').length, text: lines[n - 1] || '' };
  }
  function jumpTo(n) {
    const { start, end } = lineRange(n);
    els.code.focus();
    els.code.setSelectionRange(start, end);
    els.code.scrollTop = Math.max(0, (n - 1) * lineMetrics().lh - els.code.clientHeight / 3);
    updatePos();
  }
  function applyFix(p) {
    const { start, end, text } = lineRange(p.line);
    let fix = p.fix.replace(/\r?\n[\s\S]*$/, '');           // one line only
    if (!/^\s/.test(fix)) fix = text.match(/^\s*/)[0] + fix.trimStart();   // keep the indentation
    els.code.focus();
    els.code.setSelectionRange(start, end);
    insert(fix);                                             // undo (Ctrl + Z) still works
    setProblems(problems.filter(x => x !== p), false);
    flashMood('happy', 1400);
  }
  function renderIssues() {
    B.issues.hidden = !problems.length;
    B.issues.replaceChildren(...problems.map(p => {
      const li = document.createElement('li');
      li.innerHTML = `<span class="ln">${esc(fill(CB.check.line, { line: p.line }))}</span><span class="msg">${esc(p.message)}</span>`;
      if (p.fix) {
        const fix = document.createElement('button');
        fix.type = 'button';
        fix.className = 'mini fix';
        fix.textContent = CB.check.fix;
        fix.title = p.fix;
        fix.addEventListener('click', e => { e.stopPropagation(); applyFix(p); });
        li.append(fix);
      }
      const askBtn = document.createElement('button');
      askBtn.type = 'button';
      askBtn.className = 'mini';
      askBtn.textContent = CB.check.ask;
      askBtn.addEventListener('click', e => {
        e.stopPropagation();
        openPanel();
        askNova(fill(chipById('problem').question, { line: p.line }));
      });
      li.append(askBtn);
      li.addEventListener('click', () => jumpTo(p.line));
      return li;
    }));
  }
  function paintCheck(state) {
    let text, s;
    if (!live.on) { text = CB.check.off; s = 'off'; }
    else if (!NOVA.aiReady) { text = CB.check.no_ai; s = 'off'; }
    else if (state === 'checking') { text = CB.check.checking; s = 'checking'; }
    else if (state === 'busy') { text = CB.check.busy; s = 'off'; }
    else if (problems.length) { text = fill(CB.check.problems, { count: problems.length }); s = 'problems'; }
    else if (live.lastCode !== null) { text = CB.check.clean; s = 'clean'; }
    else { text = CB.check.label; s = 'idle'; }
    B.pillText.textContent = text;
    B.pill.dataset.state = s;
    B.pill.setAttribute('aria-pressed', String(live.on));
  }
  B.pill.addEventListener('click', () => {
    live.on = !live.on;
    store.set('nova-live-check', live.on ? 'on' : 'off');
    if (!live.on) { clearTimeout(live.timer); setProblems([], false); }
    else { live.lastCode = null; live.edited(); }
    paintCheck();
  });
  addEventListener('resize', drawMarks);

  setLang(lang, false);
  requestAnimationFrame(placeLens);
  paintCheck();
  wake();
  try {                                             // say hello once per visit
    if (!sessionStorage.getItem('nova-buddy-hello')) {
      sessionStorage.setItem('nova-buddy-hello', '1');
      setTimeout(() => say(CB.bubbles.hello), 1400);
    }
  } catch { }
})();
