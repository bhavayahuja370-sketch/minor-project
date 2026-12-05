# Nova — study assistant (STARS)

A small Flask web app for students: ask questions, take quick quizzes, make
flashcards, and talk instead of typing.

## Run it

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## Keys (optional)

Copy `.env.example` to `.env` and fill in what you have:

| Key | What it turns on | Without it |
| --- | --- | --- |
| `GEMINI_API_KEY` | Full AI answers and flashcards on any topic | Built-in notes for Python, HTML, CSS, JavaScript, Java, SQL, DBMS |
| `SARVAM_API_KEY` | Voice input via Sarvam (good with Hindi / Hinglish) | Browser speech recognition (Chrome / Edge) |

Keys are only read on the server. Never put them in HTML or JavaScript, and never commit `.env`.

## Features

- **Look** — a soft aurora background with faint code symbols of your topic (SQL shows `SELECT`, `JOIN`…; Python shows `def`, `>>>`…). Pick the topic from the vertical glass rail on the right (click, drag, scroll or arrow keys) and the level from the glass switch at the top.
- **Ask** — answers in Markdown, adapted to Beginner / Intermediate / Advanced. Nova remembers the last few messages of the chat.
- **Quiz** — “Quiz me on SQL”. Tap A–D; the right answer turns green.
- **Flashcards** — any topic, tap to flip, ← → to move.
- **Voice** — mic button to ask; speaker button reads an answer aloud.
- **History** — chats are saved per browser for 6 hours after the last message, and can be deleted from the sidebar.

### Arena (`/arena`) — compete and learn hard

Create a username to join. Every answer is checked on the server, so scores are fair. Each mode has its own look, and points fly live to whoever earns them.

| Mode | What it does | Look |
| --- | --- | --- |
| Practice | Multiple choice, XP + speed bonus + combo | Clean card |
| Recall | Type the answer yourself, more XP | Chalkboard |
| Mistake Bank | Every wrong answer returns, spaced over days, until right 3 times | Taped sticky note |
| Daily Challenge | Same 10 questions for everyone, one attempt, live rank | Sunrise banner with calendar |
| Duel | 5 questions vs a friend (by username or code), winner takes 20 XP, live scores | Battle screen: VS intro, clashing swords, falling code |
| Exam | 20 questions, 20 minutes, no hints, grade + full report | Exam paper with OMR bubbles and a grade stamp |

Plus XP ranks, weekly/daily/all-time leaderboards (filter by topic), day streaks, 12 badges, mastery per topic, and a nudge towards your weakest topic. After a wrong answer in Practice, Recall or the Mistake Bank you must give the right answer before moving on.

### The Guardian (logo + easter egg)

The logo is the Nova Guardian mask, an original design. It draws itself on load, blinks, breathes, scans when you hover, and on the landing page its eyes follow your cursor.

There's a secret hidden in Nova. Hints, if you want them:
1. Click the big mask five times, quickly.
2. Ask Nova in chat: “who guards the stars?”
3. Pass what you find, and the mask is yours in gold.

## Where things are

| To change… | Edit |
| --- | --- |
| Anything Nova says: quiz questions, notes, flashcards, suggestions, levels | `content.py` |
| Arena numbers (XP, timers, duel stake), ranks, grades, badge names | `content.py` (`ARENA`, `RANKS`, `GRADES`, `BADGES`) |
| Badge conditions, XP formula, mastery rule | `game.py` |
| Arena look per mode (chalkboard, exam paper, duel…) | `static/css/arena.css` (section “Every mode has its own look”) |
| A topic's background colours and floating code symbols | `content.py` (each topic's `look`, plus `ANY_TOPIC_LOOK`) |
| Topic icons in the right-hand rail | `templates/_icons.html` |
| Glass look (blur, borders, lens) | `static/css/base.css` (`--glass-*`, `--lens-bg`) |
| The logo mask | `templates/_mask.html` (shape), `static/css/base.css` (`--mask-*` colours, animations) |
| Easter egg text and trial rules | `content.py` (`EASTER_EGG`, `ARENA["trial_*"]`) |
| Colours, fonts, corner radius, animation speed | `static/css/base.css` (top of file) |
| Hologram colours on the landing page | `static/css/landing.css` (top of file) |
| AI prompt and Gemini models | `ai.py` |
| Routes / chat logic | `app.py` |
| Chat history storage | `chat_store.py` |

After editing, run the checks:

```powershell
python -m unittest discover -s tests
```

If `content.py` has a mistake (for example a quiz answer that isn't A–D), the app
refuses to start and tells you exactly which question is wrong.

## Deploying

- **Render / any host:** start command `gunicorn app:app`. Set the keys as environment variables, plus `FLASK_SECRET_KEY` (any long random string, kept the same between deploys).
- **Vercel:** `api/index.py` exposes the app.
- Chat history uses SQLite at `instance/nova_chats.sqlite3`. On hosts with a temporary disk it resets on redeploy; set `CHAT_DATABASE` to a path on a persistent disk to keep it.
