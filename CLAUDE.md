# CLAUDE.md — rules for editing this project

Nova is a Flask study assistant (college project "STARS"). Keep it simple, premium and edit-proof.

## Edit-proof rules

1. **One place per kind of change.**
   - Text, quiz questions, notes, flashcards, suggestions, levels → `content.py` only.
   - Colours / fonts / radius / animation speed → tokens at the top of `static/css/base.css`.
   - The landing phone's finish → `--ti-*` (titanium frame) and `--back-glass-*` at the top of `static/css/landing.css` (`--holo` there is only the feature-tile accent).
   - Never hard-code user-facing text in `app.py`, the templates or the JS if it belongs in `content.py`.
2. **Validate edits.** `content.validate()` runs at import and must stay strict. Add a rule there for any new field.
3. **Tests must pass:** `python -m unittest discover -s tests`. Tests never hit the network (Gemini / Sarvam are patched).
4. **Every feature has an offline fallback.** Gemini down → notes from `content.py`. No Sarvam key → browser speech recognition. No AI flashcards → `content.py` flashcards.
5. **Secrets** only from environment / `.env`. Never log keys, never send them to the browser.
6. **No duplicate files or folders.** One template per page, one CSS + one JS per page, shared tokens in `base.css`.

## Design rules

- Apple-like: lots of space, Inter / system font, tight headline tracking, one accent blue (`--accent`).
- Animations are short and eased (`--ease`): fade + rise on entry, scale on press, card flip. Nothing flashy.
- Do **not** add lights/glows orbiting or circling the phone, sphere backgrounds, or fake status pills ("Core active"). The landing hero is a **realistic phone** in pure CSS 3D that slowly rotates (drag to spin) — keep it: a solid brushed-titanium side band (17 metal `.layer` slices whose highlight slides with the rotation via `--metal`), real side buttons, a polished rim, black glass with an OLED screen (status bar with the live time, camera pill, the Nova chat on a loop, home bar, glass glare + a sliding `--sheen`), and a frosted graphite back with a camera bump and an engraved logo. No hologram effects (scanlines, projector beams).
- Chat and Arena sit on the **topic backdrop** (`.backdrop`, built by `static/js/ambient.js`): soft aurora light + a dotted grid + faint code symbols of the chosen topic + fine grain. Its colours and symbols are each topic's `look` in `content.py`. Keep it subtle (low opacity); the themed Arena modes hide it.
- Controls on top of it are **liquid glass** (`.glass`, `--glass-*` tokens): the Beginner/Intermediate/Advanced switch and the vertical topic rail on the right. Their selection is a glass "lens" that stretches across the gap and settles. The real values live in hidden `<select>`s (`#subject`, `#level`) that the glass controls drive.
- Topic icons in the rail are simple original line icons in `templates/_icons.html` (never official language logos). A topic without an icon falls back to two letters.
- Sidebar actions animate on hover (New chat + spins, Flashcards fan, Arena wiggles with sparks, Code Field brackets spread) and play a full-screen effect on click (`novaFx.ripple`, `novaFx.deck`, `novaFx.portal`, `novaFx.code`). All respect `prefers-reduced-motion`.
- No fake features: every button must do something real.
- Respect `prefers-reduced-motion`.

## Landing page (/)

- Built to convert: hero (one promise, ONE main action = name + "Start learning", trust line under it) → **proof strip** → **Try a question** → how it works (3 steps) → **bento** features (each card has its own small looping picture) → the old way vs with Nova → FAQ → last call (same CTA + trust line). Every word is `LANDING` in `content.py` (validated by `_landing_problems`).
- **No fake proof.** No invented users, reviews, ratings or prices. The proof numbers are counted from `content.py` in `landing_text()` (`app.py`), the FAQ's `{topics}` and the "mistake comes back on day N" labels are filled from real data. Keep it that way.
- The headline's topic word cycles through the topic names (`#rotator`, gradient in the spark colours). The numbers count up when seen.
- **Try a question** (`/api/try`): GET gives a random question of the chosen topic WITHOUT the answer and remembers its id in the session; POST checks only that question, once. Never let it look up other questions (it would leak Arena answers).

## Chat attachments

- The chat box has a paperclip (`#attachBtn`), drag & drop over the chat (`#dropZone`) and paste-a-screenshot. All text, limits and allowed types are `ATTACH` in `content.py`.
- Pictures and PDFs go to Gemini as they are (`ai.answer(media=...)`; big photos are shrunk to 1600 px in the browser first). Code / text files are read as text (`texts=...`) and **kept with the conversation** (`conversations.files`, capped by `keep_text_kb`, oldest dropped first) so follow-up questions still see them. Pictures / PDFs are not stored; the saved message ends with the `ATTACH["stored"]` line ("📎 names").
- The server checks everything (`read_attachments` in `app.py`): count, size, extension for text, and the real file signature for pictures / PDFs — never trust the browser's type. Unsupported → a friendly `ATTACH["unsupported"]` message, never a crash.
- No AI → `ATTACH["offline"]` lists what arrived (with line counts). Tests fake `ai.answer`.

