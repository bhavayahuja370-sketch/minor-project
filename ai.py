"""Talks to Gemini (answers, flashcards) and Sarvam (voice to text).

Every function here returns None / raises VoiceError on failure, so the app
can always fall back to the offline notes in content.py. API keys are read
from the environment only and never logged.
"""
import json
import logging
import os
import re

log = logging.getLogger("nova.ai")

# Tried in order. GEMINI_MODEL in .env (if set) is tried first.
DEFAULT_MODELS = ("gemini-flash-latest", "gemini-2.5-flash")


class VoiceError(Exception):
    """A user-friendly message explaining why voice input failed."""


def gemini_ready() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def sarvam_ready() -> bool:
    return bool(os.getenv("SARVAM_API_KEY", "").strip())


def _models():
    models = []
    for name in (os.getenv("GEMINI_MODEL", "").strip(), *DEFAULT_MODELS):
        if name and name not in models:
            models.append(name)
    return models


def _generate(prompt: str) -> str | None:
    if not gemini_ready():
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip(),
                              http_options=types.HttpOptions(timeout=30_000))
    except Exception as error:
        log.warning("Gemini client could not start: %s", type(error).__name__)
        return None

    for model in _models():
        try:
            text = (client.models.generate_content(model=model, contents=prompt).text or "").strip()
            if text:
                return text
        except Exception as error:
            log.warning("Gemini %s failed: %s", model, type(error).__name__)
    return None


def answer(question: str, *, level: str, topic: str, history: list, notes: str) -> str | None:
    """A full answer from Gemini, or None if Gemini is unavailable."""
    past = "\n".join(f"{'Student' if role == 'user' else 'Nova'}: {text}" for role, text in history)
    prompt = (
        "You are Nova, a friendly, patient study assistant for students.\n"
        f"Student level: {level}. Topic focus: {topic}.\n"
        "Answer clearly using short paragraphs or bullet points in Markdown "
        "(**bold**, lists, `code`, fenced code blocks). Keep it under about 250 words unless "
        "the student asks for more detail. Add a tiny example when it helps. "
        "If the student writes in Hindi or Hinglish, reply in the same style. "
        "Don't open with a greeting; get straight to the answer. "
        "Guide students through graded assignments instead of doing them.\n\n"
        f"Reference notes (may be empty):\n{notes or '-'}\n\n"
        f"Conversation so far:\n{past or '-'}\n\n"
        f"Student: {question}\nNova:"
    )
    return _generate(prompt)


def flashcards(topic: str, level: str) -> list | None:
    """Five Gemini flashcards as [{'front','back'}], or None."""
    prompt = (
        f"Create 5 study flashcards about \"{topic}\" for a {level} student. "
        "Front: a short question. Back: a short, precise answer (max 20 words). "
        'Reply with JSON only, no prose: [{"front": "...", "back": "..."}]'
    )
    raw = _generate(prompt)
    if not raw:
        return None
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        cards = json.loads(raw)
        cards = [{"front": str(c["front"]), "back": str(c["back"])} for c in cards if c.get("front") and c.get("back")]
        return cards[:8] or None
    except (ValueError, TypeError, KeyError, AttributeError):
        log.warning("Gemini flashcards were not valid JSON.")
        return None


def transcribe(audio: bytes, filename: str, mimetype: str) -> str:
    """Speech to text with Sarvam. Raises VoiceError with a friendly message."""
    if not sarvam_ready():
        raise VoiceError("Voice input is not set up on the server.")
    try:
        from sarvamai import SarvamAI

        client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"].strip())
        result = client.speech_to_text.transcribe(
            file=(filename, audio, mimetype),
            model="saaras:v4",
            language_code="unknown",
            keyterms=["Nova", "Python", "DBMS", "HTML", "CSS", "JavaScript", "Java", "SQL"],
        )
    except Exception as error:
        log.warning("Sarvam transcription failed: %s", type(error).__name__)
        raise VoiceError("Voice input is unavailable right now. Please try again.") from None
    text = (getattr(result, "transcript", "") or "").strip()
    if not text:
        raise VoiceError("I couldn't hear any speech. Please try again.")
    return text
