"""Nova — Flask server. Routes and chat logic only.

What Nova says lives in content.py. Gemini / Sarvam calls live in ai.py.
Chat history lives in chat_store.py.
"""
import base64
import binascii
import hashlib
import json
import os
import random
import re
import secrets
import time
from collections import OrderedDict
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

import ai
import arena
import chat_store
import content
import game
import runner

load_dotenv()

app = Flask(__name__)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=365)
app.config["MAX_CONTENT_LENGTH"] = 24 * 1024 * 1024  # voice uploads and chat attachments (sent as base64)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "").strip()
if not app.config["SECRET_KEY"]:
    # Keep the same key across restarts so chat history stays readable.
    secret_file = Path(app.instance_path) / "session-secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if not secret_file.exists():
        secret_file.write_text(secrets.token_hex(32))
    app.config["SECRET_KEY"] = secret_file.read_text().strip()

@app.url_defaults
def _fresh_static_files(endpoint, values):
    """Add ?v=<file time> to static URLs so browsers never run an old copy after an update."""
    if endpoint == "static" and "filename" in values:
        path = Path(app.static_folder) / values["filename"]
        if path.is_file():
            values["v"] = int(path.stat().st_mtime)


chat_store.init_store(app)
chat_store.start_cleanup(app)
arena.init_db(app)
app.register_blueprint(arena.bp)
app.register_blueprint(runner.bp)

MAX_MESSAGE = 4000
ANY_TOPIC = "Any topic"


# ---------------------------------------------------------------------------
# Understanding a message
# ---------------------------------------------------------------------------
def topics_in(text):
    """Topics mentioned in the text, in content.py order."""
    lower = text.lower()
    return [t for t in content.TOPICS
            if any(re.search(r"\b" + re.escape(alias) + r"\b", lower) for alias in t["aliases"])]


def topic_named(name):
    return next((t for t in content.TOPICS if t["name"] == name), None)


def wants_quiz(text):
    return bool(re.search(r"\b(quiz|mcq|mcqs|test me)\b", text.lower()))


def wants_study_plan(text):
    return bool(re.search(r"\b(study|revision) (plan|schedule)\b", text.lower()))


def is_greeting(text):
    words = set(re.findall(r"[a-z]+", text.lower()))
    greetings = {"hi", "hii", "hello", "hey", "namaste", "good", "morning", "afternoon", "evening", "nova", "there"}
    return bool(words) and words <= greetings


def quiz_choice(text):
    match = re.fullmatch(r"\s*(?:option\s*)?\(?([a-d])\)?[.!?\s]*", text, re.IGNORECASE)
    return match.group(1).upper() if match else None


# ---------------------------------------------------------------------------
# Building a reply. Returns (reply, quiz_state_or_None, followups)
# ---------------------------------------------------------------------------
def new_quiz(topic, last_question=None):
    choices = [q for q in topic["quiz"] if q["question"] != last_question] or topic["quiz"]
    q = random.choice(choices)
    options = "\n".join(f"{letter}. {text}" for letter, text in zip("ABCD", q["options"]))
    reply = (f"**{topic['name']} quiz**\n\n{q['question']}\n\n{options}\n\n"
             "Tap an option or reply with A, B, C or D.")
    state = {"topic": topic["name"], "question": q["question"], "answer": q["answer"], "why": q["why"]}
    return reply, state, []


def check_answer(quiz, choice):
    right = choice == quiz["answer"]
    head = "**Correct!**" if right else "**Not quite.**"
    reply = f"{head} The answer is {quiz['answer']}.\n\n{quiz['why']}"
    followups = [f"Another {quiz['topic']} quiz", f"Explain {quiz['topic']}"]
    return reply, {"topic": quiz["topic"], "last": quiz["question"]}, followups


def nova_rules(level, topic):
    """content.NOVA_PROMPT with the level, topic, topic list and Arena modes filled in."""
    modes = "\n".join(f"  - {m['name']}: {m['text'].format(**content.ARENA)}" for m in content.ARENA_MODES)
    return content.NOVA_PROMPT.format(level=level, topic=topic, modes=modes,
                                      topics=", ".join(t["name"] for t in content.TOPICS))


