"""Nova — Flask server. Routes and chat logic only.

What Nova says lives in content.py. Gemini / Sarvam calls live in ai.py.
Chat history lives in chat_store.py.
"""
import json
import os
import random
import re
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session

import ai
import arena
import chat_store
import content

load_dotenv()

app = Flask(__name__)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=365)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # voice uploads
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "").strip()
if not app.config["SECRET_KEY"]:
    # Keep the same key across restarts so chat history stays readable.
    secret_file = Path(app.instance_path) / "session-secret"
    secret_file.parent.mkdir(parents=True, exist_ok=True)
    if not secret_file.exists():
        secret_file.write_text(secrets.token_hex(32))
    app.config["SECRET_KEY"] = secret_file.read_text().strip()

chat_store.init_store(app)
chat_store.start_cleanup(app)
arena.init_db(app)
app.register_blueprint(arena.bp)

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


def build_reply(message, topic_focus, level, history, quiz):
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

    if is_greeting(message):
        return content.GREETING, None, content.SUGGESTIONS[:3]

    notes = "\n\n".join(t["notes"] for t in (mentioned or ([focus] if focus else [])))
    if wants_study_plan(message):
        notes = notes or content.STUDY_PLAN

    reply = ai.answer(message, level=level, topic=topic_focus, history=history, notes=notes)
    if not reply:
        reply = content.STUDY_PLAN if wants_study_plan(message) else (notes or content.UNKNOWN_REPLY)
    return reply, None, []


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_config():
    return {
        "appName": content.APP_NAME,
        "topics": [ANY_TOPIC] + [t["name"] for t in content.TOPICS],
        "looks": {ANY_TOPIC: content.ANY_TOPIC_LOOK, **{t["name"]: t["look"] for t in content.TOPICS}},
        "levels": content.LEVELS,
        "suggestions": content.SUGGESTIONS,
        "aiReady": ai.gemini_ready(),
        "voice": "server" if ai.sarvam_ready() else "browser",
        "egg": {**content.EASTER_EGG,
                "awaken_lines": [line.format(**content.ARENA) for line in content.EASTER_EGG["awaken_lines"]]},
    }


@app.get("/")
def landing():
    return render_template("landing.html", config=page_config())


@app.get("/chat")
@app.get("/app")
def chat_page():
    return render_template("chat.html", config=page_config())


@app.get("/arena")
def arena_page():
    config = page_config()
    config.update(
        modes=[{**m, "text": m["text"].format(**content.ARENA)} for m in content.ARENA_MODES],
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

    if not message:
        return jsonify({"error": "Please type a question."}), 400
    if conversation_id is not None and not isinstance(conversation_id, str):
        return jsonify({"error": "Invalid conversation."}), 400

    quiz, history = None, []
    if conversation_id:
        existing = chat_store.conversation(conversation_id)
        if existing is None:
            return jsonify({"error": "This chat has expired. Start a new chat to continue."}), 404
        quiz = json.loads(existing["quiz"]) if existing["quiz"] else None
        history = [(m["role"], m["content"]) for m in chat_store.messages(conversation_id, last=8)]

    reply, quiz, followups = build_reply(message, topic_focus, level, history, quiz)
    conversation_id = chat_store.save_turn(conversation_id, message, reply, topic_focus, level, quiz)
    return jsonify({"reply": reply, "conversation_id": conversation_id, "followups": followups})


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