## Arena rules

- Game numbers (XP, timers, stakes, mastery goal), modes, ranks, grades and badge names live in `content.py` (`ARENA`, `ARENA_MODES`, `RANKS`, `GRADES`, `BADGES`). Badge *conditions* live in `game.py` (`BADGE_RULES`), one per badge id.
- Answers are checked only on the server. Never send the correct answer to the browser before the player answers, and never trust times sent by the browser (the server measures them).
- Questions are identified by a hash of topic + question text, so editing one question never breaks history for the others.
- Learning modes (practice, recall, review) require explain-back after a wrong answer. Runs (daily, duel, exam) don't; exams give no feedback until the end.
- Every mode has its own look, keyed by `data-mode` on the play/results views: practice = clean card, recall = chalkboard, review = taped sticky note, daily = sunrise banner, duel = battle screen (VS intro, swords, code rain), exam = exam paper (cover page, OMR bubbles, answer sheet, grade stamp). Keep them distinct.
- The Arena home must stay **idiot-proof**: a floating glass header (Chat/Arena/Code switch, rank + XP, profile menu with a separate "Sign out"), a slim profile strip, then a **full-screen 3D wheel** (no tabs, no "Up next" — both removed on request). Every mode AND **Leaderboard / Badges / Mastery** (`ARENA_RING["panels"]`, group `progress`) is a liquid-glass card on it (`#ring` in `arena.html`, "mode wheel" in `arena.js`, `ARENA_RING` text). The camera looks slightly down on the ring like a carousel. The ring is as wide as the screen (radius ≈ 60% of the window, set in `ringLayout`): cards rise out of a dark void at the back (`.void`, opacity fades to 0 at the back), sweep past the screen edges and come toward you. Wide screens get extra copies of every card so there are no gaps (copies: `data-copy`, `aria-hidden`, no Tab stop; tags use `data-tag` so every copy updates). Each card's preview picture plays a small loop of its mode (options light up, chalk writes, sticky note sways, swords clash, grade stamps down, podium rises, medals flip, bars fill). The page clips sideways at `html, body` (never at `.page`), or the wheel gets cut to the 880px column. It turns slowly left-to-right; pointing at it zooms the camera in (`.zoom`) and slows it, pointing at a card lifts it and holds the wheel still; drag/swipe spins it with momentum (a drag never opens a card); arrow keys turn it, Enter opens the front card; **Learn / Compete / Progress** chips turn to that group. Cards are **quiet frosted glass** (no colourful edges): white glass, a soft per-card `--tint` only in the preview, and a very faint white glow (`--glow` 0..1, set every frame in `ringPaint`) that slowly rises as a card comes to the front and dims as it leaves. Each card shows a mini preview of what it opens, its group and its action (`cta`). **Clicking draws the card from the deck** (`drawCard` in `arena.js`): a copy lifts out and travels to the middle with its own move (`DRAW`: practice glides, recall turns over, review peels off, daily rises and brightens, exam tips back like paper, board rises, badges spin like a coin, mastery fills with light, duel is cut in two by `splitAway`), then what it opens takes over and the copy fades into it. Every wait has a timeout, so a paused tab can never leave a copy stuck. Leaderboard / Badges / Mastery open **full screen** (`#fullView` fades in; back arrow or Esc fades it out). The wheel stops itself off screen or behind the full-screen view; with reduced motion it's a flat grid. Never make one click do something destructive.
- Points always go live: after every answer a chip flies to the score it adds to (XP, daily points, duel side, exam answer sheet). Duel scores are visible to both players while playing.

## Code Field rules

- `/code` is **Code Field**: write code and run it. All text, starter programs and the SQL sample database are `CODE_FIELD` in `content.py` (languages: python, java, c, javascript, html, sql; each has `indent` and a time limit `seconds`).
- Browser languages: Python = Pyodide in a *module* Web Worker, SQL = sql.js in a worker, JavaScript = a fresh worker per run, HTML = `<iframe sandbox="allow-scripts allow-modals">` (never add `allow-same-origin`). Pyodide / sql.js load from jsDelivr on first use (versions in `RUNTIME` at the top of `static/js/code.js`).
- **Java and C** compile and run on the computer Nova runs on (`runner.py`, `/api/code/*`), and ONLY for a browser on that same computer: localhost remote address + localhost Host header + `X-Nova-Runner` header. Never loosen these checks (they block other devices, DNS rebinding and other websites). `NOVA_LOCAL_RUNNER=0` switches it off. Limits: compile 30 s, CPU time = the language's `seconds` (waiting for input is free), 5 min wall clock, 200 KB output, 3 runs at once; Nova's `*_API_KEY` / secret env vars are removed before a program starts. Missing compiler → `CODE_FIELD["not_installed"]` (winget command), never a fake run. Tests use fake programs (`tests/test_runner.py`), never real compilers.
- Every run has a time limit; a stuck worker is terminated, never left running. Offline: JavaScript and HTML still work; Python/SQL show `CODE_FIELD["offline"]`.
- **Live input:** `/code` is served with `Cross-Origin-Opener-Policy: same-origin` + `Cross-Origin-Embedder-Policy: credentialless`, so the page can share memory with the worker. `input()` / `prompt()` pause the worker (`Atomics.wait`) and an answer box appears in the output; the time limit is paused while waiting. Without isolation (old browser, LAN address) the Input box is the fallback. Keep any new cross-origin resource CORS/CORP-friendly or it will be blocked.
- Static URLs get `?v=<mtime>` automatically (`_fresh_static_files` in `app.py`), so browsers never run stale JS/CSS.
- Don't add a language without a real way to run it — no fake buttons.