def build_reply(message, topic_focus, level, history, quiz, texts=None):
    """texts = code / text files kept with this conversation (shown to Gemini for follow-ups)."""
    if any(trigger in message.lower() for trigger in content.EASTER_EGG["chat_triggers"]):
        return content.EASTER_EGG["chat_reply"], quiz, []

    pending = quiz if quiz and "answer" in quiz else None
    choice = quiz_choice(message)
    if pending and choice:
        return check_answer(pending, choice)

    mentioned = topics_in(message)
    focus = topic_named(topic_focus)

    if wants_quiz(message):
        topic = (mentioned or [focus] or [None])[0]
        if not topic and quiz:
            topic = topic_named(quiz.get("topic"))
        if not topic:
            return content.QUIZ_TOPIC_PROMPT, None, [f"Quiz me on {t['name']}" for t in content.TOPICS[:4]]
        last = quiz.get("last") if quiz and quiz.get("topic") == topic["name"] else None
        return new_quiz(topic, last)

    rules = nova_rules(level, topic_focus)
    if is_greeting(message):
        reply = ai.answer(message, rules=rules, history=history, notes="")
        return reply or content.GREETING, None, content.SUGGESTIONS[:3]

    notes = "\n\n".join(t["notes"] for t in (mentioned or ([focus] if focus else [])))
    if wants_study_plan(message):
        notes = notes or content.STUDY_PLAN

    reply = ai.answer(message, rules=rules, history=history, notes=notes, texts=texts or None)
    if not reply:
        reply = content.STUDY_PLAN if wants_study_plan(message) else (notes or content.UNKNOWN_REPLY)
    return reply, None, []


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_config():
    return {
        "appName": content.APP_NAME,
        "codeName": content.CODE_FIELD["name"],
        "attach": content.ATTACH,
        "codeIntro": content.CODE_FIELD["intro_lines"],
        "topics": [ANY_TOPIC] + [t["name"] for t in content.TOPICS],
        "looks": {ANY_TOPIC: content.ANY_TOPIC_LOOK, **{t["name"]: t["look"] for t in content.TOPICS}},
        "levels": content.LEVELS,
        "suggestions": content.SUGGESTIONS,
        "aiReady": ai.gemini_ready(),
        "voice": "server" if ai.sarvam_ready() else "browser",
        "egg": {**content.EASTER_EGG,
                "awaken_lines": [line.format(**content.ARENA) for line in content.EASTER_EGG["awaken_lines"]]},
    }


def landing_text():
    """content.LANDING with the real numbers and names filled in (so every claim stays true)."""
    names = [t["name"] for t in content.TOPICS]
    topics = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)
    text = {**content.LANDING,
            "features": [{**f, "text": f["text"].format(**content.ARENA)} for f in content.LANDING["features"]],
            "faq": [{**item, "a": item["a"].format(topics=topics)} for item in content.LANDING["faq"]]}
    counts = {"topics": len(names),
              "questions": sum(len(t["quiz"]) for t in content.TOPICS),
              "cards": sum(len(t["flashcards"]) for t in content.TOPICS),
              "languages": len(content.CODE_FIELD["languages"]),
              "modes": len(content.ARENA_MODES)}
    text["stats"] = [{"value": counts[key], "label": label} for key, label in content.LANDING["stats"].items()]
    art, hours, days = content.LANDING["art"], 0, [content.LANDING["art"]["today"]]
    for wait in content.ARENA["mistake_intervals_hours"]:        # when a mistake comes back
        hours += wait
        days.append(art["day"].format(n=round(hours / 24)))
    text["art"] = {**art, "days": days}
    return text


@app.get("/")
def landing():
    config = page_config()
    config["landing"] = landing_text()
    config["tryTopics"] = [t["name"] for t in content.TOPICS]
    return render_template("landing.html", config=config)


# ---------------------------------------------------------------------------
# "Try a question" on the landing page. The browser only gets the question;
# the answer is checked here, and only for the question this browser was given
# (so it can never be used to look up Arena answers).
# ---------------------------------------------------------------------------
@app.get("/api/try")
def try_question():
    topic = request.args.get("topic", "")
    ids = game.pool(topic if topic_named(topic) else None)
    ids = [i for i in ids if i != session.get("try")] or ids
    qid = random.choice(ids)
    session["try"] = qid
    q = game.QUESTIONS[qid]
    return jsonify({"topic": q["topic"], "question": q["question"], "options": q["options"]})


