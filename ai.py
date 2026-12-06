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
DEFAULT_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash")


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


def _generate(prompt: str, rules: str | None = None, json_only: bool = False, media: list | None = None) -> str | None:
    """Ask Gemini. `rules` is sent as the system instruction (Nova's prompt sheet);
    json_only asks Gemini to reply with JSON only; media = [(bytes, mime_type)] pictures / PDFs."""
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

    options = {}
    if rules:
        options["system_instruction"] = rules
    if json_only:
        options["response_mime_type"] = "application/json"
    config = types.GenerateContentConfig(**options) if options else None
    contents = prompt
    if media:
        contents = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in media] + [prompt]
    for model in _models():
        try:
            reply = client.models.generate_content(model=model, contents=contents, config=config)
            text = (reply.text or "").strip()
            if text:
                return text
        except Exception as error:
            log.warning("Gemini %s failed: %s", model, type(error).__name__)
    return None


def answer(question: str, *, rules: str, history: list, notes: str,
           texts: list | None = None, media: list | None = None) -> str | None:
    """Nova's reply from Gemini, or None if Gemini is unavailable.

    `rules` is the filled-in prompt sheet (content.NOVA_PROMPT).
    texts = [{'name', 'text'}] code / text files the student attached (now or earlier);
    media = [{'name', 'mime', 'data'}] pictures / PDFs attached to this message."""
    past = "\n".join(f"{'Student' if role == 'user' else 'Nova'}: {text}" for role, text in history)
    shared = "\n\n".join(f"--- {f['name']} ---\n{numbered(f['text'])}" for f in (texts or []))
    pictures = ", ".join(m["name"] for m in (media or []))
    prompt = (
        f"Reference notes (may be empty):\n{notes or '-'}\n\n"
        + (f"Files the student attached (line numbers added):\n{shared}\n\n" if shared else "")
        + (f"Pictures / PDFs attached to this message (in order): {pictures}\n\n" if pictures else "")
        + f"Conversation so far:\n{past or '-'}\n\n"
        f"Student: {question}\nNova:"
    )
    return _generate(prompt, rules, media=[(m["data"], m["mime"]) for m in (media or [])])


def numbered(code: str) -> str:
    return "\n".join(f"{i:>3} | {line}" for i, line in enumerate(code.split("\n"), 1))


def code_answer(question: str, *, rules: str, context: str, history: list) -> str | None:
    """Nova's answer about the student's code (Code Field), or None."""
    past = "\n".join(f"{'Student' if role == 'user' else 'Nova'}: {text}" for role, text in history)
    prompt = f"{context}\n\nConversation so far:\n{past or '-'}\n\nStudent: {question}\nNova:"
    return _generate(prompt, rules)


def code_check(code: str, *, rules: str, cursor_line: int) -> list | None:
    """Live check: [{'line', 'message', 'fix'}] for real problems, [] if fine, None on failure."""
    prompt = (f"The student's cursor is on line {cursor_line}.\n\n"
              f"Code (line numbers added, not part of the code):\n{numbered(code)}")
    raw = _generate(prompt, rules, json_only=True)
    if raw is None:
        return None
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        items = json.loads(raw)
    except ValueError:
        log.warning("Gemini live check was not valid JSON.")
        return None
    if isinstance(items, dict):
        items = items.get("problems", [])
    total = code.count("\n") + 1
    problems = []
    for item in items if isinstance(items, list) else []:
        try:
            line = int(item.get("line"))
        except (TypeError, ValueError, AttributeError):
            continue
        message = str(item.get("message", "")).strip()
        if 1 <= line <= total and message:
            problems.append({"line": line, "message": message[:140], "fix": str(item.get("fix") or "")[:500]})
    return problems[:5]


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
