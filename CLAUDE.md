# CLAUDE.md — rules for editing this project

Nova is a Flask study assistant (college project "STARS"). Keep it simple, premium and edit-proof.

## Edit-proof rules

1. **One place per kind of change.**
   - Text, quiz questions, notes, flashcards, suggestions, levels → `content.py` only.
   - Colours / fonts / radius / animation speed → tokens at the top of `static/css/base.css`.
   - Hologram tint → `--holo` / `--holo-2` at the top of `static/css/landing.css`.
   - Never hard-code user-facing text in `app.py`, the templates or the JS if it belongs in `content.py`.
2. **Validate edits.** `content.validate()` runs at import and must stay strict. Add a rule there for any new field.
3. **Tests must pass:** `python -m unittest discover -s tests`. Tests never hit the network (Gemini / Sarvam are patched).
4. **Every feature has an offline fallback.** Gemini down → notes from `content.py`. No Sarvam key → browser speech recognition. No AI flashcards → `content.py` flashcards.
5. **Secrets** only from environment / `.env`. Never log keys, never send them to the browser.
6. **No duplicate files or folders.** One template per page, one CSS + one JS per page, shared tokens in `base.css`.

## Design rules

- Apple-like: lots of space, Inter / system font, tight headline tracking, one accent blue (`--accent`).
- Animations are short and eased (`--ease`): fade + rise on entry, scale on press, card flip. Nothing flashy.
- Do **not** add lights/glows orbiting or circling the phone, sphere backgrounds, or fake status pills ("Core active"). The landing hero is the holographic phone that slowly rotates (drag to spin) — keep it.
- Chat and Arena sit on the **topic backdrop** (`.backdrop`, built by `static/js/ambient.js`): soft aurora light + a dotted grid + faint code symbols of the chosen topic + fine grain. Its colours and symbols are each topic's `look` in `content.py`. Keep it subtle (low opacity); the themed Arena modes hide it.
- Controls on top of it are **liquid glass** (`.glass`, `--glass-*` tokens): the Beginner/Intermediate/Advanced switch and the vertical topic rail on the right. Their selection is a glass "lens" that stretches across the gap and settles. The real values live in hidden `<select>`s (`#subject`, `#level`) that the glass controls drive.
- Topic icons in the rail are simple original line icons in `templates/_icons.html` (never official language logos). A topic without an icon falls back to two letters.
- Sidebar actions animate on hover (New chat + spins, Flashcards fan, Arena wiggles with sparks) and play a full-screen effect on click (`novaFx.ripple`, `novaFx.deck`, `novaFx.portal`). All respect `prefers-reduced-motion`.
- No fake features: every button must do something real.
- Respect `prefers-reduced-motion`.

## Arena rules

- Game numbers (XP, timers, stakes, mastery goal), modes, ranks, grades and badge names live in `content.py` (`ARENA`, `ARENA_MODES`, `RANKS`, `GRADES`, `BADGES`). Badge *conditions* live in `game.py` (`BADGE_RULES`), one per badge id.
- Answers are checked only on the server. Never send the correct answer to the browser before the player answers, and never trust times sent by the browser (the server measures them).
- Questions are identified by a hash of topic + question text, so editing one question never breaks history for the others.
- Learning modes (practice, recall, review) require explain-back after a wrong answer. Runs (daily, duel, exam) don't; exams give no feedback until the end.
- Every mode has its own look, keyed by `data-mode` on the play/results views: practice = clean card, recall = chalkboard, review = taped sticky note, daily = sunrise banner, duel = battle screen (VS intro, swords, code rain), exam = exam paper (cover page, OMR bubbles, answer sheet, grade stamp). Keep them distinct.
- Points always go live: after every answer a chip flies to the score it adds to (XP, daily points, duel side, exam answer sheet). Duel scores are visible to both players while playing.

## Logo and easter egg

- The logo is the **Nova Guardian mask**, an original design in `templates/_mask.html` (Jinja macros `mask_defs()` once per page, `mask(classes)` per use). Never replace it with a copy of an existing character or franchise mask.
- Mask classes: `big`, `intro` (draws itself on load), `watch` (eyes follow the cursor), `hero-mask`, `trial-mask`. Colours are the `--mask-*` tokens in `base.css`; `html.guardian` turns it gold.
- `static/js/egg.js` is shared by every page: 5 quick clicks on a big mask → hint; the secret code ↑↑↓↓←→←→BA (or holding a woken mask on phones) → awakening scene → Trial of the Guardian in the Arena (`/api/arena/trial`: hardest questions by global accuracy, one mistake ends it, once a day) → secret `guardian` badge. All its text is `EASTER_EGG` in `content.py`.
- Secret badges (`"secret": True`) are shown as `EASTER_EGG["secret_name"]` until earned.

## Layout

```
app.py          routes + chat logic
arena.py        Arena API: accounts, XP, runs, duels, Mistake Bank, leaderboard (SQLite)
game.py         Arena rules as pure functions: XP, ranks, grading, typed answers, mastery, badges
ai.py           Gemini + Sarvam calls (return None on failure)
chat_store.py   SQLite chat history (per-browser, 6-hour expiry)
content.py      everything Nova says + Arena numbers
templates/      landing.html, chat.html, arena.html, _mask.html (logo macros), _icons.html (topic icons)
static/css/     base.css (tokens + glass + backdrop + FX + mask), landing.css, chat.css, arena.css
static/js/      landing.js, chat.js, arena.js, egg.js (shared: mask + easter egg), ambient.js (shared: backdrop + FX)
tests/          test_chat.py, test_content.py, test_arena.py
```