@app.post("/api/try")
def try_answer():
    q = game.QUESTIONS.get(session.pop("try", None) or "")
    choice = str((request.get_json(silent=True) or {}).get("choice", "")).upper()
    if q is None or choice not in ("A", "B", "C", "D"):
        return jsonify({"error": content.LANDING["try"]["error"]}), 400
    return jsonify({"right": choice == q["answer"], "answer": q["answer"],
                    "answer_text": game.answer_text(q), "why": q["why"]})


@app.get("/chat")
@app.get("/app")
def chat_page():
    return render_template("chat.html", config=page_config())


@app.get("/code")
def code_page():
    config = page_config()
    config["code"] = content.CODE_FIELD
    config["buddy"] = content.CODE_BUDDY
    # Java / C compile on this computer: can they, from this browser?
    config["codeServer"] = {"local": runner.enabled() and runner.is_local(), "ready": runner.availability()}
    response = app.make_response(render_template("code.html", config=config))
    # Cross-origin isolation lets the page share memory with the code runner, so
    # input() / prompt() can pause and wait for the student to type, like a terminal.
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Embedder-Policy"] = "credentialless"
    return response


# ---------------------------------------------------------------------------
# Code Field: Nova code buddy (questions about your code) + live error check
# ---------------------------------------------------------------------------
CODE_LIMIT = 20_000
CHECK_GAP = 3.0                      # seconds between live checks from one computer
_check_cache = OrderedDict()         # hash of language + code → problems (saves Gemini calls)
_check_last = {}


def _code_language(value):
    return next((lang for lang in content.CODE_FIELD["languages"] if lang["id"] == value), None)


@app.post("/api/code/assist")
def code_assist():
    data = request.get_json(silent=True) or {}
    lang = _code_language(data.get("language"))
    question = str(data.get("question", "")).strip()[:2000]
    if not lang or not question:
        return jsonify({"error": "Ask a question about your code."}), 400
    if not ai.gemini_ready():
        return jsonify({"reply": content.CODE_BUDDY["offline"], "offline": True})
    code = str(data.get("code", ""))[:CODE_LIMIT]
    output = str(data.get("output", ""))[-3000:]
    selection = str(data.get("selection", ""))[:4000]
    problems = [str(p)[:200] for p in (data.get("problems") or [])[:5]]
    history = [(h[0], str(h[1])[:2000]) for h in (data.get("history") or [])[-6:]
               if isinstance(h, list) and len(h) == 2 and h[0] in ("user", "assistant")]
    context = (f"Language: {lang['name']} (file {lang['file']})\n\n"
               f"Code:\n{ai.numbered(code) if code.strip() else '(empty)'}\n\n"
               f"Last output:\n{output.strip() or '(not run yet)'}\n\n"
               f"Problems found by the live check:\n{chr(10).join(problems) or '(none)'}")
    if selection.strip():
        context += f"\n\nThe student selected this part:\n{selection}"
    reply = ai.code_answer(question, rules=content.CODE_BUDDY_PROMPT.format(language=lang["name"]),
                           context=context, history=history)
    if not reply:
        return jsonify({"reply": content.CODE_BUDDY["error_reply"], "offline": True})
    return jsonify({"reply": reply})


@app.post("/api/code/check")
def code_live_check():
    data = request.get_json(silent=True) or {}
    lang = _code_language(data.get("language"))
    code = str(data.get("code", ""))
    if not lang:
        return jsonify({"error": "Unknown language."}), 400
    if not ai.gemini_ready():
        return jsonify({"problems": [], "ai": False})
    if not code.strip() or len(code) > CODE_LIMIT:
        return jsonify({"problems": [], "ai": True})
    key = hashlib.sha1(f"{lang['id']}\0{code}".encode()).hexdigest()
    if key in _check_cache:
        _check_cache.move_to_end(key)
        return jsonify({"problems": _check_cache[key], "ai": True})
    who, now = request.remote_addr or "?", time.time()
    if now - _check_last.get(who, 0) < CHECK_GAP:
        return jsonify({"problems": None, "busy": True, "ai": True})
    _check_last[who] = now
    try:
        cursor = max(1, int(data.get("cursor_line", 1)))
    except (TypeError, ValueError):
        cursor = 1
    problems = ai.code_check(code, rules=content.CODE_CHECK_PROMPT.format(language=lang["name"]), cursor_line=cursor)
    if problems is None:
        return jsonify({"problems": None, "error": True, "ai": True})
    _check_cache[key] = problems
    while len(_check_cache) > 200:
        _check_cache.popitem(last=False)
    return jsonify({"problems": problems, "ai": True})


