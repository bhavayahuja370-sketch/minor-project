"""Arena rules: question ids, XP, ranks, grades, typed answers, mastery and badges.

Pure functions only (no Flask, no database), so they are easy to test.
All the numbers come from content.ARENA — change them there, not here.
"""
import hashlib
import random
import re

import content

CFG = content.ARENA
TOPIC_NAMES = [t["name"] for t in content.TOPICS]


# ---------------------------------------------------------------------------
# Question bank
# ---------------------------------------------------------------------------
def question_id(topic, question):
    """Stable id from the text, so editing other questions never breaks history."""
    return hashlib.sha1(f"{topic}|{question}".encode()).hexdigest()[:12]


QUESTIONS = {}
for _topic in content.TOPICS:
    for _item in _topic["quiz"]:
        _id = question_id(_topic["name"], _item["question"])
        QUESTIONS[_id] = {"id": _id, "topic": _topic["name"], **_item}


def pool(topic=None, typed=False):
    """Question ids, optionally for one topic and/or only Recall-ready ones."""
    return [qid for qid, q in QUESTIONS.items()
            if (not topic or q["topic"] == topic) and (not typed or q.get("accept"))]


def answer_text(q):
    return q["options"]["ABCD".index(q["answer"])]


def daily_questions(day):
    """The same questions for everyone on a given day (YYYY-MM-DD)."""
    ids = sorted(QUESTIONS)
    return random.Random(f"nova-daily-{day}").sample(ids, CFG["daily_questions"])


def exam_questions(rng=random):
    """Questions spread evenly over all topics, in random order."""
    per_topic = {t: rng.sample(pool(t), len(pool(t))) for t in TOPIC_NAMES}
    picked = []
    while len(picked) < CFG["exam_questions"]:
        for t in rng.sample(TOPIC_NAMES, len(TOPIC_NAMES)):
            if per_topic[t] and len(picked) < CFG["exam_questions"]:
                picked.append(per_topic[t].pop())
    rng.shuffle(picked)
    return picked


# ---------------------------------------------------------------------------
# Typed answers (Recall mode)
# ---------------------------------------------------------------------------
def normalize(text):
    text = str(text).lower().replace("`", "").replace("’", "'")
    text = re.sub(r"[\"']", "", text).replace("-", " ").replace("_", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text.rstrip(".!?,;: ")


def typed_correct(q, text):
    said = normalize(text)
    if not said or len(said) > 60:
        return False
    for accepted in q.get("accept", []):
        word = normalize(accepted)
        if word and re.search(r"(?<![\w.])" + re.escape(word) + r"(?![\w.])", said):
            return True
    return False


# ---------------------------------------------------------------------------
# XP, ranks, grades
# ---------------------------------------------------------------------------
def xp_for(correct, seconds, combo_before, typed):
    """combo_before = correct answers in a row before this one."""
    if not correct:
        return CFG["xp_wrong"]
    base = CFG["xp_typed"] if typed else CFG["xp_correct"]
    speed = round(CFG["speed_bonus"] * max(0.0, 1 - seconds / CFG["speed_window_seconds"]))
    combo = min(combo_before * CFG["combo_bonus_each"], CFG["combo_bonus_max"])
    return base + speed + combo


def rank(xp):
    current = [r for r in content.RANKS if xp >= r[0]][-1]
    higher = [r for r in content.RANKS if r[0] > xp]
    info = {"name": current[1], "floor": current[0], "xp": xp, "next": None, "next_xp": None, "progress": 100}
    if higher:
        span = higher[0][0] - current[0]
        info.update(next=higher[0][1], next_xp=higher[0][0], progress=round(100 * (xp - current[0]) / span))
    return info


def grade(percent):
    return next(letter for floor, letter in content.GRADES if percent >= floor)


def daily_points(correct, seconds, limit):
    """Daily Challenge score for one question: 100 for right, up to +50 for speed."""
    if not correct:
        return 0
    return 100 + round(50 * max(0.0, 1 - seconds / limit))


# ---------------------------------------------------------------------------
# Mastery
# ---------------------------------------------------------------------------
def mastery(results):
    """results: [(correct, day), …] newest first, for one topic.

    Returns (percent or None, mastered). Mastered = percent ≥ goal AND a day with
    ≥5 answers at ≥ goal accuracy on `mastery_days` different days.
    """
    if not results:
        return None, False
    recent = results[:CFG["mastery_window"]]
    percent = round(100 * sum(1 for ok, _ in recent if ok) / len(recent))
    by_day = {}
    for ok, day in results:
        right, total = by_day.get(day, (0, 0))
        by_day[day] = (right + (1 if ok else 0), total + 1)
    good_days = sum(1 for right, total in by_day.values()
                    if total >= 5 and 100 * right / total >= CFG["mastery_goal"])
    return percent, percent >= CFG["mastery_goal"] and good_days >= CFG["mastery_days"]


# ---------------------------------------------------------------------------
# Badges — one rule per badge id in content.BADGES
# ---------------------------------------------------------------------------
BADGE_RULES = {
    "first_correct": lambda s: s["correct_total"] >= 1,
    "combo_10": lambda s: s["best_combo"] >= 10,
    "streak_3": lambda s: s["day_streak"] >= 3,
    "streak_7": lambda s: s["day_streak"] >= 7,
    "speed_demon": lambda s: s["fast_correct"] >= 10,
    "expert_50": lambda s: s["max_topic_correct"] >= 50,
    "master": lambda s: s["mastered_any"],
    "mistake_crusher": lambda s: s["mistakes_cleared"] >= 10,
    "daily_perfect": lambda s: s["daily_perfect"],
    "duelist": lambda s: s["duel_wins"] >= 1,
    "comeback": lambda s: s["comeback"],
    "exam_ace": lambda s: s["exam_best"] >= 90,
    "guardian": lambda s: s["trial_passed"],
}

_unknown = [b["id"] for b in content.BADGES if b["id"] not in BADGE_RULES]
if _unknown:
    raise ValueError(f"content.py BADGES has ids with no rule in game.py: {', '.join(_unknown)}")


def earned_badges(stats):
    return [b["id"] for b in content.BADGES if BADGE_RULES[b["id"]](stats)]