## Nova code buddy (Code Field)

- The little Nova in Code Field's bottom-right corner: Nova spark head with a face (`buddy-mask watch`, eyes follow the cursor) + an original body SVG in `code.html`. Its mood is `data-mood` on `#buddy`: idle (floats), typing (bobs, taps), running, thinking (dots, hand on chin), happy (jumps, sparks), worried (orange eyes, shakes), sleep (after 90 s idle, "z"). Moods are set only by `code.js`; all text is `CODE_BUDDY` in `content.py`.
- Click it (or Ctrl + I) for the chat. It answers ONLY about the student's current code (`CODE_BUDDY_PROMPT`); questions go to `/api/code/assist` with the code (line-numbered), last output, live-check problems and selection. Quick actions are `CODE_BUDDY["chips"]` (explain, error, hint, selection, problem).
- **Live check** (`/api/code/check`, `CODE_CHECK_PROMPT`, JSON reply): flags real error lines while typing (red line band, red line number, list under the editor with one-click **Fix** and **Ask**). It must stay cheap: only after the student edits (never on page load or language switch), after a 1.8 s pause, never twice for the same code (client + server cache), at most one call per 5 s per page and 3 s per computer (server). The pill in the editor bar turns it off.
- No Gemini key → the buddy says `CODE_BUDDY["offline"]`, the live check shows "needs AI"; nothing breaks. Tests always fake `ai.code_answer` / `ai.code_check`.
- Opening Code Field from any link plays `novaFx.code` (`ambient.js`): a dark screen grows from the click, `< / >` snap together, `CODE_FIELD["intro_lines"]` type out; arriving, the brackets fly apart.

## Logo and easter egg

- The logo **everywhere** (headers, phone, Chat welcome, Arena, landing hero, Code buddy, Trial, easter egg, favicon `static/favicon.svg`) is the **Nova spark**: an original burst of 5 long + 5 short rounded rays around an open centre with a core dot, red→gold (`--spark-*` in `base.css`), in `templates/_mask.html`. Inspired by the simple warm style of the Claude mark — never a copy of Claude's or any other brand's logo, or of any character's helmet/mask (the user once asked for an exact Iron Man copy, then switched to this).
- Macros: `mask_defs()` once per page; `spark(cls)` = the plain mark next to the name; `mask(cls)` = the same spark as a character (`.logo-mark`), with a face in its core (dark disc + two eyes `.nm-eyes` / `.nm-eye`). The face only shows on `watch`, `buddy-mask`, `bp-mask`, `trial-mask`, `egg-mask`. Rays grow out on load (`intro` = slower burst + eyes ignite), it turns one notch on hover. The favicon is a hard-coded copy of the drawing: change both together.
- Mask classes: `big`, `intro`, `watch` (eyes follow the cursor), `hero-mask`, `trial-mask`. `--mask-visor` / `--mask-eye` / `--mask-shadow` style the face and glow; `html.guardian` turns the whole spark gold.
- `static/js/egg.js` is shared by every page: 5 quick clicks on a big spark → hint; the secret code ↑↑↓↓←→←→BA (or holding a woken spark on phones) → awakening scene → Trial of the Guardian in the Arena (`/api/arena/trial`: hardest questions by global accuracy, one mistake ends it, once a day) → secret `guardian` badge. All its text is `EASTER_EGG` in `content.py`.
- Secret badges (`"secret": True`) are shown as `EASTER_EGG["secret_name"]` until earned.

## Layout

```
app.py          routes + chat logic
arena.py        Arena API: accounts, XP, runs, duels, Mistake Bank, leaderboard (SQLite)
game.py         Arena rules as pure functions: XP, ranks, grading, typed answers, mastery, badges
ai.py           Gemini + Sarvam calls (return None on failure)
chat_store.py   SQLite chat history (per-browser, 6-hour expiry)
runner.py       Code Field: compile + run Java / C on this computer (localhost only, limits, live stdin)
content.py      everything Nova says + Arena numbers + Code Field text/starters + NOVA_PROMPT (Gemini rules)
templates/      landing.html, chat.html, arena.html, code.html, _mask.html (logo macros), _icons.html (topic icons)
static/css/     base.css (tokens + glass + header + segmented + backdrop + FX + logo), landing.css, chat.css, arena.css, code.css
static/js/      landing.js, chat.js, arena.js, code.js, egg.js (shared: logo + easter egg), ambient.js (shared: backdrop + lens/header + FX)
tests/          test_chat.py, test_content.py, test_arena.py
```