@app.get("/arena")
def arena_page():
    config = page_config()
    config.update(
        modes=[{**m, "text": m["text"].format(**content.ARENA)} for m in content.ARENA_MODES],
        groups=content.ARENA_GROUPS,
        ring={**content.ARENA_RING, "top_grade": content.GRADES[0][1],
              "badge_glyphs": [b["glyph"] for b in content.BADGES if not b.get("secret")][:3]},
        arena={k: content.ARENA[k] for k in ("daily_seconds", "duel_seconds", "duel_stake", "mastery_goal",
                                              "exam_questions", "exam_seconds_per_question")},
    )
    return render_template("arena.html", config=config)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()[:MAX_MESSAGE]
    topic_focus = str(data.get("subject", ANY_TOPIC))
    level = str(data.get("level", content.LEVELS[0]))
    conversation_id = data.get("conversation_id")

    if not message and not data.get("attachments"):
        return jsonify({"error": "Please type a question."}), 400
    if conversation_id is not None and not isinstance(conversation_id, str):
        return jsonify({"error": "Invalid conversation."}), 400

    quiz, history, existing = None, [], None
    if conversation_id:
        existing = chat_store.conversation(conversation_id)
        if existing is None:
            return jsonify({"error": "This chat has expired. Start a new chat to continue."}), 404
        quiz = json.loads(existing["quiz"]) if existing["quiz"] else None
        history = [(m["role"], m["content"]) for m in chat_store.messages(conversation_id, last=8)]

    try:
        texts, media = read_attachments(data.get("attachments"))
    except ValueError as problem:
        return jsonify({"error": str(problem)}), 400

    # Code / text files stay with the conversation, so follow-up questions still see them.
    kept = chat_store.files(existing) if conversation_id else []
    if texts:
        kept = [f for f in kept if f["name"] not in {t["name"] for t in texts}] + texts
        while len(kept) > 1 and sum(len(f["text"]) for f in kept) > content.ATTACH["keep_text_kb"] * 1024:
            kept.pop(0)                                    # forget the oldest file first

    if texts or media:
        question = message or content.ATTACH["default_question"]
        rules = nova_rules(level, topic_focus)
        reply = ai.answer(question, rules=rules, history=history, notes="", texts=kept, media=media)
        if not reply:
            described = [f"{t['name']} ({content.ATTACH['lines'].format(n=t['text'].count(chr(10)) + 1)})" for t in texts]
            reply = content.ATTACH["offline"].format(files=", ".join(described + [m["name"] for m in media]))
        followups = []
        names = ", ".join([t["name"] for t in texts] + [m["name"] for m in media])
        message = (message + "\n\n" if message else "") + content.ATTACH["stored"].format(names=names)
    else:
        if not message:
            return jsonify({"error": "Please type a question."}), 400
        reply, quiz, followups = build_reply(message, topic_focus, level, history, quiz, texts=kept)
    conversation_id = chat_store.save_turn(conversation_id, message, reply, topic_focus, level, quiz,
                                           kept_files=kept if texts else None)
    return jsonify({"reply": reply, "conversation_id": conversation_id, "followups": followups})


# Real file signatures, so a renamed file can't pretend to be a picture or a PDF.
_SIGNATURES = {"image/png": [b"\x89PNG"], "image/jpeg": [b"\xff\xd8\xff"], "image/gif": [b"GIF87a", b"GIF89a"],
               "image/webp": [b"RIFF"], "application/pdf": [b"%PDF"]}


