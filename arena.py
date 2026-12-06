"""Arena backend: accounts, XP, practice, Mistake Bank, Daily Challenge, duels,
exams, leaderboards and badges.

Rules and numbers live in game.py / content.py. This file only stores and serves.
Answers are always checked here on the server, and correct answers are never sent
to the browser before the player answers, so the leaderboard stays fair.
"""
import json
import os
import random
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from uuid import uuid4

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

import content
import game

bp = Blueprint("arena", __name__, url_prefix="/api")
CFG = content.ARENA
LEARNING_MODES = ("practice", "recall", "review")
TIMED_SECONDS = {"daily": CFG["daily_seconds"], "duel": CFG["duel_seconds"], "trial": CFG["trial_seconds"]}
GRACE = 2  # seconds allowed for network delay


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, pw_hash TEXT NOT NULL,
    xp INTEGER NOT NULL DEFAULT 0, combo INTEGER NOT NULL DEFAULT 0, best_combo INTEGER NOT NULL DEFAULT 0,
    day_streak INTEGER NOT NULL DEFAULT 0, last_day TEXT, mistakes_cleared INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS asks (
    id TEXT PRIMARY KEY, user_id INTEGER NOT NULL, qid TEXT NOT NULL, mode TEXT NOT NULL,
    run_id INTEGER, typed INTEGER NOT NULL, served_at REAL NOT NULL, answered_at REAL,
    needs_fix INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS asks_user ON asks(user_id, answered_at);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, qid TEXT NOT NULL, topic TEXT NOT NULL,
    mode TEXT NOT NULL, run_id INTEGER, correct INTEGER NOT NULL, given TEXT, seconds REAL NOT NULL,
    day TEXT NOT NULL, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS answers_user ON answers(user_id, topic);
CREATE TABLE IF NOT EXISTS xp_log (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, amount INTEGER NOT NULL, topic TEXT,
    reason TEXT NOT NULL, created_at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS xp_log_time ON xp_log(created_at);
CREATE TABLE IF NOT EXISTS mistakes (
    user_id INTEGER NOT NULL, qid TEXT NOT NULL, right_in_row INTEGER NOT NULL DEFAULT 0,
    due_at REAL NOT NULL, PRIMARY KEY (user_id, qid));
CREATE TABLE IF NOT EXISTS badges (
    user_id INTEGER NOT NULL, badge TEXT NOT NULL, earned_at REAL NOT NULL, PRIMARY KEY (user_id, badge));
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL,
    qids TEXT NOT NULL, total INTEGER NOT NULL, pos INTEGER NOT NULL DEFAULT 0, started_at REAL NOT NULL,
    deadline REAL, finished_at REAL, correct INTEGER NOT NULL DEFAULT 0, score INTEGER NOT NULL DEFAULT 0,
    seconds REAL NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS runs_once ON runs(user_id, kind, ref) WHERE kind IN ('daily', 'duel');
CREATE TABLE IF NOT EXISTS duels (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, challenger_id INTEGER NOT NULL, opponent_id INTEGER,
    topic TEXT, qids TEXT NOT NULL, created_at REAL NOT NULL, winner_id INTEGER, settled_at REAL);
"""


def init_db(app):
    with app.app_context(), connect() as db:
        db.executescript(SCHEMA)


@contextmanager
def connect():
    path = current_app.config["CHAT_DATABASE"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def today():
    return date.today().isoformat()


def error(message, status=400):
    return jsonify({"error": message}), status


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
USERNAME = re.compile(r"[A-Za-z0-9_]{3,20}")


def current_user(db):
    uid = session.get("user_id")
    return db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None


def signed_in(view):
    """Pass (db, user) to the view, or answer 401."""
    def wrapper(*args, **kwargs):
        with connect() as db:
            user = current_user(db)
            if user is None:
                return error("Please sign in to the Arena first.", 401)
            return view(db, user, *args, **kwargs)
    wrapper.__name__ = view.__name__
    return wrapper


@bp.post("/auth/register")
def register():
    data = request.get_json(silent=True) or {}
    name, password = str(data.get("username", "")).strip(), str(data.get("password", ""))
    if not USERNAME.fullmatch(name):
        return error("Username: 3–20 letters, numbers or _.")
    if len(password) < 6:
        return error("Password: at least 6 characters.")
    with connect() as db:
        try:
            cur = db.execute("INSERT INTO users(username, pw_hash, created_at) VALUES (?,?,?)",
                             (name, generate_password_hash(password), time.time()))
        except sqlite3.IntegrityError:
            return error("That username is taken.", 409)
    session["user_id"] = cur.lastrowid
    session.permanent = True
    return jsonify({"ok": True})


@bp.post("/auth/login")
def login():
    data = request.get_json(silent=True) or {}
    with connect() as db:
        user = db.execute("SELECT * FROM users WHERE username=?", (str(data.get("username", "")).strip(),)).fetchone()
    if user is None or not check_password_hash(user["pw_hash"], str(data.get("password", ""))):
        return error("Wrong username or password.", 401)
    session["user_id"] = user["id"]
    session.permanent = True
    return jsonify({"ok": True})


@bp.post("/auth/logout")
def logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Stats, mastery, badges
# ---------------------------------------------------------------------------
def topic_mastery(db, uid):
    rows = db.execute("SELECT topic, correct, day FROM answers WHERE user_id=? ORDER BY id DESC", (uid,)).fetchall()
    by_topic = {t: [] for t in game.TOPIC_NAMES}
    for row in rows:
        by_topic.setdefault(row["topic"], []).append((bool(row["correct"]), row["day"]))
    result = []
    for topic in game.TOPIC_NAMES:
        percent, mastered = game.mastery(by_topic[topic])
        result.append({"topic": topic, "percent": percent, "answered": len(by_topic[topic]), "mastered": mastered})
    return result


def nudge(mastery_rows):
    """The topic Nova pushes you to work on next."""
    practised = [m for m in mastery_rows if m["percent"] is not None and not m["mastered"]]
    weakest = min(practised, key=lambda m: m["percent"], default=None)
    if weakest and weakest["percent"] < CFG["mastery_goal"]:
        return {"topic": weakest["topic"],
                "text": content.ARENA_TEXT["nudge"].format(topic=weakest["topic"], mastery=weakest["percent"])}
    fresh = next((m for m in mastery_rows if m["percent"] is None), None)
    if fresh:
        return {"topic": fresh["topic"], "text": content.ARENA_TEXT["nudge_new"].format(topic=fresh["topic"])}
    return weakest and {"topic": weakest["topic"],
                        "text": content.ARENA_TEXT["nudge"].format(topic=weakest["topic"], mastery=weakest["percent"])}


def stats(db, user):
    uid = user["id"]
    one = lambda sql, *a: db.execute(sql, (uid, *a)).fetchone()[0] or 0  # noqa: E731
    settled = db.execute("SELECT winner_id FROM duels WHERE (challenger_id=? OR opponent_id=?) AND settled_at IS NOT NULL "
                         "ORDER BY settled_at DESC LIMIT 2", (uid, uid)).fetchall()
    return {
        "correct_total": one("SELECT COUNT(*) FROM answers WHERE user_id=? AND correct=1"),
        "fast_correct": one("SELECT COUNT(*) FROM answers WHERE user_id=? AND correct=1 AND seconds < 5"),
        "max_topic_correct": one("SELECT MAX(c) FROM (SELECT COUNT(*) c FROM answers WHERE user_id=? AND correct=1 GROUP BY topic)"),
        "best_combo": user["best_combo"],
        "day_streak": user["day_streak"],
        "mistakes_cleared": user["mistakes_cleared"],
        "mastered_any": any(m["mastered"] for m in topic_mastery(db, uid)),
        "daily_perfect": bool(one("SELECT COUNT(*) FROM runs WHERE user_id=? AND kind='daily' AND finished_at IS NOT NULL AND correct=total")),
        "duel_wins": one("SELECT COUNT(*) FROM duels WHERE winner_id=?"),
        "comeback": len(settled) == 2 and settled[0]["winner_id"] == uid
                    and settled[1]["winner_id"] is not None and settled[1]["winner_id"] != uid,
        "exam_best": one("SELECT MAX(score) FROM runs WHERE user_id=? AND kind='exam' AND finished_at IS NOT NULL"),
        "trial_passed": bool(one("SELECT COUNT(*) FROM runs WHERE user_id=? AND kind='trial' AND finished_at IS NOT NULL AND correct=total")),
    }


def award_badges(db, user_id):
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    have = {r["badge"] for r in db.execute("SELECT badge FROM badges WHERE user_id=?", (user_id,))}
    new = [b for b in game.earned_badges(stats(db, user)) if b not in have]
    db.executemany("INSERT INTO badges(user_id, badge, earned_at) VALUES (?,?,?)",
                   [(user_id, b, time.time()) for b in new])
    return [{"id": b["id"], "name": b["name"], "text": b["text"], "glyph": b["glyph"]}
            for b in content.BADGES if b["id"] in new]


def add_xp(db, user_id, amount, topic, reason):
    """Add (or take) XP. Total XP never drops below zero. Returns the real change."""
    current = db.execute("SELECT xp FROM users WHERE id=?", (user_id,)).fetchone()["xp"]
    amount = max(amount, -current)
    if amount:
        db.execute("UPDATE users SET xp=xp+? WHERE id=?", (amount, user_id))
        db.execute("INSERT INTO xp_log(user_id, amount, topic, reason, created_at) VALUES (?,?,?,?,?)",
                   (user_id, amount, topic, reason, time.time()))
    return amount


def touch_streak(db, user):
    day = today()
    if user["last_day"] == day:
        return
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    streak = user["day_streak"] + 1 if user["last_day"] == yesterday else 1
    db.execute("UPDATE users SET day_streak=?, last_day=? WHERE id=?", (streak, day, user["id"]))


@bp.get("/me")
def me():
    with connect() as db:
        user = current_user(db)
        if user is None:
            return jsonify({"user": None})
        mastery_rows = topic_mastery(db, user["id"])
        have = {r["badge"]: r["earned_at"] for r in db.execute("SELECT * FROM badges WHERE user_id=?", (user["id"],))}
        daily = db.execute("SELECT * FROM runs WHERE user_id=? AND kind='daily' AND ref=?", (user["id"], today())).fetchone()
        due = db.execute("SELECT COUNT(*) FROM mistakes WHERE user_id=? AND due_at<=?", (user["id"], time.time())).fetchone()[0]
        total = db.execute("SELECT COUNT(*) FROM mistakes WHERE user_id=?", (user["id"],)).fetchone()[0]
        duels = [duel_view(db, d, user["id"]) for d in my_duels(db, user["id"])]
        return jsonify({
            "user": {"username": user["username"], "rank": game.rank(user["xp"]), "combo": user["combo"],
                     "best_combo": user["best_combo"], "day_streak": streak_now(user)},
            "mastery": mastery_rows,
            "nudge": nudge(mastery_rows),
            "mistakes": {"due": due, "total": total},
            "daily": {"done": bool(daily and daily["finished_at"]), "started": bool(daily),
                      "correct": daily["correct"] if daily else 0, "score": daily["score"] if daily else 0},
            "duels_waiting": sum(1 for d in duels if d["status"] == "your_turn"),
            "badges": [badge_view(b, b["id"] in have) for b in content.BADGES],
            "guardian": "guardian" in have,
        })


def badge_view(badge, earned):
    """Secret badges stay a mystery until earned."""
    if badge.get("secret") and not earned:
        return {"id": badge["id"], "name": content.EASTER_EGG["secret_name"], "text": content.EASTER_EGG["secret_text"],
                "glyph": "?", "earned": False, "secret": True}
    return {**badge, "earned": earned}


def streak_now(user):
    """A streak only counts if you studied today or yesterday."""
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    return user["day_streak"] if user["last_day"] in (today(), yesterday) else 0


# ---------------------------------------------------------------------------
# Serving questions
# ---------------------------------------------------------------------------
def public_question(db, ask, run=None):
    """What the browser may see: never the answer."""
    q = game.QUESTIONS[ask["qid"]]
    out = {"ask_id": ask["id"], "topic": q["topic"], "question": q["question"], "typed": bool(ask["typed"]),
           "mode": ask["mode"], "options": None if ask["typed"] else list(zip("ABCD", q["options"]))}
    if run:
        out["run"] = run_progress(run)
        if run["kind"] in TIMED_SECONDS:
            limit = TIMED_SECONDS[run["kind"]]
            out["seconds_left"] = max(0, round(limit - (time.time() - ask["served_at"]), 1))
            out["seconds_total"] = limit
    if ask["mode"] == "review":
        row = db.execute("SELECT right_in_row FROM mistakes WHERE user_id=? AND qid=?",
                         (ask["user_id"], ask["qid"])).fetchone()
        out["fixed"] = {"done": row["right_in_row"] if row else 0, "needed": CFG["mistake_clear_after"]}
    if ask["needs_fix"]:
        out["fix"] = fix_prompt(q, ask)
    return out


def fix_prompt(q, ask):
    return {"answer": q["answer"], "answer_text": game.answer_text(q), "why": q["why"],
            "type": "type" if ask["typed"] else "tap",
            "text": content.ARENA_TEXT["explain_back" if ask["typed"] else "explain_back_tap"]}


def serve(db, user_id, qid, mode, run_id=None, typed=False):
    ask_id = uuid4().hex
    db.execute("INSERT INTO asks(id, user_id, qid, mode, run_id, typed, served_at) VALUES (?,?,?,?,?,?,?)",
               (ask_id, user_id, qid, mode, run_id, int(typed), time.time()))
    return db.execute("SELECT * FROM asks WHERE id=?", (ask_id,)).fetchone()


def pick_learning_question(db, uid, mode, topic):
    if mode == "review":
        row = db.execute("SELECT qid FROM mistakes WHERE user_id=? AND due_at<=? ORDER BY due_at LIMIT 1",
                         (uid, time.time())).fetchone()
        if row is None:
            nxt = db.execute("SELECT MIN(due_at) FROM mistakes WHERE user_id=?", (uid,)).fetchone()[0]
            if nxt is None:
                return None, content.ARENA_TEXT["review_empty"]
            when = datetime.fromtimestamp(nxt).strftime("%a %d %b, %I:%M %p")
            return None, content.ARENA_TEXT["review_later"].format(when=when)
        qid = row["qid"]
        return (qid, bool(game.QUESTIONS[qid].get("accept"))), None

    if topic == "weakest":
        topic = (nudge(topic_mastery(db, uid)) or {}).get("topic")
    topic = topic if topic in game.TOPIC_NAMES else None
    typed = mode == "recall"
    candidates = game.pool(topic, typed=typed)
    if not candidates:
        return None, content.ARENA_TEXT["recall_empty"]
    recent = {r["qid"] for r in db.execute("SELECT qid FROM answers WHERE user_id=? ORDER BY id DESC LIMIT 12", (uid,))}
    fresh = [c for c in candidates if c not in recent] or candidates
    return (random.choice(fresh), typed), None


@bp.post("/arena/next")
@signed_in
def next_question(db, user):
    data = request.get_json(silent=True) or {}
    run_id = data.get("run_id")
    if run_id:
        run = db.execute("SELECT * FROM runs WHERE id=? AND user_id=?", (run_id, user["id"])).fetchone()
        if run is None:
            return error("That game was not found.", 404)
        if run["kind"] == "exam" and not run["finished_at"] and time.time() > run["deadline"] + GRACE:
            finish_run(db, run)
            run = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if run["finished_at"] or run["pos"] >= run["total"]:
            return jsonify({"finished": True, "summary": run_summary(db, run, user["id"])})
        open_ask = db.execute("SELECT * FROM asks WHERE run_id=? AND user_id=? AND answered_at IS NULL",
                              (run_id, user["id"])).fetchone()
        ask = open_ask or serve(db, user["id"], json.loads(run["qids"])[run["pos"]], run["kind"], run_id)
        return jsonify({"question": public_question(db, ask, run)})

    mode = data.get("mode")
    if mode not in LEARNING_MODES:
        return error("Unknown mode.")
    pending = db.execute("SELECT * FROM asks WHERE user_id=? AND needs_fix=1 ORDER BY served_at DESC LIMIT 1",
                         (user["id"],)).fetchone()
    if pending:
        return jsonify({"question": public_question(db, pending)})
    picked, message = pick_learning_question(db, user["id"], mode, data.get("topic"))
    if picked is None:
        return jsonify({"empty": True, "message": message})
    qid, typed = picked
    return jsonify({"question": public_question(db, serve(db, user["id"], qid, mode, typed=typed))})


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------
def is_right(q, ask, choice, text):
    return game.typed_correct(q, text) if ask["typed"] else str(choice or "").upper() == q["answer"]


def update_mistakes(db, uid, qid, correct, now):
    row = db.execute("SELECT * FROM mistakes WHERE user_id=? AND qid=?", (uid, qid)).fetchone()
    if not correct:
        db.execute("INSERT INTO mistakes(user_id, qid, right_in_row, due_at) VALUES (?,?,0,?) "
                   "ON CONFLICT(user_id, qid) DO UPDATE SET right_in_row=0, due_at=excluded.due_at", (uid, qid, now))
        return False
    if row is None or row["due_at"] > now:      # not in the bank, or not due yet: doesn't count
        return False
    streak = row["right_in_row"] + 1
    if streak >= CFG["mistake_clear_after"]:
        db.execute("DELETE FROM mistakes WHERE user_id=? AND qid=?", (uid, qid))
        db.execute("UPDATE users SET mistakes_cleared=mistakes_cleared+1 WHERE id=?", (uid,))
        return True
    due = now + CFG["mistake_intervals_hours"][streak - 1] * 3600
    db.execute("UPDATE mistakes SET right_in_row=?, due_at=? WHERE user_id=? AND qid=?", (streak, due, uid, qid))
    return False


@bp.post("/arena/answer")
@signed_in
def answer(db, user):
    data = request.get_json(silent=True) or {}
    ask = db.execute("SELECT * FROM asks WHERE id=? AND user_id=?", (data.get("ask_id"), user["id"])).fetchone()
    if ask is None:
        return error("That question was not found.", 404)
    if ask["answered_at"]:
        return error("You already answered this one.", 409)
    q = game.QUESTIONS[ask["qid"]]
    now = time.time()
    seconds = round(now - ask["served_at"], 2)
    run = db.execute("SELECT * FROM runs WHERE id=?", (ask["run_id"],)).fetchone() if ask["run_id"] else None
    if run and run["finished_at"]:
        return jsonify({"finished": True, "summary": run_summary(db, run, user["id"])})

    given = data.get("text") if ask["typed"] else data.get("choice")
    correct = is_right(q, ask, data.get("choice"), data.get("text"))
    timed_out = bool(run and run["kind"] in TIMED_SECONDS and seconds > TIMED_SECONDS[run["kind"]] + GRACE)
    if run and run["kind"] == "exam" and now > run["deadline"] + GRACE:
        timed_out = True
    correct = correct and not timed_out

    # XP and combo
    xp = add_xp(db, user["id"], game.xp_for(correct, seconds, user["combo"], bool(ask["typed"])), q["topic"], ask["mode"])
    combo = user["combo"] + 1 if correct else 0
    db.execute("UPDATE users SET combo=?, best_combo=MAX(best_combo, ?) WHERE id=?", (combo, combo, user["id"]))
    touch_streak(db, user)

    db.execute("INSERT INTO answers(user_id, qid, topic, mode, run_id, correct, given, seconds, day, created_at) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)",
               (user["id"], ask["qid"], q["topic"], ask["mode"], ask["run_id"], int(correct),
                None if given is None else str(given)[:120], seconds, today(), now))
    cleared = update_mistakes(db, user["id"], ask["qid"], correct, now)
    needs_fix = ask["mode"] in LEARNING_MODES and not correct
    db.execute("UPDATE asks SET answered_at=?, needs_fix=? WHERE id=?", (now, int(needs_fix), ask["id"]))

    result = {"correct": correct, "timed_out": timed_out, "xp": xp, "combo": combo, "cleared": cleared}
    if ask["mode"] == "review":
        row = db.execute("SELECT right_in_row FROM mistakes WHERE user_id=? AND qid=?", (user["id"], ask["qid"])).fetchone()
        result["fixed"] = {"done": CFG["mistake_clear_after"] if cleared else (row["right_in_row"] if row else 0),
                           "needed": CFG["mistake_clear_after"]}
    new_badges = []
    if run:
        points = game.daily_points(correct, seconds, CFG["daily_seconds"]) if run["kind"] == "daily" else int(correct)
        db.execute("UPDATE runs SET pos=pos+1, correct=correct+?, score=score+?, seconds=seconds+? WHERE id=?",
                   (int(correct), points if run["kind"] != "exam" else 0, seconds, run["id"]))
        run = db.execute("SELECT * FROM runs WHERE id=?", (run["id"],)).fetchone()
        if run["pos"] >= run["total"] or (run["kind"] == "trial" and not correct):   # one mistake ends a trial
            new_badges = finish_run(db, run)
            run = db.execute("SELECT * FROM runs WHERE id=?", (run["id"],)).fetchone()
        result["run"] = run_progress(run)
        result["finished"] = bool(run["finished_at"])
    if not (run and run["kind"] == "exam"):          # exams give no feedback until the end
        result.update(answer=q["answer"], answer_text=game.answer_text(q), why=q["why"])
    if needs_fix:
        result["fix"] = fix_prompt(q, dict(ask) | {"needs_fix": 1})

    result["new_badges"] = new_badges + award_badges(db, user["id"])
    fresh = db.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    result["rank"] = game.rank(fresh["xp"])
    result["leveled_up"] = game.rank(user["xp"])["name"] != result["rank"]["name"] and xp > 0
    return jsonify(result)


@bp.post("/arena/fix")
@signed_in
def fix(db, user):
    """Explain-back: after a wrong answer you must give the right one before moving on."""
    data = request.get_json(silent=True) or {}
    ask = db.execute("SELECT * FROM asks WHERE id=? AND user_id=? AND needs_fix=1",
                     (data.get("ask_id"), user["id"])).fetchone()
    if ask is None:
        return jsonify({"ok": True})
    if not is_right(game.QUESTIONS[ask["qid"]], ask, data.get("choice"), data.get("text")):
        return jsonify({"ok": False})
    db.execute("UPDATE asks SET needs_fix=0 WHERE id=?", (ask["id"],))
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Runs: Daily Challenge, Exam, Duel games
# ---------------------------------------------------------------------------
def create_run(db, uid, kind, ref, qids, deadline=None):
    cur = db.execute("INSERT INTO runs(user_id, kind, ref, qids, total, started_at, deadline) VALUES (?,?,?,?,?,?,?)",
                     (uid, kind, ref, json.dumps(qids), len(qids), time.time(), deadline))
    return cur.lastrowid


def run_progress(run):
    out = {"id": run["id"], "kind": run["kind"], "pos": run["pos"], "total": run["total"],
           "correct": run["correct"], "finished": bool(run["finished_at"]),
           "score": run["score"] if run["kind"] == "daily" else run["correct"]}
    if run["deadline"]:
        out["seconds_left"] = max(0, round(run["deadline"] - time.time()))
    return out


def finish_run(db, run):
    """Close a run. Returns badges the run's player just earned."""
    if run["finished_at"]:
        return []
    now = time.time()
    db.execute("UPDATE asks SET answered_at=? WHERE run_id=? AND answered_at IS NULL", (now, run["id"]))
    score = run["score"]
    if run["kind"] == "exam":
        score = round(100 * run["correct"] / run["total"])
    db.execute("UPDATE runs SET finished_at=?, score=? WHERE id=?", (now, score, run["id"]))
    if run["kind"] == "duel":
        settle_duel(db, int(run["ref"]), skip_user=run["user_id"])
    return award_badges(db, run["user_id"])


def run_summary(db, run, uid):
    summary = {"kind": run["kind"], "correct": run["correct"], "total": run["total"],
               "seconds": round(run["seconds"], 1), "score": run["score"]}
    if run["kind"] == "exam":
        answered = {a["qid"]: a for a in db.execute("SELECT * FROM answers WHERE run_id=?", (run["id"],))}
        rows, per_topic = [], {}
        for qid in json.loads(run["qids"]):
            q, a = game.QUESTIONS[qid], answered.get(qid)
            ok = bool(a and a["correct"])
            right, total = per_topic.get(q["topic"], (0, 0))
            per_topic[q["topic"]] = (right + ok, total + 1)
            rows.append({"topic": q["topic"], "question": q["question"], "correct": ok,
                         "given": a["given"] if a else None, "seconds": a["seconds"] if a else None,
                         "answer": q["answer"], "answer_text": game.answer_text(q), "why": q["why"]})
        summary.update(percent=run["score"], grade=game.grade(run["score"]), questions=rows,
                       topics=[{"topic": t, "correct": r, "total": n, "percent": round(100 * r / n)}
                               for t, (r, n) in per_topic.items()])
    if run["kind"] == "duel":
        duel = db.execute("SELECT * FROM duels WHERE id=?", (int(run["ref"]),)).fetchone()
        summary["duel"] = duel_view(db, duel, uid)
    return summary


@bp.post("/arena/daily")
@signed_in
def start_daily(db, user):
    run = db.execute("SELECT id FROM runs WHERE user_id=? AND kind='daily' AND ref=?", (user["id"], today())).fetchone()
    run_id = run["id"] if run else create_run(db, user["id"], "daily", today(), game.daily_questions(today()))
    return jsonify({"run_id": run_id})


@bp.post("/arena/trial")
@signed_in
def start_trial(db, user):
    """The secret Trial of the Guardian: the hardest questions (lowest accuracy across
    all players), once a day. Unfinished trials can be resumed the same day."""
    run = db.execute("SELECT * FROM runs WHERE user_id=? AND kind='trial' AND ref=?", (user["id"], today())).fetchone()
    if run and run["finished_at"]:
        return error(content.EASTER_EGG["already"], 409)
    if run:
        return jsonify({"run_id": run["id"]})
    hardest = [r["qid"] for r in db.execute(
        "SELECT qid FROM answers GROUP BY qid HAVING COUNT(*) >= 2 ORDER BY AVG(correct), COUNT(*) DESC LIMIT 12")
        if r["qid"] in game.QUESTIONS]
    need = CFG["trial_questions"]
    picked = random.sample(hardest, min(need, len(hardest)))
    picked += random.sample([q for q in game.QUESTIONS if q not in picked], need - len(picked))
    return jsonify({"run_id": create_run(db, user["id"], "trial", today(), picked)})


@bp.post("/arena/exam")
@signed_in
def start_exam(db, user):
    qids = game.exam_questions()
    deadline = time.time() + len(qids) * CFG["exam_seconds_per_question"]
    return jsonify({"run_id": create_run(db, user["id"], "exam", uuid4().hex, qids, deadline)})


# ---------------------------------------------------------------------------
# Duels
# ---------------------------------------------------------------------------
def my_duels(db, uid):
    return db.execute("SELECT * FROM duels WHERE challenger_id=? OR opponent_id=? ORDER BY created_at DESC LIMIT 30",
                      (uid, uid)).fetchall()


def duel_view(db, duel, uid):
    names = {r["id"]: r["username"] for r in db.execute(
        "SELECT id, username FROM users WHERE id IN (?, ?)", (duel["challenger_id"], duel["opponent_id"] or -1))}
    runs = {r["user_id"]: r for r in db.execute("SELECT * FROM runs WHERE kind='duel' AND ref=?", (str(duel["id"]),))}
    them_id = duel["opponent_id"] if duel["challenger_id"] == uid else duel["challenger_id"]

    def side(user_id):
        run = runs.get(user_id)
        return {"name": names.get(user_id), "joined": run is not None, "done": bool(run and run["finished_at"]),
                "pos": run["pos"] if run else 0, "correct": run["correct"] if run else 0,
                "seconds": round(run["seconds"], 1) if run else 0}

    you, them = side(uid), side(them_id)
    if duel["settled_at"]:
        status = "tied" if duel["winner_id"] is None else ("won" if duel["winner_id"] == uid else "lost")
    elif not you["done"]:
        status = "your_turn"
    else:
        status = "waiting"
    return {"id": duel["id"], "code": duel["code"], "topic": duel["topic"] or "All topics",
            "total": len(json.loads(duel["qids"])), "you": you, "them": them, "status": status,
            "is_challenger": duel["challenger_id"] == uid, "stake": CFG["duel_stake"]}


def settle_duel(db, duel_id, skip_user=None):
    duel = db.execute("SELECT * FROM duels WHERE id=?", (duel_id,)).fetchone()
    if duel["settled_at"] or not duel["opponent_id"]:
        return
    runs = {r["user_id"]: r for r in db.execute("SELECT * FROM runs WHERE kind='duel' AND ref=?", (str(duel_id),))}
    a, b = runs.get(duel["challenger_id"]), runs.get(duel["opponent_id"])
    if not (a and b and a["finished_at"] and b["finished_at"]):
        return
    key = lambda r: (r["correct"], -r["seconds"])  # noqa: E731  more right wins; then faster
    winner = None if key(a) == key(b) else (a if key(a) > key(b) else b)
    db.execute("UPDATE duels SET winner_id=?, settled_at=? WHERE id=?",
               (winner["user_id"] if winner else None, time.time(), duel_id))
    if winner:
        loser = b if winner is a else a
        add_xp(db, loser["user_id"], -CFG["duel_stake"], None, "duel")
        add_xp(db, winner["user_id"], CFG["duel_stake"], None, "duel")
    for r in (a, b):
        if r["user_id"] != skip_user:      # the finishing player gets theirs in the answer response
            award_badges(db, r["user_id"])


@bp.get("/duels")
@signed_in
def list_duels(db, user):
    return jsonify({"duels": [duel_view(db, d, user["id"]) for d in my_duels(db, user["id"])]})


@bp.get("/duels/<int:duel_id>")
@signed_in
def get_duel(db, user, duel_id):
    duel = db.execute("SELECT * FROM duels WHERE id=? AND (challenger_id=? OR opponent_id=?)",
                      (duel_id, user["id"], user["id"])).fetchone()
    if duel is None:
        return error("Duel not found.", 404)
    return jsonify({"duel": duel_view(db, duel, user["id"])})


@bp.post("/duels")
@signed_in
def create_duel(db, user):
    data = request.get_json(silent=True) or {}
    opponent_id = None
    name = str(data.get("opponent", "")).strip()
    if name:
        opponent = db.execute("SELECT id FROM users WHERE username=?", (name,)).fetchone()
        if opponent is None:
            return error(f"No player called “{name}”.", 404)
        if opponent["id"] == user["id"]:
            return error("You can't duel yourself.")
        opponent_id = opponent["id"]
    topic = data.get("topic") if data.get("topic") in game.TOPIC_NAMES else None
    candidates = game.pool(topic)
    qids = random.sample(candidates, min(CFG["duel_questions"], len(candidates)))
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
    cur = db.execute("INSERT INTO duels(code, challenger_id, opponent_id, topic, qids, created_at) VALUES (?,?,?,?,?,?)",
                     (code, user["id"], opponent_id, topic, json.dumps(qids), time.time()))
    run_id = create_run(db, user["id"], "duel", str(cur.lastrowid), qids)
    return jsonify({"duel_id": cur.lastrowid, "code": code, "run_id": run_id})


@bp.post("/duels/join")
@signed_in
def join_duel(db, user):
    data = request.get_json(silent=True) or {}
    if data.get("duel_id"):
        duel = db.execute("SELECT * FROM duels WHERE id=?", (data["duel_id"],)).fetchone()
    else:
        duel = db.execute("SELECT * FROM duels WHERE code=?", (str(data.get("code", "")).strip().upper(),)).fetchone()
    if duel is None:
        return error("No duel with that code.", 404)
    if duel["challenger_id"] != user["id"]:
        if duel["opponent_id"] and duel["opponent_id"] != user["id"]:
            return error("This duel is for another player.", 403)
        if not duel["opponent_id"]:
            db.execute("UPDATE duels SET opponent_id=? WHERE id=?", (user["id"], duel["id"]))
    run = db.execute("SELECT id FROM runs WHERE user_id=? AND kind='duel' AND ref=?", (user["id"], str(duel["id"]))).fetchone()
    run_id = run["id"] if run else create_run(db, user["id"], "duel", str(duel["id"]), json.loads(duel["qids"]))
    return jsonify({"duel_id": duel["id"], "run_id": run_id})


# ---------------------------------------------------------------------------
# Leaderboard
# ---------------------------------------------------------------------------
@bp.get("/leaderboard")
def leaderboard():
    period = request.args.get("period", "week")
    topic = request.args.get("topic") if request.args.get("topic") in game.TOPIC_NAMES else None
    with connect() as db:
        me_row = current_user(db)
        if period == "daily":
            rows = db.execute("SELECT u.username, r.score AS value, r.correct, r.seconds FROM runs r JOIN users u ON u.id=r.user_id "
                              "WHERE r.kind='daily' AND r.ref=? AND r.finished_at IS NOT NULL "
                              "ORDER BY r.score DESC, r.seconds ASC", (today(),)).fetchall()
        elif period == "all" and not topic:
            rows = db.execute("SELECT username, xp AS value FROM users WHERE xp > 0 ORDER BY xp DESC, id").fetchall()
        else:
            start = 0.0
            if period == "today":
                start = datetime.combine(date.today(), datetime.min.time()).timestamp()
            elif period == "week":
                monday = date.today() - timedelta(days=date.today().weekday())
                start = datetime.combine(monday, datetime.min.time()).timestamp()
            sql = ("SELECT u.username, SUM(x.amount) AS value FROM xp_log x JOIN users u ON u.id=x.user_id "
                   "WHERE x.created_at >= ?" + (" AND x.topic = ?" if topic else "") +
                   " GROUP BY x.user_id HAVING value > 0 ORDER BY value DESC, u.id")
            rows = db.execute(sql, (start, topic) if topic else (start,)).fetchall()
    board = []
    for i, row in enumerate(rows, 1):
        entry = {"place": i, "username": row["username"], "value": row["value"],
                 "me": bool(me_row and row["username"].lower() == me_row["username"].lower())}
        if period == "daily":
            entry["detail"] = f"{row['correct']}/{CFG['daily_questions']} · {round(row['seconds'])}s"
        board.append(entry)
    mine = next((e for e in board if e["me"]), None)
    return jsonify({"rows": board[:50], "me": mine, "unit": "pts" if period == "daily" else "XP"})