def read_attachments(raw):
    """Check what the browser sent. Returns (texts, media); raises ValueError with a friendly message.
    texts = [{'name', 'text'}] code / text files; media = [{'name', 'mime', 'data'}] pictures and PDFs."""
    rules = content.ATTACH
    if not raw:
        return [], []
    if not isinstance(raw, list):
        raise ValueError(rules["unsupported"].format(name="?"))
    if len(raw) > rules["max_files"]:
        raise ValueError(rules["too_many"].format(max=rules["max_files"]))
    texts, media = [], []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(rules["unsupported"].format(name="?"))
        name = re.sub(r"[\\/\x00-\x1f]", "_", str(item.get("name") or "file")).strip()[:80] or "file"
        if "text" in item:
            if os.path.splitext(name)[1].lower() not in rules["text_extensions"]:
                raise ValueError(rules["unsupported"].format(name=name))
            text = str(item["text"]).replace("\r\n", "\n")
            if len(text.encode("utf-8")) > rules["max_text_kb"] * 1024:
                raise ValueError(rules["too_big"].format(name=name, limit=f"{rules['max_text_kb']} KB"))
            texts.append({"name": name, "text": text})
            continue
        mime = str(item.get("type") or "")
        limit_mb = rules["max_image_mb"] if mime in rules["image_types"] else rules["max_pdf_mb"] if mime == "application/pdf" else 0
        if not limit_mb:
            raise ValueError(rules["unsupported"].format(name=name))
        try:
            payload = base64.b64decode(str(item.get("data") or ""), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError(rules["unsupported"].format(name=name)) from None
        if len(payload) > limit_mb * 1024 * 1024:
            raise ValueError(rules["too_big"].format(name=name, limit=f"{limit_mb} MB"))
        if not any(payload.startswith(sig) for sig in _SIGNATURES[mime]) or \
                (mime == "image/webp" and payload[8:12] != b"WEBP"):
            raise ValueError(rules["unsupported"].format(name=name))
        media.append({"name": name, "mime": mime, "data": payload})
    return texts, media


@app.get("/api/conversations")
def recent_conversations():
    return jsonify({"conversations": chat_store.list_conversations()})


@app.get("/api/conversations/<conversation_id>")
def load_conversation(conversation_id):
    row = chat_store.conversation(conversation_id)
    if row is None:
        return jsonify({"error": "This chat has expired or was deleted."}), 404
    return jsonify({"id": row["id"], "subject": row["subject"], "level": row["level"],
                    "messages": chat_store.messages(conversation_id)})


@app.delete("/api/conversations/<conversation_id>")
def delete_conversation(conversation_id):
    chat_store.delete(conversation_id)
    return jsonify({"ok": True})


@app.post("/api/flashcards")
def flashcards():
    data = request.get_json(silent=True) or {}
    topic = re.sub(r"\s+", " ", str(data.get("topic", ""))).strip()[:80]
    level = str(data.get("level", content.LEVELS[0]))
    if not topic:
        return jsonify({"error": "Type a topic first."}), 400

    cards = ai.flashcards(topic, level)
    if not cards:
        known = topics_in(topic) or ([topic_named(topic)] if topic_named(topic) else [])
        cards = [card for t in known for card in t["flashcards"]]
    if not cards:
        names = ", ".join(t["name"] for t in content.TOPICS)
        return jsonify({"error": f"Offline flashcards are available for {names}."}), 404
    return jsonify({"topic": topic, "cards": cards})


@app.post("/api/transcribe")
def transcribe():
    audio = request.files.get("audio")
    data = audio.read() if audio else b""
    if not data:
        return jsonify({"error": "No recording was received. Please try again."}), 400
    try:
        text = ai.transcribe(data, audio.filename or "voice.webm", audio.mimetype or "audio/webm")
    except ai.VoiceError as error:
        return jsonify({"error": str(error)}), 502
    return jsonify({"transcript": text})


if __name__ == "__main__":
    print(f" * Gemini answers: {'on' if ai.gemini_ready() else 'off (using offline notes)'}")
    print(f" * Voice input:    {'Sarvam' if ai.sarvam_ready() else 'browser speech recognition'}")
    app.run(debug=True)
